#!/usr/bin/env python3
"""
Static Site Builder for VPS Deals
Reads data/offers.json and generates static HTML site in site/ directory.
"""

import json
import shutil
from pathlib import Path
from datetime import datetime
from string import Template


def load_offers():
    """Load offers from data/offers.json."""
    with open('data/offers.json', 'r', encoding='utf-8') as f:
        return json.load(f)


def load_template(name):
    """Load template file."""
    template_path = Path('templates') / name
    with open(template_path, 'r', encoding='utf-8') as f:
        return Template(f.read())


def group_by_provider(offers):
    """Group offers by provider."""
    providers = {}
    for offer in offers:
        provider = offer['provider']
        if provider not in providers:
            providers[provider] = []
        providers[provider].append(offer)
    return providers


def format_price(price):
    """Format price for display."""
    return price if price else "See website"


def build_index(data, providers_dict, site_dir):
    """Build index.html."""
    template = load_template('index.html')
    
    # Build provider cards - use provider_links if no priced offers
    provider_cards = []
    
    if providers_dict:
        # We have priced offers
        for provider, offers in sorted(providers_dict.items()):
            min_price = "Varies"
            for offer in offers:
                if offer.get('price'):
                    min_price = offer['price']
                    break
            
            card_html = f'''
            <div class="provider-card">
                <h3><a href="provider-{provider.lower().replace(" ", "-")}.html">{provider}</a></h3>
                <div class="price-badge">
                    <span class="amount">{min_price.split('/')[0]}</span>
                    <span class="period">{'/' + min_price.split('/')[1] if '/' in min_price else ''}</span>
                </div>
                <span class="offer-count">{len(offers)} offer(s) available</span>
                <a href="provider-{provider.lower().replace(" ", "-")}.html" class="btn">View All Plans →</a>
            </div>
            '''
            provider_cards.append(card_html)
    else:
        # No priced offers - show provider links instead
        for link in data.get('provider_links', []):
            card_html = f'''
            <div class="provider-card">
                <h3><a href="{link['url']}" target="_blank" rel="noopener">{link['provider']}</a></h3>
                <div class="note">{link['note']}</div>
                <a href="{link['url']}" target="_blank" rel="noopener" class="btn">Visit Official Page →</a>
            </div>
            '''
            provider_cards.append(card_html)
    
    # Build recent deals (or message if none)
    if data['offers']:
        recent_deals = []
        for offer in data['offers'][:10]:
            price_display = format_price(offer.get('price'))
            price_parts = price_display.split('/') if '/' in price_display else [price_display, '']
            
            deal_html = f'''
            <div class="deal-item">
                <span class="provider">{offer['provider']}</span>
                <h4><a href="{offer['url']}" target="_blank" rel="noopener">{offer['name']}</a></h4>
                <div class="price-badge">
                    <span class="amount">{price_parts[0]}</span>
                    <span class="period">{'/' + price_parts[1] if len(price_parts) > 1 and price_parts[1] else ''}</span>
                </div>
                {f'<div class="note">{offer["note"]}</div>' if offer.get('note') else ''}
                <a href="{offer['source_url']}" target="_blank" rel="noopener" class="source">Official Source</a>
            </div>
            '''
            recent_deals.append(deal_html)
        recent_deals_html = ''.join(recent_deals)
    else:
        recent_deals_html = '''
        <div class="disclaimer">
            <h3>🔍 Manual Verification Required</h3>
            <p>Due to complex JavaScript-rendered pricing pages, automatic price extraction cannot reliably bind plan names, prices, and billing periods from the same HTML context.</p>
            <p><strong>Please visit the official provider pages above to view current pricing.</strong></p>
            <p>This directory follows a strict no-fake-data policy: an empty list with verified links is better than publishing wrong or unverifiable prices.</p>
        </div>
        '''
    
    html = template.substitute(
        provider_cards=''.join(provider_cards),
        recent_deals=recent_deals_html,
        total_offers=data['offer_count'],
        total_providers=len(providers_dict) if providers_dict else len(data.get('provider_links', [])),
        last_updated=data['generated_at']
    )
    
    output_file = site_dir / 'index.html'
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html)
    
    print(f"✓ Built {output_file}")


