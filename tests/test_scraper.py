#!/usr/bin/env python3
"""Unit tests for Contabo card binding, fetch retries, and missing-provider handling."""

import io
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import scraper


FIXTURE = Path(__file__).parent / 'fixtures' / 'contabo-vps-cards.html'
CONTABO_URL = 'https://contabo.com/en/vps/'


class ContaboExtractionTests(unittest.TestCase):
    def test_binds_current_monthly_price_from_each_card(self):
        html = FIXTURE.read_text(encoding='utf-8')
        deals = scraper.extract_contabo_offers_from_html(html, CONTABO_URL)

        by_name = {deal['name']: deal for deal in deals}
        self.assertEqual(
            {
                'Contabo Cloud VPS 4': '€5.76/month',
                'Contabo Cloud VPS 6': '€7.06/month',
                'Contabo Cloud VPS 8': '€12.70/month',
                'Contabo Cloud VPS 12': '€21.60/month',
                'Contabo Cloud VPS 16': '€32.00/month',
                'Contabo Cloud VPS 18': '€39.00/month',
            },
            {name: deal['price'] for name, deal in by_name.items()},
        )
        previous_prices = {'€6.40', '€8.30', '€15.50', '€27.00', '€40.00', '€52.00'}
        for deal in deals:
            self.assertIn('/month', deal['price'])
            self.assertNotIn(deal['price'].replace('/month', ''), previous_prices)
            self.assertNotIn('Including VAT', deal.get('note', ''))
            self.assertNotIn('Excluding VAT', deal.get('note', ''))
            self.assertNotIn('Including VAT', deal['extracted_text'])
            self.assertNotIn('Excluding VAT', deal['extracted_text'])
            self.assertNotIn('Including VAT', deal['extraction_method'])
            self.assertNotIn('Excluding VAT', deal['extraction_method'])
            self.assertNotIn('€5.50', deal['price'])
            self.assertNotIn('€49.00', deal['price'])

    def test_extracts_current_price_when_previous_price_is_missing(self):
        html = FIXTURE.read_text(encoding='utf-8')
        without_previous = html.replace('class="previous-price">€6.40<', 'class="previous-price"><', 1)
        deals = scraper.extract_contabo_offers_from_html(without_previous, CONTABO_URL)
        prices = {deal['name']: deal['price'] for deal in deals}
        self.assertEqual('€5.76/month', prices['Contabo Cloud VPS 4'])

    def test_omits_card_when_current_price_cannot_be_bound(self):
        html = FIXTURE.read_text(encoding='utf-8')
        broken = html.replace('<div class="pre-decimal-col">5</div>', '<div class="pre-decimal-col"></div>', 1)
        deals = scraper.extract_contabo_offers_from_html(broken, CONTABO_URL)
        names = {deal['name'] for deal in deals}
        self.assertNotIn('Contabo Cloud VPS 4', names)
        self.assertIn('Contabo Cloud VPS 6', names)

    def test_omits_card_when_monthly_period_is_missing(self):
        html = FIXTURE.read_text(encoding='utf-8')
        broken = html.replace('/ month', '/ year')
        deals = scraper.extract_contabo_offers_from_html(broken, CONTABO_URL)
        self.assertEqual([], deals)

    def test_does_not_require_old_hardcoded_prices(self):
        html = FIXTURE.read_text(encoding='utf-8')
        html = html.replace('<div class="pre-decimal-col">5</div>', '<div class="pre-decimal-col">9</div>', 1)
        html = html.replace('<span class="decimal">76</span>', '<span class="decimal">99</span>', 1)
        deals = scraper.extract_contabo_offers_from_html(html, CONTABO_URL)
        prices = {deal['name']: deal['price'] for deal in deals}
        self.assertEqual('€9.99/month', prices['Contabo Cloud VPS 4'])
        self.assertNotEqual('€6.40/month', prices['Contabo Cloud VPS 4'])

    def test_labels_vat_only_when_one_card_marker_is_visible(self):
        html = FIXTURE.read_text(encoding='utf-8')
        visible_incl = html.replace(
            'class="incl-vat-text hidden"',
            'class="incl-vat-text"',
            1,
        )
        deals = scraper.extract_contabo_offers_from_html(visible_incl, CONTABO_URL)
        vps4 = next(deal for deal in deals if deal['name'] == 'Contabo Cloud VPS 4')
        self.assertIn('Including VAT', vps4['note'])
        self.assertIn('Including VAT', vps4['extracted_text'])
        self.assertIn('Including VAT', vps4['extraction_method'])
        vps6 = next(deal for deal in deals if deal['name'] == 'Contabo Cloud VPS 6')
        self.assertNotIn('Including VAT', vps6.get('note', ''))


class FetchRetryTests(unittest.TestCase):
    def test_records_http_status_and_retries_once(self):
        error = urllib.error.HTTPError(
            CONTABO_URL, 403, 'Forbidden', hdrs=None, fp=io.BytesIO()
        )
        with patch('urllib.request.urlopen', side_effect=error) as mocked, \
                patch('time.sleep') as slept:
            html, fetch_error = scraper.fetch_url(CONTABO_URL)

        self.assertIsNone(html)
        self.assertIn('HTTP 403', fetch_error)
        self.assertEqual(2, mocked.call_count)
        slept.assert_called_once()

    def test_returns_html_when_retry_succeeds(self):
        error = urllib.error.HTTPError(
            CONTABO_URL, 403, 'Forbidden', hdrs=None, fp=io.BytesIO()
        )

        class FakeResponse:
            def read(self):
                return b'<html>ok</html>'

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        with patch('urllib.request.urlopen', side_effect=[error, FakeResponse()]), \
                patch('time.sleep'):
            html, fetch_error = scraper.fetch_url(CONTABO_URL)

        self.assertEqual('<html>ok</html>', html)
        self.assertIsNone(fetch_error)


class MissingProviderTests(unittest.TestCase):
    def test_expected_providers_without_offers_are_reported(self):
        offers = [
            {'provider': 'Hetzner'},
            {'provider': 'DigitalOcean'},
            {'provider': 'OVHcloud'},
        ]
        skip_log = {
            'Vultr': 'HTTP 403 Forbidden for https://www.vultr.com/pricing/',
            'Linode': 'HTTP 403 Forbidden for https://www.linode.com/pricing/',
            'Contabo': 'Could not bind Cloud VPS plan name, current price, and monthly period on the same card',
            'RackNerd': 'Cannot reliably bind plan names with prices and periods in same context',
        }
        missing = scraper.missing_expected_providers(offers, skip_log)
        self.assertEqual(
            ['Vultr', 'Linode', 'Contabo'],
            [provider for provider, _reason in missing],
        )


if __name__ == '__main__':
    unittest.main()
