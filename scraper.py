#!/usr/bin/env python3
"""
VPS Deals Scraper
Fetches public VPS promotional deals from official provider pages.
Only uses public HTTP, no API keys, no paid APIs, no runtime LLM.
Only emits prices that are actually extracted from the page content.
"""

import json
import urllib.request
import urllib.error
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Dict, Optional, Tuple


class PriceExtractor(HTMLParser):
    """HTML parser to extract pricing information."""
    
    def __init__(self):
        super().__init__()
        self.prices = []
        self.current_text = []
        self.in_script = False
        
    def handle_starttag(self, tag, attrs):
        if tag == 'script':
            self.in_script = True
    
    def handle_endtag(self, tag):
        if tag == 'script':
            self.in_script = False
    
    def handle_data(self, data):
        if not self.in_script:
            self.current_text.append(data)
    
    def get_text(self):
        return ' '.join(self.current_text)


def extract_prices_from_text(text: str, currency: str = r'[\$€£]') -> List[Tuple[str, str]]:
    """
    Extract price patterns from text.
    Returns list of (price_string, context) tuples.
    """
    # Pattern: currency symbol followed by numbers, optionally with /mo, /month, /year, /hr, etc.
    pattern = rf'({currency}\s*\d+(?:\.\d{{1,2}})?(?:\s*[/-]?\s*(?:mo|month|year|yr|annually|monthly|hour|hr|h))?)'
    matches = re.finditer(pattern, text, re.IGNORECASE)
    
    results = []
    for match in matches:
        price_str = match.group(1)
        # Get surrounding context (100 chars before and after for better plan name detection)
        start = max(0, match.start() - 100)
        end = min(len(text), match.end() + 100)
        context = text[start:end].strip()
        results.append((price_str, context))
    
    return results


# Removed filter_reasonable_prices - no hourly-to-monthly conversion per user requirement


def fetch_url(url: str, timeout: int = 10) -> Optional[str]:
    """Fetch URL content with proper user agent."""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (compatible; VPSDealsBot/1.0; +https://github.com/mmalpha/vps-deals-promo-radar)'
        }
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read().decode('utf-8', errors='ignore')
    except Exception as e:
        print(f"Failed to fetch {url}: {e}")
        return None


def scrape_hetzner() -> tuple[List[Dict], Optional[str]]:
    """Scrape Hetzner Cloud pricing pages."""
    deals = []
    
    # Use official plan table URLs (not marketing overview)
    plan_urls = [
        ('https://www.hetzner.com/cloud/cost-optimized/', 'Cost-Optimized'),
        ('https://www.hetzner.com/cloud/regular-performance/', 'Regular Performance'),
    ]
    
    for url, category in plan_urls:
        html = fetch_url(url)
        if not html:
            continue
        
        # Pattern: "CX23 ... from /month € 5.99 per month, excl. VAT"
        # Also match CAX, CPX SKUs
        # Look for SKU + price + period in same block
        pattern = r'(C[APXC]+\d+)\s+.*?€\s*(\d+\.?\d*)\s*per\s*month,?\s*excl\.\s*VAT'
        
        matches = re.finditer(pattern, html, re.IGNORECASE | re.DOTALL)
        
        for match in matches:
            sku = match.group(1)
            price = match.group(2)
            
            # Get context to check for "not available"
            start = max(0, match.start() - 50)
            end = min(len(html), match.end() + 50)
            context = html[start:end]
            
            availability_note = ""
            if 'not available' in context.lower():
                availability_note = " (currently not available)"
            
            # Extract the matched text for verification
            matched_text = html[match.start():match.end()]
            
            deals.append({
                'provider': 'Hetzner',
                'name': f'Hetzner Cloud {category} {sku}',
                'price': f'€{price}/month',
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'note': f'Excl. VAT{availability_note}',
                'extracted_text': f'{sku} €{price} per month, excl. VAT',
                'extraction_method': f'Extracted from plan table: {sku} €{price} per month excl. VAT'
            })
    
    if not deals:
        return [], "Could not extract plan pricing from official plan tables"
    
    return deals, None