def build_provider_pages(providers_dict, site_dir):
    """Build individual provider pages."""
    if not providers_dict:
        print("  Skipped provider pages (no priced offers)")
        return
        
    template = load_template('provider.html')
    
    for provider, offers in providers_dict.items():
        # Build offer list
        offer_items = []
        for offer in offers:
            price_display = format_price(offer.get('price'))
            price_parts = price_display.split('/') if '/' in price_display else [price_display, '']
            
            offer_html = f'''
            <div class="offer-card">
                <h3>{offer['name']}</h3>
                <div class="price-badge">
                    <span class="amount">{price_parts[0]}</span>
                    <span class="period">{'/' + price_parts[1] if len(price_parts) > 1 and price_parts[1] else ''}</span>
                </div>
                {f'<div class="note">{offer["note"]}</div>' if offer.get('note') else ''}
                <div class="offer-meta">
                    <small>Last verified: {offer['scraped_at'][:10]}</small>
                </div>
                <a href="{offer['url']}" target="_blank" rel="noopener" class="btn">View Plan Details →</a>
                <a href="{offer['source_url']}" target="_blank" rel="noopener" class="source-link">Official Source</a>
            </div>
            '''
            offer_items.append(offer_html)
        
        html = template.substitute(
            provider_name=provider,
            offer_count=len(offers),
            offers=''.join(offer_items)
        )
        
        filename = f"provider-{provider.lower().replace(' ', '-')}.html"
        output_file = site_dir / filename
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html)
        
        print(f"✓ Built {output_file}")


def build_compare_page(data, providers_dict, site_dir):
    """Build comparison page."""
    template = load_template('compare.html')
    
    # Build comparison table rows or message if none
    if data['offers']:
        rows = []
        for offer in data['offers']:
            row = f'''
            <tr>
                <td><strong>{offer['provider']}</strong></td>
                <td><a href="{offer['url']}" target="_blank" rel="noopener">{offer['name']}</a></td>
                <td class="price">{format_price(offer.get('price'))}</td>
                <td>{offer.get('note', '-')}</td>
                <td><a href="{offer['source_url']}" target="_blank" rel="noopener">🔗 Source</a></td>
            </tr>
            '''
            rows.append(row)
        comparison_html = ''.join(rows)
    else:
        comparison_html = '''
        <tr>
            <td colspan="5" style="text-align: center; padding: 40px;">
                <strong>No automatically extracted pricing available.</strong><br><br>
                Modern VPS provider pages use complex JavaScript rendering that prevents reliable automatic extraction
                of plan names, prices, and billing periods from the same context.<br><br>
                Please visit the <a href="index.html">homepage</a> for official provider links.
            </td>
        </tr>
        '''
    
    html = template.substitute(
        total_offers=data['offer_count'],
        comparison_rows=comparison_html
    )
    
    output_file = site_dir / 'compare.html'
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html)
    
    print(f"✓ Built {output_file}")


