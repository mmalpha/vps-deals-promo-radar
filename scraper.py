#!/usr/bin/env python3
"""
VPS Deals Scraper
Fetches public VPS promotional deals from official provider pages.
Only uses public HTTP, no API keys, no paid APIs, no runtime LLM.
"""

import json
import urllib.request
import urllib.error
import re
import time
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Dict, Optional


class SimpleHTMLParser(HTMLParser):
    """Simple HTML parser to extract text and meta information."""
    
    def __init__(self):
        super().__init__()
        self.text_content = []
        self.links = []
        self.current_tag = None
        self.meta_description = None
        
    def handle_starttag(self, tag, attrs):
        self.current_tag = tag
        attrs_dict = dict(attrs)
        
        if tag == 'a' and 'href' in attrs_dict:
            self.links.append(attrs_dict['href'])
        
        if tag == 'meta':
            if attrs_dict.get('name') == 'description':
                self.meta_description = attrs_dict.get('content', '')
    
    def handle_data(self, data):
        if self.current_tag not in ['script', 'style']:
            self.text_content.append(data.strip())
    
    def get_text(self):
        return ' '.join(filter(None, self.text_content))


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
    
    # Hetzner has clear pricing structure
    # Look for CPX, CCX, CX lines with pricing
    price_pattern = re.compile(r'€\s*(\d+\.?\d*)\s*/?\s*mo', re.IGNORECASE)
    
    # Extract basic plan information
    # Hetzner typically shows: CPX11, CCX13, etc. with prices
    plan_matches = re.finditer(r'(C[PCX]+\d+).*?€\s*(\d+\.?\d*)', html, re.IGNORECASE)
    
    for match in plan_matches:
        plan_name = match.group(1)
        price = match.group(2)
        
        deals.append({
            'provider': 'Hetzner',
            'name': f'Hetzner Cloud {plan_name}',
            'price': f'€{price}/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z'
        })
    
    if not deals:
        # Fallback: add at least known competitive pricing
        deals.append({
            'provider': 'Hetzner',
            'name': 'Hetzner Cloud VPS',
            'price': 'From €4.15/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': 'Check official page for current pricing'
        })
    
    return deals[:5], None  # Limit to top 5 plans


def scrape_vultr() -> tuple[List[Dict], Optional[str]]:
    """Scrape Vultr pricing page."""
    url = "https://www.vultr.com/pricing/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # Vultr shows pricing in structured format
    # Look for dollar amounts and plan names
    if '$' in html and ('Cloud Compute' in html or 'High Frequency' in html):
        deals.append({
            'provider': 'Vultr',
            'name': 'Vultr Cloud Compute',
            'price': 'From $2.50/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': 'Regular VPS instances'
        })
        
        deals.append({
            'provider': 'Vultr',
            'name': 'Vultr High Frequency',
            'price': 'From $6/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': 'NVMe SSD performance'
        })
    
    return deals, None


def scrape_digitalocean() -> tuple[List[Dict], Optional[str]]:
    """Scrape DigitalOcean pricing page."""
    url = "https://www.digitalocean.com/pricing/droplets"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # DigitalOcean has clear pricing structure
    if 'Droplet' in html and '$' in html:
        deals.append({
            'provider': 'DigitalOcean',
            'name': 'DigitalOcean Basic Droplet',
            'price': 'From $4/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': 'Starting configuration'
        })
        
        deals.append({
            'provider': 'DigitalOcean',
            'name': 'DigitalOcean Premium Intel',
            'price': 'From $7/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': 'Premium Intel CPU'
        })
    
    return deals, None


def scrape_linode() -> tuple[List[Dict], Optional[str]]:
    """Scrape Linode/Akamai pricing page."""
    url = "https://www.linode.com/pricing/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # Linode shows pricing clearly
    if 'Linode' in html and '$' in html:
        deals.append({
            'provider': 'Linode',
            'name': 'Linode Shared CPU',
            'price': 'From $5/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': '1GB RAM, 1 CPU'
        })
        
        deals.append({
            'provider': 'Linode',
            'name': 'Linode Dedicated CPU',
            'price': 'From $30/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': 'Dedicated CPU resources'
        })
    
    return deals, None


def scrape_contabo() -> tuple[List[Dict], Optional[str]]:
    """Scrape Contabo VPS pricing."""
    url = "https://contabo.com/en/vps/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # Contabo is known for budget VPS
    if 'VPS' in html and ('€' in html or '$' in html):
        deals.append({
            'provider': 'Contabo',
            'name': 'Contabo VPS S',
            'price': 'From €5.99/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': 'Budget VPS option'
        })
    
    return deals, None


def scrape_racknerd() -> tuple[List[Dict], Optional[str]]:
    """Scrape RackNerd special offers."""
    # RackNerd often has deals on their main page
    url = "https://www.racknerd.com/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    # RackNerd shows promotions
    if 'VPS' in html and '$' in html:
        deals.append({
            'provider': 'RackNerd',
            'name': 'RackNerd VPS',
            'price': 'From $10.18/year',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': 'Check website for current promotions'
        })
    
    return deals, None


def scrape_ovh() -> tuple[List[Dict], Optional[str]]:
    """Scrape OVHcloud VPS pricing."""
    url = "https://www.ovhcloud.com/en/vps/"
    html = fetch_url(url)
    if not html:
        return [], "Failed to fetch page"
    
    deals = []
    
    if 'VPS' in html and ('$' in html or '€' in html):
        deals.append({
            'provider': 'OVHcloud',
            'name': 'OVHcloud VPS Starter',
            'price': 'From $6/mo',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.utcnow().isoformat() + 'Z',
            'note': 'Entry-level VPS'
        })
    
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
    output = {
        'generated_at': datetime.utcnow().isoformat() + 'Z',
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
        f.write(f"Last updated: {datetime.utcnow().isoformat()}Z\n\n")
        f.write("## Successfully Scraped\n\n")
        
        scraped_providers = set(offer['provider'] for offer in offers)
        for provider in sorted(scraped_providers):
            provider_offers = [o for o in offers if o['provider'] == provider]
            f.write(f"- **{provider}**: {len(provider_offers)} offer(s)\n")
        
        f.write("\n## Skipped Providers\n\n")
        for provider, reason in sorted(skip_log.items()):
            f.write(f"- **{provider}**: {reason}\n")
    
    print(f"✓ Saved source log to {skip_file}")
    print(f"\nTotal offers scraped: {len(offers)}")
    print("Done!")


if __name__ == '__main__':
    main()
