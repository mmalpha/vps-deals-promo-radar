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
    
    # Try multiple extraction strategies for Hetzner
    
    # Strategy 1: Extract all Euro prices and try to match with plan names
    prices = extract_prices_from_text(html, r'€')
    
    if prices:
        # Also look for plan names (CPX, CCX, CX series)
        plan_names = re.findall(r'C[APXC]+\d+', html, re.IGNORECASE)
        plan_names = list(set(plan_names))[:5]  # Unique plan names, max 5
        
        seen_prices = set()
        for price_str, context in prices:
            if price_str in seen_prices or len(deals) >= 5:
                break
            
            # Extract numeric value
            numeric_match = re.search(r'(\d+\.?\d*)', price_str)
            if not numeric_match:
                continue
            
            value = float(numeric_match.group(1))
            
            # Hetzner cloud VPS typically starts around €4-5
            if value < 2.0 or value > 100.0:
                continue
                
            seen_prices.add(price_str)
            
            # Try to find plan name in context
            plan_name = "Hetzner Cloud VPS"
            for pname in plan_names:
                if pname.lower() in context.lower():
                    plan_name = f'Hetzner Cloud {pname}'
                    break
            
            deals.append({
                'provider': 'Hetzner',
                'name': plan_name,
                'price': price_str,
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'extracted_price': price_str,
                'extraction_method': f'Extracted from HTML: {price_str}'
            })
    
    if not deals:
        return [], "Could not extract prices from page"
    
    return deals, None


def scrape_vultr() -> tuple[List[Dict], Optional[str]]:
    """Scrape Vultr pricing page."""
    url = "https://www.vultr.com/pricing/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page (HTTP 403 or connection error)"
    
    deals = []
    
    # Try to extract actual prices from Vultr's pricing page
    # Look for price patterns in the HTML
    prices = extract_prices_from_text(html, r'\$')
    
    if not prices:
        return [], "Page fetched but no prices could be extracted"
    
    # Try to match prices with plan names
    # Vultr typically shows "Cloud Compute" or similar near prices
    for price_str, context in prices[:3]:  # Take first 3 prices
        # Try to find plan name in context
        plan_name = "Vultr VPS"
        if 'cloud compute' in context.lower():
            plan_name = "Vultr Cloud Compute"
        elif 'high frequency' in context.lower():
            plan_name = "Vultr High Frequency"
        elif 'optimized' in context.lower():
            plan_name = "Vultr Optimized Cloud"
        
        deals.append({
            'provider': 'Vultr',
            'name': plan_name,
            'price': price_str,
            'url': url,
            'source_url': url,
            'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'extracted_price': price_str,
            'extraction_method': f'Found price in HTML: {price_str}'
        })
    
    if not deals:
        return [], "Could not match prices with plans"
    
    return deals, None


def scrape_digitalocean() -> tuple[List[Dict], Optional[str]]:
    """Scrape DigitalOcean pricing page."""
    url = "https://www.digitalocean.com/pricing/droplets"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # Extract prices from DigitalOcean's pricing page
    all_prices = extract_prices_from_text(html, r'\$')
    
    if not all_prices:
        return [], "Page fetched but no prices could be extracted"
    
    # Filter out unreasonably low prices and convert hourly to monthly
    prices = filter_reasonable_prices(all_prices, min_price=3.0)
    
    if not prices:
        return [], "Only hourly micro-prices found (< $3), no monthly VPS prices extracted"
    
    # DigitalOcean shows prices with plan types (Basic, Premium, etc.)
    seen_prices = set()
    for price_str, context in prices:
        # Avoid duplicates
        if price_str in seen_prices:
            continue
        seen_prices.add(price_str)
        
        # Try to identify plan type from context
        plan_name = "DigitalOcean Droplet"
        if 'basic' in context.lower():
            plan_name = "DigitalOcean Basic Droplet"
        elif 'premium' in context.lower():
            if 'intel' in context.lower():
                plan_name = "DigitalOcean Premium Intel"
            elif 'amd' in context.lower():
                plan_name = "DigitalOcean Premium AMD"
            else:
                plan_name = "DigitalOcean Premium"
        elif 'memory' in context.lower() or 'optimized' in context.lower():
            plan_name = "DigitalOcean Memory-Optimized"
        elif 'general' in context.lower() and 'purpose' in context.lower():
            plan_name = "DigitalOcean General Purpose"
        
        deals.append({
            'provider': 'DigitalOcean',
            'name': plan_name,
            'price': price_str,
            'url': url,
            'source_url': url,
            'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'extracted_price': price_str,
            'extraction_method': f'Extracted from HTML: {price_str}'
        })
        
        if len(deals) >= 3:  # Limit to 3 plans
            break
    
    if not deals:
        return [], "Could not match prices with plans"
    
    return deals, None