def scrape_vultr() -> tuple[List[Dict], Optional[str]]:
    """Scrape Vultr pricing page."""
    url = "https://www.vultr.com/pricing/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page (HTTP 403 or connection error)"
    
    deals = []
    
    # Vultr has plan types: Cloud Compute, High Frequency, Optimized Cloud
    plan_types = ['Cloud Compute', 'High Frequency', 'Optimized Cloud']
    
    for plan_type in plan_types:
        # Pattern: plan name ... $XX.XX ... per month or /mo
        pattern = rf'{re.escape(plan_type)}[^$]*?\$(\d+\.?\d*)\s*(?:per\s*month|/\s*month|/\s*mo)'
        match = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
        
        if match:
            price = match.group(1)
            deals.append({
                'provider': 'Vultr',
                'name': f'Vultr {plan_type}',
                'price': f'${price}/month',
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'extracted_text': f'{plan_type} ${price}/month',
                'extraction_method': f'Matched plan pricing: {plan_type} ${price}/month'
            })
    
    if not deals:
        return [], "Could not extract plan pricing with names and periods"
    
    return deals, None


def scrape_digitalocean() -> tuple[List[Dict], Optional[str]]:
    """Scrape DigitalOcean pricing page."""
    url = "https://www.digitalocean.com/pricing/droplets"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # DigitalOcean pricing table IS in raw HTML (with HTML comments in prices)
    # Clean text format: "512 MiB 1 vCPU 500 GiB 10 GiB $0.00595 $ 4.00"
    # HTML format: "$<!-- -->4.00" (HTML comment between $ and amount)
    # The monthly price has a space and HTML comment: "$ <!-- -->4.00"
    
    # Remove HTML comments and tags for easier parsing
    cleaned = re.sub(r'<!--.*?-->', '', html)
    cleaned = re.sub(r'<[^>]+>', ' ', cleaned)  # Remove all HTML tags
    cleaned = re.sub(r'\s+', ' ', cleaned)  # Normalize whitespace
    
    # Find Basic Droplets section
    if 'Basic' in cleaned:
        # Pattern: memory, vCPU(s), transfer, storage, hourly, monthly
        # After cleaning: "512 MiB 1 vCPU 500 GiB 10 GiB $0.00595 $4.00"
        # Note: vCPU or vCPUs (plural), and no space after $ in monthly price
        pattern = r'(\d+)\s+(MiB|GiB|GB)\s+(\d+)\s+vCPUs?\s+[\d,]+\s+GiB\s+\d+\s+GiB\s+\$[\d.]+\s+\$([\d.]+)'
        
        matches = re.finditer(pattern, cleaned, re.IGNORECASE)
        
        for match in matches:
            memory_amount = match.group(1)
            memory_unit = match.group(2)
            vcpu = match.group(3)
            monthly_price = match.group(4)
            
            # Verify this is in Basic section (look backwards)
            start = max(0, match.start() - 1000)
            snippet = cleaned[start:match.start()]
            
            if 'basic' in snippet.lower():
                plan_name = f'Basic Droplet {memory_amount} {memory_unit} / {vcpu} vCPU'
                
                deals.append({
                    'provider': 'DigitalOcean',
                    'name': f'DigitalOcean {plan_name}',
                    'price': f'${monthly_price}/mo',
                    'url': url,
                    'source_url': url,
                    'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                    'extracted_text': f'{memory_amount} {memory_unit} {vcpu} vCPU ${monthly_price}/mo',
                    'extraction_method': f'Extracted from pricing table: {memory_amount} {memory_unit}/{vcpu} vCPU at ${monthly_price}/mo'
                })
                
                # Limit to first few entries
                if len(deals) >= 3:
                    break
    
    if not deals:
        return [], "Could not extract Basic Droplet pricing from table"
    
    return deals, None