def copy_static_assets(site_dir):
    """Copy or create static assets."""
    # Create CSS file
    css_dir = site_dir / 'css'
    css_dir.mkdir(exist_ok=True)
    
    css_content = '''
:root {
    --primary-color: #2563eb;
    --primary-dark: #1e40af;
    --secondary-color: #10b981;
    --accent-color: #f59e0b;
    --text-dark: #1f2937;
    --text-medium: #4b5563;
    --text-light: #6b7280;
    --border-color: #e5e7eb;
    --background: #f9fafb;
    --card-background: #ffffff;
    --success-bg: #d1fae5;
    --success-text: #065f46;
    --warning-bg: #fef3c7;
    --warning-text: #92400e;
}

* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    line-height: 1.6;
    color: var(--text-dark);
    background: var(--background);
    -webkit-font-smoothing: antialiased;
}

.container {
    max-width: 1280px;
    margin: 0 auto;
    padding: 0 24px;
}

header {
    background: linear-gradient(135deg, #1e40af 0%, #2563eb 50%, #3b82f6 100%);
    color: white;
    padding: 60px 0 50px;
    margin-bottom: 48px;
    box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
}

header .container {
    text-align: center;
}

header h1 {
    font-size: 3rem;
    font-weight: 800;
    margin-bottom: 12px;
    letter-spacing: -0.025em;
}

header h1::before {
    content: "🚀 ";
    font-size: 2.5rem;
}

header p {
    font-size: 1.25rem;
    opacity: 0.95;
    font-weight: 400;
}

nav {
    background: var(--card-background);
    padding: 16px 24px;
    margin-bottom: 40px;
    border-radius: 12px;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
    display: flex;
    gap: 32px;
    align-items: center;
    flex-wrap: wrap;
}

nav a {
    color: var(--primary-color);
    text-decoration: none;
    font-weight: 600;
    font-size: 15px;
    transition: color 0.2s;
    display: flex;
    align-items: center;
    gap: 6px;
}

nav a:hover {
    color: var(--primary-dark);
}

section {
    margin-bottom: 56px;
}

section > h2 {
    font-size: 2rem;
    font-weight: 700;
    color: var(--text-dark);
    margin-bottom: 24px;
    padding-bottom: 12px;
    border-bottom: 3px solid var(--primary-color);
    display: inline-block;
}

.stats {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 24px;
    margin-bottom: 48px;
}

.stat-box {
    background: var(--card-background);
    padding: 32px 24px;
    border-radius: 12px;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
    text-align: center;
    border-top: 4px solid var(--primary-color);
    transition: transform 0.2s, box-shadow 0.2s;
}

.stat-box:hover {
    transform: translateY(-4px);
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.stat-box h2 {
    font-size: 2.75rem;
    font-weight: 800;
    background: linear-gradient(135deg, var(--primary-color), var(--secondary-color));
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    margin-bottom: 8px;
    line-height: 1.2;
}

.stat-box p {
    color: var(--text-medium);
    font-size: 1rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}

.provider-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
    gap: 24px;
    margin-bottom: 48px;
}

.provider-card, .offer-card {
    background: var(--card-background);
    padding: 28px;
    border-radius: 12px;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
    transition: all 0.3s ease;
    border: 2px solid transparent;
    display: flex;
    flex-direction: column;
    height: 100%;
}

.provider-card:hover, .offer-card:hover {
    transform: translateY(-6px);
    box-shadow: 0 12px 24px rgba(0, 0, 0, 0.12);
    border-color: var(--primary-color);
}

.provider-card h3, .offer-card h3 {
    color: var(--text-dark);
    margin-bottom: 16px;
    font-size: 1.5rem;
    font-weight: 700;
    line-height: 1.3;
}

.provider-card h3 a, .offer-card h3 a {
    color: inherit;
    text-decoration: none;
    transition: color 0.2s;
}

.provider-card h3 a:hover {
    color: var(--primary-color);
}

.price-badge {
    display: inline-flex;
    align-items: baseline;
    gap: 4px;
    background: linear-gradient(135deg, var(--primary-color), #3b82f6);
    color: white;
    padding: 12px 20px;
    border-radius: 8px;
    font-weight: 700;
    margin: 16px 0;
    box-shadow: 0 4px 6px rgba(37, 99, 235, 0.3);
}

.price-badge .amount {
    font-size: 2rem;
    line-height: 1;
}

.price-badge .period {
    font-size: 0.95rem;
    opacity: 0.9;
    font-weight: 600;
}

.price {
    font-size: 2rem;
    color: var(--primary-color);
    font-weight: 800;
    margin: 16px 0;
    line-height: 1.2;
}

.offer-count {
    color: var(--text-medium);
    font-size: 1rem;
    font-weight: 600;
    padding: 8px 16px;
    background: var(--success-bg);
    color: var(--success-text);
    border-radius: 6px;
    display: inline-block;
    margin-bottom: 16px;
}

.btn {
    display: inline-block;
    background: var(--primary-color);
    color: white;
    padding: 14px 28px;
    text-decoration: none;
    border-radius: 8px;
    margin-top: auto;
    transition: all 0.2s;
    font-weight: 600;
    font-size: 15px;
    text-align: center;
    box-shadow: 0 2px 4px rgba(37, 99, 235, 0.3);
}

.btn:hover {
    background: var(--primary-dark);
    transform: translateY(-2px);
    box-shadow: 0 4px 8px rgba(37, 99, 235, 0.4);
}

.note {
    color: var(--text-medium);
    font-size: 0.95rem;
    margin: 12px 0;
    padding: 12px;
    background: var(--background);
    border-radius: 6px;
    border-left: 3px solid var(--accent-color);
}

.source, .source-link {
    display: inline-block;
    color: var(--text-light);
    font-size: 0.875rem;
    margin-top: 12px;
    text-decoration: none;
    font-weight: 500;
    transition: color 0.2s;
}

.source::before, .source-link::before {
    content: "🔗 ";
    font-size: 0.85em;
}

.source:hover, .source-link:hover {
    color: var(--primary-color);
    text-decoration: underline;
}

.deal-item {
    background: var(--card-background);
    padding: 24px;
    border-radius: 12px;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
    transition: all 0.3s ease;
    border-left: 4px solid var(--primary-color);
}

.deal-item:hover {
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}

.deal-item h4 {
    font-size: 1.25rem;
    font-weight: 700;
    margin-bottom: 12px;
    color: var(--text-dark);
}

.deal-item h4 a {
    color: inherit;
    text-decoration: none;
    transition: color 0.2s;
}

.deal-item h4 a:hover {
    color: var(--primary-color);
}

.deal-item .provider {
    display: inline-block;
    background: var(--primary-color);
    color: white;
    padding: 4px 12px;
    border-radius: 4px;
    font-size: 0.875rem;
    font-weight: 600;
    margin-bottom: 12px;
}

table {
    width: 100%;
    background: var(--card-background);
    border-radius: 12px;
    overflow: hidden;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
    border: 1px solid var(--border-color);
}

th, td {
    padding: 16px 20px;
    text-align: left;
    border-bottom: 1px solid var(--border-color);
}

th {
    background: linear-gradient(135deg, var(--primary-color), #3b82f6);
    color: white;
    font-weight: 700;
    font-size: 0.95rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}

td {
    font-size: 0.95rem;
    color: var(--text-dark);
}

td.price {
    font-weight: 700;
    color: var(--primary-color);
    font-size: 1.1rem;
}

tr:last-child td {
    border-bottom: none;
}

tbody tr {
    transition: background-color 0.2s;
}

tbody tr:hover {
    background: var(--background);
}

.disclaimer {
    background: linear-gradient(135deg, var(--warning-bg), #fef3c7);
    border: 2px solid var(--accent-color);
    padding: 28px;
    border-radius: 12px;
    margin: 40px 0;
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
}

.disclaimer h3 {
    color: var(--warning-text);
    margin-bottom: 16px;
    font-size: 1.5rem;
    font-weight: 700;
}

.disclaimer p {
    color: var(--warning-text);
    margin: 10px 0;
    line-height: 1.7;
    font-size: 0.95rem;
}

.disclaimer p strong {
    font-weight: 700;
}

footer {
    text-align: center;
    padding: 48px 24px;
    color: var(--text-light);
    border-top: 2px solid var(--border-color);
    margin-top: 80px;
    background: var(--card-background);
}

footer p {
    margin: 8px 0;
    font-size: 0.95rem;
}

footer a {
    color: var(--primary-color);
    text-decoration: none;
    font-weight: 600;
    transition: color 0.2s;
}

footer a:hover {
    color: var(--primary-dark);
    text-decoration: underline;
}

.offer-meta {
    margin-top: 16px;
    color: var(--text-light);
    font-size: 0.875rem;
}

@media (max-width: 768px) {
    header {
        padding: 40px 0 36px;
    }
    
    header h1 {
        font-size: 2rem;
    }
    
    header p {
        font-size: 1.1rem;
    }
    
    .provider-grid {
        grid-template-columns: 1fr;
    }
    
    .stats {
        grid-template-columns: 1fr;
    }
    
    section > h2 {
        font-size: 1.75rem;
    }
    
    nav {
        padding: 12px 16px;
        gap: 20px;
    }
    
    table {
        font-size: 0.875rem;
    }
    
    th, td {
        padding: 12px 10px;
    }
}

@media (max-width: 480px) {
    .price-badge .amount {
        font-size: 1.5rem;
    }
    
    .stat-box h2 {
        font-size: 2rem;
    }
}
'''
    
    with open(css_dir / 'style.css', 'w', encoding='utf-8') as f:
        f.write(css_content)
    
    print(f"✓ Created CSS stylesheet")


def main():
    """Main build process."""
    print("VPS Deals Site Builder v1")
    print("=" * 50)
    
    # Load data
    print("Loading offers data...")
    data = load_offers()
    print(f"✓ Loaded {data['offer_count']} offers")
    
    # Prepare site directory
    site_dir = Path('site')
    if site_dir.exists():
        shutil.rmtree(site_dir)
    site_dir.mkdir()
    
    # Group offers by provider
    providers_dict = group_by_provider(data['offers'])
    
    # Build pages
    print("\nBuilding pages...")
    build_index(data, providers_dict, site_dir)
    build_provider_pages(providers_dict, site_dir)
    build_compare_page(data, providers_dict, site_dir)
    
    # Copy static assets
    print("\nCreating static assets...")
    copy_static_assets(site_dir)
    
    print("\n" + "=" * 50)
    print(f"✓ Site built successfully in {site_dir}/")
    print(f"✓ Generated {len(list(site_dir.glob('*.html')))} HTML pages")
    print("✓ Ready for deployment!")


if __name__ == '__main__':
    main()