def scrape_linode() -> tuple[List[Dict], Optional[str]]:
    """Scrape Linode/Akamai pricing page."""
    url = "https://www.linode.com/pricing/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page (likely HTTP 403 or connection error)"
    
    deals = []
    
    # Extract prices from Linode's pricing page
    prices = extract_prices_from_text(html, r'\$')
    
    if not prices:
        return [], "Page fetched but no prices could be extracted"
    
    # Linode shows Shared CPU, Dedicated CPU, etc.
    seen_prices = set()
    for price_str, context in prices:
        if price_str in seen_prices:
            continue
        seen_prices.add(price_str)
        
        plan_name = "Linode VPS"
        if 'shared' in context.lower():
            plan_name = "Linode Shared CPU"
        elif 'dedicated' in context.lower():
            plan_name = "Linode Dedicated CPU"
        elif 'high memory' in context.lower():
            plan_name = "Linode High Memory"
        
        deals.append({
            'provider': 'Linode',
            'name': plan_name,
            'price': price_str,
            'url': url,
            'source_url': url,
            'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'extracted_price': price_str,
            'extraction_method': f'Found price in HTML: {price_str}'
        })
        
        if len(deals) >= 3:
            break
    
    if not deals:
        return [], "Could not match prices with plans"
    
    return deals, None


def scrape_contabo() -> tuple[List[Dict], Optional[str]]:
    """Scrape Contabo VPS pricing."""
    url = "https://contabo.com/en/vps/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # Contabo shows prices in Euros
    prices = extract_prices_from_text(html, r'€')
    
    if not prices:
        # Try dollar prices
        prices = extract_prices_from_text(html, r'\$')
    
    if not prices:
        return [], "Page fetched but no prices could be extracted"
    
    # Contabo typically has VPS S, M, L, XL plans
    seen_prices = set()
    for price_str, context in prices:
        if price_str in seen_prices:
            continue
        seen_prices.add(price_str)
        
        plan_name = "Contabo VPS"
        # Look for plan size indicators
        if 'vps s' in context.lower() or 'vps-s' in context.lower():
            plan_name = "Contabo VPS S"
        elif 'vps m' in context.lower() or 'vps-m' in context.lower():
            plan_name = "Contabo VPS M"
        elif 'vps l' in context.lower() or 'vps-l' in context.lower():
            plan_name = "Contabo VPS L"
        elif 'vps xl' in context.lower() or 'vps-xl' in context.lower():
            plan_name = "Contabo VPS XL"
        
        deals.append({
            'provider': 'Contabo',
            'name': plan_name,
            'price': price_str,
            'url': url,
            'source_url': url,
            'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'extracted_price': price_str,
            'extraction_method': f'Found price in HTML: {price_str}'
        })
        
        if len(deals) >= 4:
            break
    
    if not deals:
        return [], "Could not match prices with plans"
    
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
        
        # Extract dollar prices
        prices = extract_prices_from_text(html, r'\$')
        
        if not prices:
            continue
        
        # RackNerd shows various VPS plans with yearly and monthly pricing
        seen_prices = set()
        for price_str, context in prices:
            if price_str in seen_prices:
                continue
            seen_prices.add(price_str)
            
            plan_name = "RackNerd VPS"
            
            # Try to identify if it's a special promo or standard plan
            if 'special' in context.lower() or 'promo' in context.lower():
                plan_name = "RackNerd Special Offer"
            elif 'annual' in context.lower() or 'year' in context.lower():
                plan_name = "RackNerd VPS Annual"
            
            deals.append({
                'provider': 'RackNerd',
                'name': plan_name,
                'price': price_str,
                'url': url,
                'source_url': url,
                'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
                'extracted_price': price_str,
                'extraction_method': f'Found price in HTML: {price_str}'
            })
            
            if len(deals) >= 3:
                break
        
        if deals:
            return deals, None
    
    return [], "Failed to fetch page or extract prices"


