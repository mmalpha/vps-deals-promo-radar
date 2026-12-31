#!/usr/bin/env python3
"""
VPS Deals Scraper
Fetches public VPS promotional deals from official provider pages.
Only uses public HTTP, no API keys, no paid APIs, no runtime LLM.
Only emits prices that are actually extracted from the page content.
"""

import json
import os
import sys
import urllib.request
import urllib.error
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Dict, Optional, Tuple

USER_AGENT = 'Mozilla/5.0 (compatible; VPSDealsBot/1.0; +https://github.com/mmalpha/vps-deals-promo-radar)'
FETCH_ATTEMPTS = 2  # initial request plus one retry
FETCH_RETRY_DELAY_SECONDS = 2

# Providers whose official pages are expected to yield bindable monthly prices.
# RackNerd is omitted on purpose: its page cannot bind plan name, price, and period.
EXPECTED_PRICED_PROVIDERS = (
    'Hetzner',
    'Vultr',
    'DigitalOcean',
    'Linode',
    'Contabo',
    'OVHcloud',
)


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


def format_fetch_error(url: str, exc: Exception) -> str:
    """Return a short fetch error that includes HTTP status when available."""
    if isinstance(exc, urllib.error.HTTPError):
        reason = exc.reason or 'HTTP error'
        return f"HTTP {exc.code} {reason} for {url}"
    if isinstance(exc, urllib.error.URLError):
        return f"URL error for {url}: {exc.reason}"
    return f"{type(exc).__name__} for {url}: {exc}"


