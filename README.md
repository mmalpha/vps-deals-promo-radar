# VPS Deals - Promo Radar 🚀

An independent, self-updating directory of VPS and cloud server promotional deals from official provider websites.

**Brand:** vps-deals  
**Niche:** VPS / Cloud Server Promotional Deals  
**Deployment:** Cloudflare Pages (zero-server, free hosting)

## 🌟 Features

- **100% Real Data**: Only actual offers scraped from official provider websites
- **Daily Updates**: Automated scraping via GitHub Actions
- **Source Attribution**: Every deal links back to the official source
- **No Fake Data**: No invented prices, coupons, or commission rates
- **Privacy-First**: No cookies, no tracking, no user data collection
- **Fast & Free**: Static site deployed on Cloudflare Pages

## 🎯 Supported Providers

Currently tracking deals from:

- DigitalOcean
- Vultr
- Hetzner Cloud
- Linode/Akamai
- OVHcloud
- Contabo
- RackNerd
- And more...

Each provider's official pricing/deals pages are checked daily for updates.

## 🚀 Local Development

### Prerequisites

- Python 3.11+ (uses Python stdlib, minimal dependencies)
- Git

### Run Locally

1. **Clone the repository:**
   ```bash
   git clone https://github.com/mmalpha/vps-deals-promo-radar.git
   cd vps-deals-promo-radar
   ```

2. **Run the scraper:**
   ```bash
   python scraper.py
   ```
   This creates `data/offers.json` with real scraped deals and `data/sources.md` with provider logs.

3. **Build the static site:**
   ```bash
   python build.py
   ```
   This generates the complete static site in the `site/` directory.

4. **Preview locally:**
   ```bash
   cd site
   python -m http.server 8000
   ```
   Open http://localhost:8000 in your browser.

## 📦 Deployment to Cloudflare Pages

### Setup Instructions

1. **Connect Repository to Cloudflare Pages:**
   - Log in to [Cloudflare Dashboard](https://dash.cloudflare.com/)
   - Go to Workers & Pages → Create Application → Pages → Connect to Git
   - Select the `mmalpha/vps-deals-promo-radar` repository

2. **Configure Build Settings:**
   - **Build command:** `python build.py`
   - **Build output directory:** `site/`
   - **Environment variables:** None required (uses Python stdlib)

3. **Deploy:**
   - Cloudflare Pages will automatically deploy on every push to the main branch
   - The GitHub Actions workflow updates `data/offers.json` daily
   - Each data commit triggers a new Cloudflare Pages build

### Custom Domain (Recommended)

**Important:** Register a custom domain early. Domain age is a valuable SEO asset for content sites.

To add a custom domain:
1. Go to your Cloudflare Pages project
2. Navigate to Custom Domains
3. Add your domain (e.g., `vps-deals.com`)
4. Follow Cloudflare's DNS configuration instructions

**Note:** We do not register domains for you. Choose a memorable, brandable domain name.

## 💰 Affiliate Links (Future)

Currently, all CTAs link directly to official provider offer pages.

### How to Add Affiliate IDs

1. Create `config.json` in the root directory:
   ```json
   {
     "affiliate_ids": {
       "DigitalOcean": "your-do-referral-id",
       "Vultr": "your-vultr-ref",
       "Hetzner": "your-hetzner-ref"
     }
   }
   ```

2. Modify `build.py` to inject referral parameters when generating links.

3. **Never commit real affiliate IDs to public repos.** Use environment variables or Cloudflare Pages secrets.

**Policy:** Do not invent commission rates. Only add affiliate links for programs you've actually joined with proper disclosure.

## 📊 Data Quality Policy

This project follows strict data integrity rules:

✅ **DO:**
- Scrape only from official provider websites
- Link every deal to its source URL
- Record skip reasons when scraping fails
- Use factual titles and prices
- Update data regularly

❌ **DON'T:**
- Invent fake deals or prices
- Copy large marketing text (copyright)
- Use anti-bot bypass tools
- Fabricate sample data
- Hide data sources

## 🤖 GitHub Actions Workflow

The `.github/workflows/update.yml` workflow:

- Runs daily at 3:00 AM UTC (off-peak hours)
- Executes `scraper.py` to fetch latest deals
- Retries a failed provider fetch once, then records the HTTP status or error
- Commits updated `data/offers.json` and `data/sources.md` back to the main branch
- Fails the run when an expected priced provider contributes no current offers
- Does not keep a previous stale price when the current scrape fails
- Does NOT commit `site/` (Cloudflare Pages builds it)
- Prevents infinite loops (only commits data files, not workflow changes)
- Does not bypass provider blocking if a site refuses the GitHub Actions request

**Permissions:** The workflow has `contents: write` to commit data updates.

## 📁 Project Structure

```
vps-deals-promo-radar/
├── scraper.py              # Scrapes official provider pages
├── build.py                # Generates static site from data
├── templates/              # HTML templates
│   ├── index.html         # Homepage
│   ├── provider.html      # Individual provider pages
│   └── compare.html       # Comparison table
├── data/                   # Scraped data (committed)
│   ├── offers.json        # All current deals
│   └── sources.md         # Provider scrape log
├── site/                   # Generated static site (not committed)
│   ├── index.html
│   ├── provider-*.html
│   ├── compare.html
│   └── css/style.css
├── .github/workflows/
│   └── update.yml         # Daily scraper automation
├── robots.txt             # SEO & crawler directives
└── README.md              # This file
```

## 🌐 SEO & Indexing

The site includes:
- Semantic HTML5 markup
- Meta descriptions and Open Graph tags
- `robots.txt` for crawler guidance
- Source attribution on every deal (builds trust)
- Fast load times (static HTML/CSS)
- Mobile-responsive design

**Recommended:** Submit your Cloudflare Pages URL to Google Search Console after deployment.

## ⚠️ Disclaimer

This is an **independent deals directory**, not affiliated with any hosting company.

- **No Guarantees:** Prices and availability may change without notice
- **Verify Pricing:** Always check the official provider website before purchase
- **No Liability:** We are not responsible for pricing errors or outdated information
- **Independent:** This site is not endorsed by or affiliated with the VPS providers listed

## 📄 License

Open source under MIT License. Use freely, attribute generously.

## 🤝 Contributing

Contributions welcome! To add a new provider:

1. Fork the repository
2. Add a scraper function in `scraper.py` for the new provider
3. Test locally: `python scraper.py && python build.py`
4. Submit a pull request with your changes

**Scraping Guidelines:**
- Only public data, no authentication required
- Respect robots.txt
- Use polite delays between requests
- Handle errors gracefully (skip provider, don't crash)

## 📧 Contact

For questions or issues, open a GitHub issue in this repository.

---

## 🇨🇳 中文说明

**VPS优惠雷达** - 独立的VPS和云服务器促销优惠目录

- **每日自动更新**：通过GitHub Actions从官方网站抓取真实优惠
- **来源可追溯**：每个优惠都链接回官方来源页面
- **零服务器部署**：静态站点，部署在Cloudflare Pages（免费）
- **无追踪**：不使用Cookie，不收集用户数据

**本地运行：**
```bash
python scraper.py    # 抓取优惠数据
python build.py      # 生成静态网站
```

**Cloudflare Pages部署设置：**
- 构建命令：`python build.py`
- 输出目录：`site/`

**重要提醒：** 建议尽早注册自定义域名，域名年龄对SEO有利。

此项目遵循严格的数据真实性政策，不捏造价格和优惠信息。
