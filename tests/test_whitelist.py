"""Offline and loopback tests for whitelist routing, relays and the catalog."""
import asyncio
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path

import servers
from engine import ProxyServer
from whitelist import (BLOCK, DIRECT, RELAY, HostRules, RuleError, Upstream,
                       WhitelistPolicy, parse_rules)


class RuleTests(unittest.TestCase):
    def test_exact_wildcard_and_network_rules(self):
        rules = HostRules(['example.ru', '*.gosuslugi.ru', '10.0.0.0/8', '192.168.1.5'])
        self.assertTrue(rules.match('EXAMPLE.RU.'))
        self.assertTrue(rules.match('lk.gosuslugi.ru'))
        self.assertTrue(rules.match('gosuslugi.ru'))
        self.assertFalse(rules.match('notgosuslugi.ru'))
        self.assertTrue(rules.match('10.1.2.3'))
        self.assertTrue(rules.match('192.168.1.5'))
        self.assertFalse(rules.match('11.1.2.3'))
        self.assertEqual(len(rules), 4)

    def test_idna_hosts_match(self):
        rules = HostRules(['пример.рф'])
        self.assertTrue(rules.match('ПРИМЕР.РФ'))
        self.assertEqual(HostRules(['пример.рф']).hosts, {'xn--e1afmkfd.xn--p1ai'})

    def test_bad_rules_raise(self):
        for rule in ('*', '*.*', '*.localhost', 'bad host', '10.0.0.0/99', 'exa_mple.ru'):
            with self.subTest(rule=rule), self.assertRaises(RuleError):
                HostRules([rule])

    def test_parse_rules(self):
        self.assertEqual(parse_rules('a.ru, *.b.ru; c.ru\nd.ru'), ['a.ru', '*.b.ru', 'c.ru', 'd.ru'])
        self.assertEqual(parse_rules(''), [])
        self.assertEqual(parse_rules(['x.ru', ' y.ru ']), ['x.ru', 'y.ru'])


class PolicyTests(unittest.TestCase):
    def test_whitelist_mode_keeps_list_direct_and_relays_the_rest(self):
        policy = WhitelistPolicy(['example.ru'], blocked=['ads.example'], default=RELAY)
        self.assertEqual(policy.route_for('example.ru'), DIRECT)
        self.assertEqual(policy.route_for('news.example.org'), RELAY)
        self.assertEqual(policy.route_for('ads.example'), BLOCK)
        self.assertEqual(policy.route_for('localhost'), DIRECT)
        self.assertEqual(policy.route_for('127.0.0.1'), DIRECT)

    def test_default_mode_is_direct(self):
        policy = WhitelistPolicy.from_settings({'whitelist_enabled': False, 'blocked_hosts': 'bad.ru'})
        self.assertEqual(policy.route_for('example.com'), DIRECT)
        self.assertEqual(policy.route_for('bad.ru'), BLOCK)
        self.assertFalse(WhitelistPolicy(default=DIRECT).active)

    def test_from_settings_skips_invalid_entries(self):
        policy = WhitelistPolicy.from_settings({'whitelist_enabled': True,
                                                'whitelist_hosts': 'good.ru, exa_mple.ru, *.ok.ru',
                                                'blocked_hosts': '*'})
        self.assertEqual(len(policy.whitelist), 2)
        self.assertEqual(len(policy.blocked), 0)
        self.assertEqual(policy.default, RELAY)


class CatalogTests(unittest.TestCase):
    def test_parse_catalog_filters_and_deduplicates(self):
        payload = [
            {'name': 'DE-1', 'country': 'DE', 'host': 'de1.example.net', 'port': 1080},
            {'name': 'DE-1 дубль', 'country': 'DE', 'host': 'de1.example.net', 'port': 1080},
            {'name': 'off', 'host': 'de2.example.net', 'enabled': False},
            {'name': 'нет адреса'},
            {'name': 'bad port', 'host': 'de3.example.net', 'port': 'not-a-port'},
        ]
        found = servers.parse_catalog(payload)
        self.assertEqual([server.key for server in found], ['de1.example.net:1080'])
        self.assertEqual(found[0].label(), 'DE-1 · DE')

    def test_local_round_trip_and_lookup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'servers.json'
            server = servers.Server({'name': 'NL-1', 'country': 'NL', 'host': 'nl.example.net', 'port': 1081})
            servers.save_local([server], path)
            loaded = servers.load_local(path)
            self.assertEqual(loaded[0].key, 'nl.example.net:1081')
            self.assertEqual(servers.find(loaded, 'nl.example.net:1081').name, 'NL-1')
            self.assertEqual(servers.find(loaded, 'NL-1').name, 'NL-1')
            self.assertIsNone(servers.find(loaded, 'missing'))
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))[0]['host'], 'nl.example.net')

    def test_supabase_key_moves_from_url_to_header(self):
        url, key = servers.split_key('https://ref.supabase.co/rest/v1/tw1gss_servers'
                                     '?select=*&enabled=eq.true&apikey=sb_publishable_x')
        self.assertEqual(key, 'sb_publishable_x')
        self.assertNotIn('apikey', url)
        self.assertIn('enabled=eq.true', url)
        self.assertEqual(servers.split_key('https://a/b'), ('https://a/b', None))

    def test_plain_http_catalog_is_rejected(self):
        with self.assertRaises(ValueError):
            servers.fetch('http://example.com/servers.json')

    def test_unsupported_protocol_is_rejected(self):
        server = servers.Server({'host': 'de.example.net', 'protocol': 'wireguard'})
        with self.assertRaises(ValueError):
            server.to_upstream()