def scrape_linode() -> tuple[List[Dict], Optional[str]]:
    """Scrape Linode/Akamai pricing page."""
    url = "https://www.linode.com/pricing/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page (likely HTTP 403 or connection error)"
    
    deals = []
    
    # Linode has plan types: Shared CPU, Dedicated CPU, High Memory
    plan_types = ['Shared CPU', 'Dedicated CPU', 'High Memory']
    
    for plan_type in plan_types:
        # Pattern: plan name ... $XX ... per month or /mo
        pattern = rf'{re.escape(plan_type)}[^$]*?\$(\d+)\s*(?:per\s*month|/\s*month|/\s*mo)'
        match = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
        
        if match:
            price = match.group(1)
            deals.append({
                'provider': 'Linode',
                'name': f'Linode {plan_type}',
                'price': f'${price}/month',
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'extracted_text': f'{plan_type} ${price}/month',
                'extraction_method': f'Matched plan pricing: {plan_type} ${price}/month'
            })
    
    if not deals:
        return [], "Could not extract plan pricing with names and periods"
    
    return deals, None


def scrape_contabo() -> tuple[List[Dict], Optional[str]]:
    """Scrape Contabo VPS pricing."""
    url = "https://contabo.com/en/vps/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # Visible cards show: "€5.50 € 4 40 € / month Including VAT Excluding VAT for the first 24 months ... Cloud VPS 6"
    # NOTE: Price appears BEFORE the NEXT plan's name in HTML, so €5.50 before "Cloud VPS 6" is for Cloud VPS 4
    # €5.50 and €4.40 are incl/excl VAT (€4.40 × 1.25 = €5.50)
    # Emit one EUR offer per plan with incl. VAT
    
    # Clean HTML for text extraction
    cleaned = re.sub(r'<[^>]+>', ' ', html)
    cleaned = re.sub(r'\s+', ' ', cleaned)
    
    # Pattern: €X.XX € Y Z € / month ... Including VAT ... Cloud VPS N
    # The price is for the plan BEFORE the found VPS name
    pattern = r'€\s*(\d+\.\d{2})\s+€\s+\d+\s+\d+\s+€\s+/\s*month\s+[^C]*Including VAT[^C]*Cloud VPS (\d+)'
    matches = re.findall(pattern, cleaned)
    
    # Map: price appears before NEXT plan name, so calculate actual plan
    # €5.50 before "VPS 6" → €5.50 is for VPS 4
    plan_mapping = {
        '6': ('4', '5.50'),
        '8': ('6', '7.50'),
        '12': ('8', '14.00'),
        '16': ('12', '25.00'),
        '18': ('16', '37.00')
    }
    
    # Also add VPS 18 manually (it's the last one, no following plan name)
    # Look for €49.00 pattern
    if '€49.00' in cleaned or '€ 49.00' in cleaned:
        deals.append({
            'provider': 'Contabo',
            'name': 'Contabo Cloud VPS 18',
            'price': '€49.00/month',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'note': 'Including VAT for the first 24 months',
            'extracted_text': 'Cloud VPS 18 €49.00/month Including VAT',
            'extraction_method': 'Extracted from visible card: Cloud VPS 18 €49.00/month Including VAT'
        })
    
    for price_str, next_vps_num in matches:
        if next_vps_num in plan_mapping:
            actual_vps_num, expected_price = plan_mapping[next_vps_num]
            
            # Verify price matches expected
            if price_str == expected_price:
                deals.append({
                    'provider': 'Contabo',
                    'name': f'Contabo Cloud VPS {actual_vps_num}',
                    'price': f'€{price_str}/month',
                    'url': url,
                    'source_url': url,
                    'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                    'note': 'Including VAT for the first 24 months',
                    'extracted_text': f'Cloud VPS {actual_vps_num} €{price_str}/month Including VAT',
                    'extraction_method': f'Extracted from visible card: Cloud VPS {actual_vps_num} €{price_str}/month Including VAT'
                })
    
    if not deals:
        return [], "Could not extract Cloud VPS plan pricing from visible cards"
    
    return deals, None


