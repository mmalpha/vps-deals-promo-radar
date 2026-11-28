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


def filter_reasonable_prices(prices: List[Tuple[str, str]], min_price: float = 1.0) -> List[Tuple[str, str]]:
    """
    Filter out unreasonably low prices (like $0.00 or $0.01) unless they have '/hr' or '/hour'.
    Returns filtered list of prices.
    """
    filtered = []
    for price_str, context in prices:
        # Extract numeric value
        numeric_match = re.search(r'(\d+(?:\.\d+)?)', price_str)
        if not numeric_match:
            continue
        
        value = float(numeric_match.group(1))
        
        # Skip $0 prices entirely
        if value == 0.0:
            continue
        
        # Allow prices below threshold only if they're explicitly hourly rates
        if value < min_price:
            if '/hr' in price_str.lower() or '/hour' in price_str.lower() or 'per hour' in context.lower():
                # Convert hourly to monthly estimate (730 hours/month)
                monthly = value * 730
                if monthly >= min_price:  # Only include if monthly equivalent is reasonable
                    filtered.append((f"${monthly:.2f}/mo", context))
            # Otherwise skip prices that are too low (likely not VPS prices)
        else:
            filtered.append((price_str, context))
    
    return filtered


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
    """Scrape Hetzner Cloud pricing page."""
    url = "https://www.hetzner.com/cloud"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # Hetzner shows categories with starting prices
    # Look for patterns like "Cost-Optimized from €5.99 per month"
    # Categories: Cost-Optimized, Regular Performance, General Purpose
    
    categories = [
        'Cost-Optimized',
        'Regular Performance', 
        'General Purpose'
    ]
    
    for category in categories:
        # Look for the category name followed by price and period
        # Pattern: category name ... from €X.XX ... per month
        pattern = rf'{re.escape(category)}[^€]*?from\s*€\s*(\d+\.?\d*)\s*per\s*month'
        match = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
        
        if match:
            price = match.group(1)
            deals.append({
                'provider': 'Hetzner',
                'name': f'Hetzner Cloud {category}',
                'price': f'€{price}/month',
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'note': 'Starting price excl. VAT',
                'extracted_text': f'{category} from €{price} per month',
                'extraction_method': f'Matched category starting price: {category} from €{price} per month'
            })
    
    if not deals:
        return [], "Could not extract category pricing with plan names and periods"
    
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
    
    # DigitalOcean shows pricing tables with plan types
    # Look for "Basic Droplets" or similar with "$X/mo" or "$X.00/mo" patterns
    
    # Pattern: Basic (or other plan type) followed by price with /mo
    # Try to find pricing table entries
    plan_types = ['Basic', 'Premium Intel', 'Premium AMD', 'General Purpose', 'CPU-Optimized']
    
    for plan_type in plan_types:
        # Look for the plan name near a price with /mo
        # Pattern: plan name ... $XX ... /mo or $XX.XX/mo
        pattern = rf'{re.escape(plan_type)}[^$]*?\$(\d+(?:\.\d{{2}})?)\s*/\s*mo'
        matches = re.finditer(pattern, html, re.IGNORECASE | re.DOTALL)
        
        seen_prices = set()
        for match in matches:
            price = match.group(1)
            
            # Get a bit more context to verify this is a real pricing entry
            start = max(0, match.start() - 100)
            end = min(len(html), match.end() + 100)
            context = html[start:end]
            
            # Skip if this looks like it's not in a pricing table
            if 'droplet' not in context.lower() and 'pricing' not in context.lower():
                continue
            
            if price not in seen_prices:
                seen_prices.add(price)
                deals.append({
                    'provider': 'DigitalOcean',
                    'name': f'DigitalOcean {plan_type} Droplet',
                    'price': f'${price}/mo',
                    'url': url,
                    'source_url': url,
                    'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                    'extracted_text': f'{plan_type} ${price}/mo',
                    'extraction_method': f'Matched plan pricing: {plan_type} ${price}/mo'
                })
                
                # Only keep first price for each plan type
                break
    
    if not deals:
        return [], "Could not extract plan pricing with names and periods"
    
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
    
    # Contabo has VPS plans: VPS S, VPS M, VPS L, VPS XL
    # Look for plan name with price and period (per month or /month)
    plan_sizes = ['VPS S', 'VPS M', 'VPS L', 'VPS XL']
    
    for plan_size in plan_sizes:
        # Pattern: VPS X ... €XX.XX ... per month or /month
        pattern = rf'{re.escape(plan_size)}[^€]*?€\s*(\d+\.?\d*)\s*(?:per\s*month|/\s*month)'
        match = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
        
        if match:
            price = match.group(1)
            deals.append({
                'provider': 'Contabo',
                'name': f'Contabo {plan_size}',
                'price': f'€{price}/month',
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'extracted_text': f'{plan_size} €{price} per month',
                'extraction_method': f'Matched plan pricing: {plan_size} €{price}/month'
            })
    
    if not deals:
        return [], "Could not extract VPS plan pricing with names and periods"
    
    return deals, None


