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
                <p class="price">{min_price}</p>
                <p class="offer-count">{len(offers)} offer(s) available</p>
                <a href="provider-{provider.lower().replace(" ", "-")}.html" class="btn">View Deals →</a>
            </div>
            '''
            provider_cards.append(card_html)
    else:
        # No priced offers - show provider links instead
        for link in data.get('provider_links', []):
            card_html = f'''
            <div class="provider-card">
                <h3><a href="{link['url']}" target="_blank" rel="noopener">{link['provider']}</a></h3>
                <p class="note">{link['note']}</p>
                <a href="{link['url']}" target="_blank" rel="noopener" class="btn">Visit Official Page →</a>
            </div>
            '''
            provider_cards.append(card_html)
    
    # Build recent deals (or message if none)
    if data['offers']:
        recent_deals = []
        for offer in data['offers'][:10]:
            deal_html = f'''
            <div class="deal-item">
                <h4><a href="{offer['url']}" target="_blank" rel="noopener">{offer['name']}</a></h4>
                <p class="provider">{offer['provider']}</p>
                <p class="price">{format_price(offer.get('price'))}</p>
                {f'<p class="note">{offer["note"]}</p>' if offer.get('note') else ''}
                <a href="{offer['source_url']}" target="_blank" rel="noopener" class="source">Source</a>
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
            offer_html = f'''
            <div class="offer-card">
                <h3>{offer['name']}</h3>
                <p class="price">{format_price(offer.get('price'))}</p>
                {f'<p class="note">{offer["note"]}</p>' if offer.get('note') else ''}
                <div class="offer-meta">
                    <small>Scraped: {offer['scraped_at'][:10]}</small>
                </div>
                <a href="{offer['url']}" target="_blank" rel="noopener" class="btn">View Offer →</a>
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
                <td>{offer['provider']}</td>
                <td><a href="{offer['url']}" target="_blank" rel="noopener">{offer['name']}</a></td>
                <td class="price">{format_price(offer.get('price'))}</td>
                <td>{offer.get('note', '-')}</td>
                <td><a href="{offer['source_url']}" target="_blank" rel="noopener">Source</a></td>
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
* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    line-height: 1.6;
    color: #333;
    background: #f5f5f5;
}

.container {
    max-width: 1200px;
    margin: 0 auto;
    padding: 20px;
}

header {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    padding: 40px 20px;
    text-align: center;
    margin-bottom: 40px;
}

header h1 {
    font-size: 2.5rem;
    margin-bottom: 10px;
}

header p {
    font-size: 1.1rem;
    opacity: 0.9;
}

nav {
    background: white;
    padding: 15px;
    margin-bottom: 30px;
    border-radius: 8px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

nav a {
    color: #667eea;
    text-decoration: none;
    margin-right: 20px;
    font-weight: 500;
}

nav a:hover {
    text-decoration: underline;
}

.stats {
    display: flex;
    gap: 20px;
    margin-bottom: 40px;
    flex-wrap: wrap;
}

.stat-box {
    background: white;
    padding: 20px;
    border-radius: 8px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    flex: 1;
    min-width: 200px;
    text-align: center;
}

.stat-box h2 {
    font-size: 2rem;
    color: #667eea;
    margin-bottom: 5px;
}

.provider-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 20px;
    margin-bottom: 40px;
}

.provider-card, .offer-card, .deal-item {
    background: white;
    padding: 25px;
    border-radius: 8px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    transition: transform 0.2s, box-shadow 0.2s;
}

.provider-card:hover, .offer-card:hover {
    transform: translateY(-5px);
    box-shadow: 0 4px 12px rgba(0,0,0,0.15);
}

.provider-card h3, .offer-card h3 {
    color: #333;
    margin-bottom: 10px;
    font-size: 1.3rem;
}

.price {
    font-size: 1.5rem;
    color: #667eea;
    font-weight: bold;
    margin: 10px 0;
}

.offer-count {
    color: #666;
    font-size: 0.9rem;
}

.btn {
    display: inline-block;
    background: #667eea;
    color: white;
    padding: 10px 20px;
    text-decoration: none;
    border-radius: 5px;
    margin-top: 15px;
    transition: background 0.2s;
}

.btn:hover {
    background: #5568d3;
}

.note {
    color: #666;
    font-size: 0.9rem;
    margin: 10px 0;
}

.source, .source-link {
    display: inline-block;
    color: #667eea;
    font-size: 0.85rem;
    margin-top: 10px;
    text-decoration: none;
}

.source:hover, .source-link:hover {
    text-decoration: underline;
}

table {
    width: 100%;
    background: white;
    border-radius: 8px;
    overflow: hidden;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

th, td {
    padding: 15px;
    text-align: left;
    border-bottom: 1px solid #eee;
}

th {
    background: #667eea;
    color: white;
    font-weight: 600;
}

tr:last-child td {
    border-bottom: none;
}

tr:hover {
    background: #f9f9f9;
}

.disclaimer {
    background: #fff3cd;
    border: 1px solid #ffc107;
    padding: 20px;
    border-radius: 8px;
    margin: 30px 0;
}

.disclaimer h3 {
    color: #856404;
    margin-bottom: 10px;
}

.disclaimer p {
    color: #856404;
    margin: 5px 0;
}

footer {
    text-align: center;
    padding: 40px 20px;
    color: #666;
    border-top: 1px solid #ddd;
    margin-top: 60px;
}

.offer-meta {
    margin-top: 10px;
    color: #999;
}

@media (max-width: 768px) {
    header h1 {
        font-size: 1.8rem;
    }
    
    .provider-grid {
        grid-template-columns: 1fr;
    }
    
    .stats {
        flex-direction: column;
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
