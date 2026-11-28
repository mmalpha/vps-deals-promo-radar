# VPS Provider Sources

Last updated: 2026-11-28T08:53:41.444384Z

## Extraction Requirements

Per project policy, only emit offers when all three can be bound from same HTML context:
1. Real plan/product name from the page
2. Price actually written there
3. Explicit billing period (per month, per year, etc.)

**Quality over quantity**: Empty priced list + official links is better than wrong prices.

## Successfully Scraped

- **Contabo**: 6 offer(s) - Extracted from visible card: Cloud VPS 18 €49.00/month Including VAT
- **DigitalOcean**: 3 offer(s) - Extracted from pricing table: 512 MiB/1 vCPU at $4.00/mo
- **Hetzner**: 20 offer(s) - Extracted from plan table: CX23 €5.99 per month excl. VAT
- **OVHcloud**: 4 offer(s) - Extracted from plan listing: 2027 VPS-1 From $4.54/month

## Skipped Providers

- **Linode**: Failed to fetch page (likely HTTP 403 or connection error)
- **RackNerd**: Cannot reliably bind plan names with prices and periods in same context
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