class UpstreamTests(unittest.TestCase):
    def test_upstream_validation(self):
        with self.assertRaises(ValueError):
            Upstream('', 1080)
        with self.assertRaises(ValueError):
            Upstream('de.example.net', 70000)
        upstream = Upstream('de.example.net', 1080, 'user', 'secret', label='DE')
        self.assertEqual(upstream.describe(), 'user@de.example.net:1080')
        ipv4 = upstream._request('93.184.216.34', 443)
        self.assertEqual(ipv4, b'\x05\x01\x00\x01\x5d\xb8\xd8\x22\x01\xbb')
        name = upstream._request('пример.рф', 80)
        self.assertEqual(name[3], 3)
        host = name[5:5 + name[4]].decode('ascii')
        self.assertEqual(host, 'xn--e1afmkfd.xn--p1ai')
        self.assertEqual(name[-2:], b'\x00\x50')


def start_echo():
    """A loopback TCP server that upper-cases five bytes and closes."""
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen(4)
    listener.settimeout(5)
    port = listener.getsockname()[1]

    def serve():
        try:
            while True:
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(5)
                    data = b''
                    while len(data) < 5:
                        chunk = conn.recv(5 - len(data))
                        if not chunk:
                            break
                        data += chunk
                    conn.sendall(data.upper())
        except OSError:
            pass

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return listener, thread, port


def socks_request(host, port):
    name = host.encode('idna')
    return b'\x05\x01\x00\x03' + bytes([len(name)]) + name + port.to_bytes(2, 'big')


class RelayChainTests(unittest.TestCase):
    """Two real loopback SOCKS5 relays are chained to reach an echo server."""

    @classmethod
    def setUpClass(cls):
        cls.listener, cls.thread, cls.echo_port = start_echo()
        cls.relay_a = ProxyServer(0, 'Без обхода')
        cls.relay_b = ProxyServer(0, 'Без обхода')
        cls.relay_a.start()
        cls.relay_b.start()
        cls.client = ProxyServer(0, 'Без обхода',
                                 policy=WhitelistPolicy(default=RELAY, loopback_direct=False),
                                 chain=[Upstream('127.0.0.1', cls.relay_a.port),
                                        Upstream('127.0.0.1', cls.relay_b.port)])
        cls.client.start()

    @classmethod
    def tearDownClass(cls):
        for proxy in (cls.client, cls.relay_a, cls.relay_b):
            proxy.stop()
        cls.listener.close()
        cls.thread.join(timeout=2)

    def test_relayed_destination_answers_through_two_hops(self):
        with socket.create_connection(('127.0.0.1', self.client.port), timeout=5) as conn:
            conn.settimeout(5)
            conn.sendall(b'\x05\x01\x00')
            self.assertEqual(conn.recv(2), b'\x05\x00')
            conn.sendall(socks_request('localhost', self.echo_port))
            header = b''
            while len(header) < 10:
                header += conn.recv(10 - len(header))
            self.assertEqual(header[1], 0)
            conn.sendall(b'hello')
            self.assertEqual(conn.recv(5), b'HELLO')
        self.assertGreaterEqual(self.client.relay_successes, 1)

    def test_whitelisted_destination_bypasses_the_relay(self):
        policy = WhitelistPolicy(['localhost'], default=RELAY)
        self.assertEqual(policy.route_for('localhost'), DIRECT)
        self.assertEqual(policy.route_for('example.com'), RELAY)

    def test_relay_mode_without_server_fails_locally(self):
        policy = WhitelistPolicy(default=RELAY)
        router = ProxyServer(0, 'Без обхода', policy=policy)
        with self.assertRaises(OSError):
            asyncio.run(router._connect('example.com', 80))

    def test_block_rule_refuses_before_any_connection(self):
        router = ProxyServer(0, 'Без обхода', policy=WhitelistPolicy(blocked=['bad.ru']))
        with self.assertRaises(PermissionError):
            asyncio.run(router._connect('bad.ru', 80))

    def test_relay_failure_is_counted(self):
        dead = socket.socket()
        dead.bind(('127.0.0.1', 0))
        dead_port = dead.getsockname()[1]
        dead.close()
        router = ProxyServer(0, 'Без обхода', policy=WhitelistPolicy(default=RELAY),
                             chain=[Upstream('127.0.0.1', dead_port)])
        with self.assertRaises(OSError):
            asyncio.run(router._connect('example.com', 80))
        self.assertEqual(router.relay_failures, 1)


if __name__ == '__main__':
    unittest.main()