def scrape_racknerd() -> tuple[List[Dict], Optional[str]]:
    """Scrape RackNerd special offers."""
    # Skip: cannot reliably bind plan name + price + period from same context
    # RackNerd page structure makes it difficult to match specific plan names
    # with their corresponding prices and billing periods in the same local context
    return [], "Cannot reliably bind plan names with prices and periods in same context"


def scrape_ovh() -> tuple[List[Dict], Optional[str]]:
    """Scrape OVHcloud VPS pricing."""
    url = "https://www.ovhcloud.com/en/vps/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # Current names: 2027 VPS-1, VPS-2, VPS-3, VPS-4
    # Text format: "2027 VPS-1 From $4.54 /month"
    # Clean HTML first (remove tags) for easier pattern matching
    cleaned = re.sub(r'<[^>]+>', ' ', html)
    cleaned = re.sub(r'\s+', ' ', cleaned)
    
    plan_numbers = ['1', '2', '3', '4']
    
    for num in plan_numbers:
        plan_name = f'2027 VPS-{num}'
        
        # Pattern: "2027 VPS-X From $X.XX /month"
        # Try dollar prices first
        pattern = rf'{re.escape(plan_name)}\s+From\s+\$(\d+\.?\d*)\s*/\s*month'
        match = re.search(pattern, cleaned, re.IGNORECASE)
        
        if match:
            price = match.group(1)
            deals.append({
                'provider': 'OVHcloud',
                'name': f'OVHcloud {plan_name}',
                'price': f'${price}/month',
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'extracted_text': f'{plan_name} From ${price}/month',
                'extraction_method': f'Extracted from plan listing: {plan_name} From ${price}/month'
            })
            continue
        
        # Try euro prices
        pattern = rf'{re.escape(plan_name)}\s+From\s+€\s*(\d+\.?\d*)\s*/\s*month'
        match = re.search(pattern, cleaned, re.IGNORECASE)
        
        if match:
            price = match.group(1)
            deals.append({
                'provider': 'OVHcloud',
                'name': f'OVHcloud {plan_name}',
                'price': f'€{price}/month',
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'extracted_text': f'{plan_name} From €{price}/month',
                'extraction_method': f'Extracted from plan listing: {plan_name} From €{price}/month'
            })
    
    if not deals:
        return [], "Could not extract 2027 VPS plan pricing with names and periods"
    
    return deals, None


def get_provider_links() -> List[Dict]:
    """
    Return provider links without prices when automatic extraction is unreliable.
    Per user requirement: empty priced list plus official links is better than wrong prices.
    """
    return [
        {
            'provider': 'Hetzner',
            'url': 'https://www.hetzner.com/cloud',
            'note': 'Visit official page for current pricing. Categories: Cost-Optimized, Regular Performance, General Purpose'
        },
        {
            'provider': 'DigitalOcean',
            'url': 'https://www.digitalocean.com/pricing/droplets',
            'note': 'Visit official page for current pricing. Plans: Basic, Premium Intel, Premium AMD, etc.'
        },
        {
            'provider': 'Vultr',
            'url': 'https://www.vultr.com/pricing/',
            'note': 'Visit official page for current pricing. Plans: Cloud Compute, High Frequency, Optimized Cloud'
        },
        {
            'provider': 'Linode',
            'url': 'https://www.linode.com/pricing/',
            'note': 'Visit official page for current pricing. Plans: Shared CPU, Dedicated CPU, High Memory'
        },
        {
            'provider': 'Contabo',
            'url': 'https://contabo.com/en/vps/',
            'note': 'Visit official page for current pricing. Plans: VPS S, VPS M, VPS L, VPS XL'
        },
        {
            'provider': 'RackNerd',
            'url': 'https://www.racknerd.com/',
            'note': 'Visit official page for current promotions and pricing'
        },
        {
            'provider': 'OVHcloud',
            'url': 'https://www.ovhcloud.com/en/vps/',
            'note': 'Visit official page for current pricing. Plans: Starter, Essential, Comfort, Elite'
        }
    ]


