# VPS Provider Sources

Last updated: 2026-11-28T08:40:18.622509Z

## Extraction Requirements

Per project policy, only emit offers when all three can be bound from same HTML context:
1. Real plan/product name from the page
2. Price actually written there
3. Explicit billing period (per month, per year, etc.)

**Quality over quantity**: Empty priced list + official links is better than wrong prices.

## Successfully Scraped

None. All providers require manual verification due to complex page structures.


## Skipped Providers

- **Contabo**: Could not extract VPS plan pricing with names and periods
- **DigitalOcean**: Could not extract plan pricing with names and periods
- **Hetzner**: Could not extract category pricing with plan names and periods
- **Linode**: Failed to fetch page (likely HTTP 403 or connection error)
- **OVHcloud**: Could not extract VPS plan pricing with names and periods
- **RackNerd**: Could not extract plan pricing with names and periods
- **Vultr**: Failed to fetch page (HTTP 403 or connection error)

## Provider Links (For Manual Verification)

- **Hetzner**: https://www.hetzner.com/cloud
  - Visit official page for current pricing. Categories: Cost-Optimized, Regular Performance, General Purpose
- **DigitalOcean**: https://www.digitalocean.com/pricing/droplets
  - Visit official page for current pricing. Plans: Basic, Premium Intel, Premium AMD, etc.
- **Vultr**: https://www.vultr.com/pricing/
  - Visit official page for current pricing. Plans: Cloud Compute, High Frequency, Optimized Cloud
- **Linode**: https://www.linode.com/pricing/
  - Visit official page for current pricing. Plans: Shared CPU, Dedicated CPU, High Memory
- **Contabo**: https://contabo.com/en/vps/
  - Visit official page for current pricing. Plans: VPS S, VPS M, VPS L, VPS XL
- **RackNerd**: https://www.racknerd.com/
  - Visit official page for current promotions and pricing
- **OVHcloud**: https://www.ovhcloud.com/en/vps/
  - Visit official page for current pricing. Plans: Starter, Essential, Comfort, Elite