def fetch_url(url: str, timeout: int = 10) -> Tuple[Optional[str], Optional[str]]:
    """
    Fetch URL content with the project user agent.
    Retries once after a failure. Does not change identity or bypass blocking.
    Returns (html, error). error is None on success.
    """
    last_error = None
    for attempt in range(1, FETCH_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as response:
                html = response.read().decode('utf-8', errors='ignore')
                return html, None
        except Exception as e:
            last_error = format_fetch_error(url, e)
            print(f"Failed to fetch {url} (attempt {attempt}/{FETCH_ATTEMPTS}): {last_error}")
            if attempt < FETCH_ATTEMPTS:
                time.sleep(FETCH_RETRY_DELAY_SECONDS)
    return None, last_error


def scrape_hetzner() -> tuple[List[Dict], Optional[str]]:
    """Scrape Hetzner Cloud pricing pages."""
    deals = []
    fetch_errors = []
    
    # Use official plan table URLs (not marketing overview)
    plan_urls = [
        ('https://www.hetzner.com/cloud/cost-optimized/', 'Cost-Optimized'),
        ('https://www.hetzner.com/cloud/regular-performance/', 'Regular Performance'),
    ]
    
    for url, category in plan_urls:
        html, fetch_error = fetch_url(url)
        if not html:
            fetch_errors.append(fetch_error or f"Failed to fetch {url}")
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
        if fetch_errors and len(fetch_errors) == len(plan_urls):
            return [], '; '.join(fetch_errors)
        if fetch_errors:
            return [], (
                "Could not extract plan pricing from official plan tables; "
                + '; '.join(fetch_errors)
            )
        return [], "Could not extract plan pricing from official plan tables"
    
    return deals, None


def scrape_vultr() -> tuple[List[Dict], Optional[str]]:
    """Scrape Vultr pricing page."""
    url = "https://www.vultr.com/pricing/"
    html, fetch_error = fetch_url(url)
    if not html:
        return [], fetch_error or "Failed to fetch page"
    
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
    html, fetch_error = fetch_url(url)
    if not html:
        return [], fetch_error or "Failed to fetch page"
    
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
    html, fetch_error = fetch_url(url)
    if not html:
        return [], fetch_error or "Failed to fetch page"
    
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


def normalize_written_price(raw: str) -> Optional[Tuple[str, str]]:
    """
    Normalize a price actually written on the page.
    Accepts €6.40, $7.70, £6.30, 6,40 € and similar.
    Returns (currency_symbol, amount_with_dot) or None.
    """
    if not raw:
        return None
    text = raw.replace('\xa0', ' ').strip()
    match = re.fullmatch(
        r'(?:(?P<sym_before>[€$£])\s*(?P<amt_before>\d+(?:[.,]\d{1,2})?)|'
        r'(?P<amt_after>\d+(?:[.,]\d{1,2})?)\s*(?P<sym_after>[€$£]))',
        text,
    )
    if not match:
        return None
    symbol = match.group('sym_before') or match.group('sym_after')
    amount = (match.group('amt_before') or match.group('amt_after')).replace(',', '.')
    if '.' not in amount:
        amount = f'{amount}.00'
    elif len(amount.split('.', 1)[1]) == 1:
        amount = f'{amount}0'
    return symbol, amount


def _html_attrs_are_hidden(attrs: str) -> bool:
    """Return True when an element is marked hidden in class or inline style."""
    class_match = re.search(r'class="([^"]*)"', attrs, re.IGNORECASE)
    classes = class_match.group(1).split() if class_match else []
    if 'hidden' in classes:
        return True
    return bool(re.search(r'display\s*:\s*none', attrs, re.IGNORECASE))


def contabo_visible_vat_label(card_html: str) -> Optional[str]:
    """
    Return a VAT label only when exactly one of Including VAT / Excluding VAT
    is present on the card without being hidden. Hidden SSR labels are not
    treated as verified VAT status.
    """
    visible = []
    for class_name, label in (
        ('incl-vat-text', 'Including VAT'),
        ('excl-vat-text', 'Excluding VAT'),
    ):
        match = re.search(
            rf'<span([^>]*\b{class_name}\b[^>]*)>',
            card_html,
            re.IGNORECASE,
        )
        if match and not _html_attrs_are_hidden(match.group(1)):
            visible.append(label)
    if len(visible) == 1:
        return visible[0]
    return None


def extract_contabo_current_monthly_price(card_html: str) -> Optional[str]:
    """
    Bind the current monthly price from .price-wrapper on one plan card.
    The live card splits the amount across .currency-symbol, .pre-decimal-col,
    and .decimal, next to / month. .previous-price is the crossed-out original
    and is ignored. Returns a normalized price such as €5.76, or None.
    """
    wrapper = re.search(
        r'class="[^"]*\bprice-wrapper\b[^"]*"[\s\S]*?(?:class="[^"]*\bnet-price-wrapper\b|$)',
        card_html,
        re.IGNORECASE,
    )
    if not wrapper:
        return None
    wrapper_html = wrapper.group(0)

    if not re.search(r'/\s*month', wrapper_html, re.IGNORECASE):
        return None

    currency = re.search(
        r'class="currency-symbol">\s*([€$£])\s*<',
        wrapper_html,
        re.IGNORECASE,
    )
    whole = re.search(
        r'class="pre-decimal-col">\s*(\d+)\s*<',
        wrapper_html,
        re.IGNORECASE,
    )
    fraction = re.search(
        r'class="decimal">\s*(\d{1,2})\s*<',
        wrapper_html,
        re.IGNORECASE,
    )
    if not currency or not whole or not fraction:
        return None

    amount = f"{whole.group(1)}.{fraction.group(1).zfill(2)}"
    return f'{currency.group(1)}{amount}'


def extract_contabo_offers_from_html(html: str, url: str) -> List[Dict]:
    """
    Bind each Cloud VPS plan name to the current monthly price on that same card.
    The current Contabo cards write the plan name first, then the crossed-out
    .previous-price, then the current price inside .price-wrapper, then / month.
    Cards that cannot bind plan name, current price, and monthly period from the
    same context are omitted. VAT is labeled only when a card shows one visible
    Including VAT or Excluding VAT marker.
    """
    deals = []
    seen_plans = set()
    headings = list(re.finditer(r'<h2[^>]*>\s*(Cloud VPS \d+)\s*</h2>', html, re.IGNORECASE))

    for index, heading in enumerate(headings):
        plan_name = re.sub(r'\s+', ' ', heading.group(1)).strip()
        if plan_name in seen_plans:
            continue

        start = heading.start()
        end = headings[index + 1].start() if index + 1 < len(headings) else min(len(html), start + 20000)
        card_html = html[start:end]

        price_text = extract_contabo_current_monthly_price(card_html)
        if not price_text:
            continue

        vat_label = contabo_visible_vat_label(card_html)
        has_intro_term = bool(re.search(r'for the first 24 months', card_html, re.IGNORECASE))
        note_parts = []
        if vat_label:
            note_parts.append(vat_label)
        if has_intro_term:
            note_parts.append('for the first 24 months')
        extracted_text = f'{plan_name} {price_text}/month'
        extraction_method = f'Extracted from plan card: {plan_name} {price_text}/month'
        if vat_label:
            extracted_text = f'{extracted_text} {vat_label}'
            extraction_method = f'{extraction_method} {vat_label}'

        seen_plans.add(plan_name)
        deal = {
            'provider': 'Contabo',
            'name': f'Contabo {plan_name}',
            'price': f'{price_text}/month',
            'url': url,
            'source_url': url,
            'scraped_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'extracted_text': extracted_text,
            'extraction_method': extraction_method,
        }
        if note_parts:
            deal['note'] = ' '.join(note_parts)
        deals.append(deal)

    return deals


def scrape_contabo() -> tuple[List[Dict], Optional[str]]:
    """Scrape Contabo VPS pricing from each plan card."""
    url = "https://contabo.com/en/vps/"
    html, fetch_error = fetch_url(url)
    if not html:
        return [], fetch_error or "Failed to fetch page"

    deals = extract_contabo_offers_from_html(html, url)
    if not deals:
        return [], "Could not bind Cloud VPS plan name, current price, and monthly period on the same card"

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
    html, fetch_error = fetch_url(url)
    if not html:
        return [], fetch_error or "Failed to fetch page"
    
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
            'note': 'Visit official page for current pricing. Plans: Cloud VPS 4, Cloud VPS 6, Cloud VPS 8, Cloud VPS 12, Cloud VPS 16, Cloud VPS 18'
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


def missing_expected_providers(offers: List[Dict], skip_log: Dict[str, str]) -> List[Tuple[str, str]]:
    """Return expected priced providers that contributed no current offers."""
    scraped = {offer['provider'] for offer in offers}
    missing = []
    for provider in EXPECTED_PRICED_PROVIDERS:
        if provider not in scraped:
            missing.append((provider, skip_log.get(provider, 'No offers found')))
    return missing


def emit_github_annotation(level: str, message: str) -> None:
    """Emit a GitHub Actions annotation when running in Actions."""
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        print(f'::{level}::{message}')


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

        missing = missing_expected_providers(offers, skip_log)
        f.write("\n## Expected Providers Missing Prices\n\n")
        if missing:
            f.write(
                "These providers are expected to contribute bindable monthly prices. "
                "The current scrape did not keep any previous stale price for them.\n\n"
            )
            for provider, reason in missing:
                f.write(f"- **{provider}**: {reason}\n")
        else:
            f.write("None. Every expected priced provider contributed at least one current offer.\n")
    
    print(f"✓ Saved source log to {skip_file}")
    print(f"\nTotal priced offers scraped: {len(offers)}")
    print(f"Provider links for manual verification: {len(provider_links)}")

    missing = missing_expected_providers(offers, skip_log)
    if missing:
        print("\nExpected providers missing prices:")
        for provider, reason in missing:
            message = f"{provider} yielded no prices: {reason}"
            print(f"  - {message}")
            emit_github_annotation('error', message)
        print("Done with missing expected providers.")
        sys.exit(1)

    print("Done!")


if __name__ == '__main__':
    main()