def scrape_ovh() -> tuple[List[Dict], Optional[str]]:
    """Scrape OVHcloud VPS pricing."""
    url = "https://www.ovhcloud.com/en/vps/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # Try dollar prices first, then euros
    prices = extract_prices_from_text(html, r'\$')
    if not prices:
        prices = extract_prices_from_text(html, r'€')
    
    if not prices:
        return [], "Page fetched but no prices could be extracted"
    
    # OVHcloud typically has Starter, Value, Essential, Comfort plans
    seen_prices = set()
    for price_str, context in prices:
        if price_str in seen_prices:
            continue
        seen_prices.add(price_str)
        
        plan_name = "OVHcloud VPS"
        if 'starter' in context.lower():
            plan_name = "OVHcloud VPS Starter"
        elif 'value' in context.lower():
            plan_name = "OVHcloud VPS Value"
        elif 'essential' in context.lower():
            plan_name = "OVHcloud VPS Essential"
        elif 'comfort' in context.lower():
            plan_name = "OVHcloud VPS Comfort"
        
        deals.append({
            'provider': 'OVHcloud',
            'name': plan_name,
            'price': price_str,
            'url': url,
            'source_url': url,
            'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'extracted_price': price_str,
            'extraction_method': f'Found price in HTML: {price_str}'
        })
        
        if len(deals) >= 3:
            break
    
    if not deals:
        return [], "Could not match prices with plans"
    
    return deals, None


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
    
    # Create data directory
    data_dir = Path('data')
    data_dir.mkdir(exist_ok=True)
    
    # Scrape all providers
    offers, skip_log = scrape_all_providers()
    
    # Save offers
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    output = {
        'generated_at': timestamp,
        'offer_count': len(offers),
        'offers': offers
    }
    
    output_file = data_dir / 'offers.json'
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    print(f"\n✓ Saved {len(offers)} offers to {output_file}")
    
    # Save skip log
    skip_file = data_dir / 'sources.md'
    with open(skip_file, 'w', encoding='utf-8') as f:
        f.write("# VPS Provider Sources\n\n")
        f.write(f"Last updated: {timestamp}\n\n")
        f.write("## Successfully Scraped\n\n")
        
        scraped_providers = set(offer['provider'] for offer in offers)
        for provider in sorted(scraped_providers):
            provider_offers = [o for o in offers if o['provider'] == provider]
            # Show first extraction method as example
            extraction = provider_offers[0].get('extraction_method', 'N/A')
            f.write(f"- **{provider}**: {len(provider_offers)} offer(s) - {extraction}\n")
        
        f.write("\n## Skipped Providers\n\n")
        if skip_log:
            for provider, reason in sorted(skip_log.items()):
                f.write(f"- **{provider}**: {reason}\n")
        else:
            f.write("None - all providers scraped successfully!\n")
    
    print(f"✓ Saved source log to {skip_file}")
    print(f"\nTotal offers scraped: {len(offers)}")
    print("Done!")


if __name__ == '__main__':
    main()