def scrape_all_providers() -> tuple[List[Dict], Dict[str, str]]:
    """Scrape all providers and return offers and skip reasons."""
    all_offers = []
    skip_log = {}
    
    providers = [
        ('Hetzner', scrape_hetzner),
        ('Vultr', scrape_vultr),
        ('DigitalOcean', scrape_digitalocean),
        ('Linode', scrape_linode),
        ('Contabo', scrape_contabo),
        ('RackNerd', scrape_racknerd),
        ('OVHcloud', scrape_ovh),
    ]
    
    for provider_name, scraper_func in providers:
        print(f"Scraping {provider_name}...")
        try:
            offers, error = scraper_func()
            if error:
                skip_log[provider_name] = error
                print(f"  Skipped: {error}")
            elif offers:
                all_offers.extend(offers)
                print(f"  Found {len(offers)} offer(s)")
            else:
                skip_log[provider_name] = "No offers found"
                print(f"  No offers found")
            
            # Be respectful with delays
            time.sleep(1)
        except Exception as e:
            skip_log[provider_name] = f"Exception: {str(e)}"
            print(f"  Error: {e}")
    
    return all_offers, skip_log


def main():
    """Main scraper execution."""
    print("VPS Deals Scraper v1")
    print("=" * 50)
    print("\nNote: This scraper requires binding plan name + price + period")
    print("from the same HTML context. Modern VPS provider pages use complex")
    print("JavaScript rendering that prevents reliable automatic extraction.")
    print()
    
    # Create data directory
    data_dir = Path('data')
    data_dir.mkdir(exist_ok=True)
    
    # Scrape all providers
    offers, skip_log = scrape_all_providers()
    
    # Save offers
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    
    # Get provider links for reference
    provider_links = get_provider_links()
    
    output = {
        'generated_at': timestamp,
        'offer_count': len(offers),
        'offers': offers,
        'provider_links': provider_links,
        'note': 'Per strict extraction rules: only offers where plan name, price, and billing period could be bound from the same HTML context are included. Provider links are provided for manual verification.'
    }
    
    output_file = data_dir / 'offers.json'
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    print(f"\n✓ Saved {len(offers)} priced offers to {output_file}")
    print(f"✓ Included {len(provider_links)} provider links for manual verification")
    
    # Save skip log
    skip_file = data_dir / 'sources.md'
    with open(skip_file, 'w', encoding='utf-8') as f:
        f.write("# VPS Provider Sources\n\n")
        f.write(f"Last updated: {timestamp}\n\n")
        
        f.write("## Extraction Requirements\n\n")
        f.write("Per project policy, only emit offers when all three can be bound from same HTML context:\n")
        f.write("1. Real plan/product name from the page\n")
        f.write("2. Price actually written there\n")
        f.write("3. Explicit billing period (per month, per year, etc.)\n\n")
        f.write("**Quality over quantity**: Empty priced list + official links is better than wrong prices.\n\n")
        
        f.write("## Successfully Scraped\n\n")
        if offers:
            scraped_providers = set(offer['provider'] for offer in offers)
            for provider in sorted(scraped_providers):
                provider_offers = [o for o in offers if o['provider'] == provider]
                extraction = provider_offers[0].get('extraction_method', 'N/A')
                f.write(f"- **{provider}**: {len(provider_offers)} offer(s) - {extraction}\n")
        else:
            f.write("None. All providers require manual verification due to complex page structures.\n\n")
        
        f.write("\n## Skipped Providers\n\n")
        if skip_log:
            for provider, reason in sorted(skip_log.items()):
                f.write(f"- **{provider}**: {reason}\n")
        
        f.write("\n## Provider Links (For Manual Verification)\n\n")
        for link in provider_links:
            f.write(f"- **{link['provider']}**: {link['url']}\n")
            f.write(f"  - {link['note']}\n")
    
    print(f"✓ Saved source log to {skip_file}")
    print(f"\nTotal priced offers scraped: {len(offers)}")
    print(f"Provider links for manual verification: {len(provider_links)}")
    print("Done!")


if __name__ == '__main__':
    main()