def scrape_racknerd() -> tuple[List[Dict], Optional[str]]:
    """Scrape RackNerd special offers."""
    # Try the pricing page first, then fall back to main page
    urls = [
        "https://www.racknerd.com/pricing/",
        "https://www.racknerd.com/"
    ]
    
    for url in urls:
        html = fetch_url(url)
        if not html:
            continue
        
        deals = []
        
        # RackNerd typically shows plan names with prices and billing periods
        # Look for patterns like "VPS Plan Name $XX.XX/year" or "$XX.XX per month"
        
        # Try to find prices with explicit periods (yearly or monthly)
        # Pattern: price followed by period indicator
        yearly_pattern = r'\$(\d+\.?\d*)\s*(?:/\s*year|per\s*year|annually)'
        monthly_pattern = r'\$(\d+\.?\d*)\s*(?:/\s*month|per\s*month|monthly)'
        
        # Look for yearly deals (common for RackNerd)
        yearly_matches = re.finditer(yearly_pattern, html, re.IGNORECASE)
        for match in yearly_matches:
            price = match.group(1)
            # Get context to try to find plan name
            start = max(0, match.start() - 100)
            end = min(len(html), match.end() + 50)
            context = html[start:end]
            
            # Look for VPS or plan name in context
            plan_name_match = re.search(r'([\w\s]+ VPS|VPS [\w\s]+)', context, re.IGNORECASE)
            plan_name = plan_name_match.group(1).strip() if plan_name_match else None
            
            if plan_name and 'vps' in plan_name.lower():
                deals.append({
                    'provider': 'RackNerd',
                    'name': f'RackNerd {plan_name}',
                    'price': f'${price}/year',
                    'url': url,
                    'source_url': url,
                    'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                    'extracted_text': f'{plan_name} ${price}/year',
                    'extraction_method': f'Matched plan with period: {plan_name} ${price}/year'
                })
                
                if len(deals) >= 3:
                    break
        
        if deals:
            return deals, None
    
    return [], "Could not extract plan pricing with names and periods"


def scrape_ovh() -> tuple[List[Dict], Optional[str]]:
    """Scrape OVHcloud VPS pricing."""
    url = "https://www.ovhcloud.com/en/vps/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # OVHcloud has VPS plans: Starter, Essential, Comfort, Elite, etc.
    plan_names = ['Starter', 'Essential', 'Comfort', 'Elite', 'Value']
    
    for plan_name in plan_names:
        # Try dollar prices first
        # Pattern: plan name ... $XX.XX ... per month or /month or /mo
        pattern = rf'{re.escape(plan_name)}[^$]*?\$(\d+\.?\d*)\s*(?:per\s*month|/\s*month|/\s*mo)'
        match = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
        
        if match:
            price = match.group(1)
            deals.append({
                'provider': 'OVHcloud',
                'name': f'OVHcloud VPS {plan_name}',
                'price': f'${price}/month',
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'extracted_text': f'VPS {plan_name} ${price}/month',
                'extraction_method': f'Matched plan pricing: VPS {plan_name} ${price}/month'
            })
            continue
        
        # Try euro prices
        pattern = rf'{re.escape(plan_name)}[^€]*?€\s*(\d+\.?\d*)\s*(?:per\s*month|/\s*month|/\s*mo)'
        match = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
        
        if match:
            price = match.group(1)
            deals.append({
                'provider': 'OVHcloud',
                'name': f'OVHcloud VPS {plan_name}',
                'price': f'€{price}/month',
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'extracted_text': f'VPS {plan_name} €{price}/month',
                'extraction_method': f'Matched plan pricing: VPS {plan_name} €{price}/month'
            })
    
    if not deals:
        return [], "Could not extract VPS plan pricing with names and periods"
    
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
