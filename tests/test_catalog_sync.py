"""The catalogue refresher is offline-tested: no network, no Supabase account."""
import unittest
from unittest.mock import patch

import scripts.sync_catalog as sync


def row(ip, port, country, city, protocol='socks5'):
    return {'ip': ip, 'port': port, 'protocol': protocol,
            'geolocation': {'country': country, 'city': city}}


class SyncTests(unittest.TestCase):
    def test_best_candidate_per_country_prefers_standard_port(self):
        data = [row('1.1.1.1', 4145, 'DE', 'Berlin'), row('2.2.2.2', 1080, 'DE', 'Berlin'),
                row('3.3.3.3', 1080, 'NL', 'Meppel'), row('4.4.4.4', 1080, 'NL', ''),
                row('5.5.5.5', 1080, 'PL', 'Osiek', protocol='http')]
        best = sync.candidates(data)
        self.assertEqual(sorted(best), ['DE', 'NL'])
        self.assertEqual(best['DE'][1]['ip'], '2.2.2.2')      # 1080 beats 4145
        self.assertEqual(best['NL'][1]['ip'], '3.3.3.3')      # unknown city is skipped

    def test_rows_carry_country_city_and_relay_address(self):
        rows = sync.build_rows([row('2.2.2.2', 1080, 'de', 'Berlin')], probe=False)
        self.assertEqual(rows, [{'name': 'Berlin · DE', 'country': 'DE', 'city': 'Berlin',
                                 'host': '2.2.2.2', 'port': 1080, 'protocol': 'socks5',
                                 'kind': 'test', 'enabled': True}])

    def test_unreachable_relays_are_dropped(self):
        with patch.object(sync, 'reachable', return_value=False) as probe:
            rows = sync.build_rows([row('192.0.2.1', 1080, 'DE', 'Berlin')], probe=True)
        self.assertEqual(rows, [])
        probe.assert_called_once_with('192.0.2.1', 1080)

    def test_probe_runs_for_each_country_once(self):
        data = [row('1.1.1.1', 1080, 'DE', 'Berlin'), row('2.2.2.2', 1080, 'NL', 'Meppel')]
        with patch.object(sync, 'reachable', return_value=True) as probe:
            rows = sync.build_rows(data, probe=True)
        self.assertEqual([r['country'] for r in rows], ['DE', 'NL'])
        self.assertEqual(probe.call_count, 2)

    def test_empty_source_yields_no_rows(self):
        self.assertEqual(sync.build_rows([], probe=False), [])


if __name__ == '__main__':
    unittest.main()
