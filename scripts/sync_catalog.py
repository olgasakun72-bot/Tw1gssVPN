"""Refresh ``public.tw1gss_servers`` from a public SOCKS5 proxy list.

The Tw1gss catalogue is a Supabase table that clients read anonymously over
PostgREST. Free relays die constantly, so this script pulls a maintained public
list, keeps the best candidate per country and rewrites the table through the
service-role key:

    SUPABASE_URL=https://<ref>.supabase.co SUPABASE_SERVICE_KEY=... \
        python3 scripts/sync_catalog.py --dry-run

Nothing secret is stored in the repository: the key is read from the environment
and never written to the catalogue (the app only trusts ``host``/``port``).
"""
import argparse
import collections
import json
import os
import socket
import ssl
import sys
import urllib.error
import urllib.request

SOURCE = ('https://api.github.com/repos/proxifly/free-proxy-list/contents/'
          'proxies/all/data.json')
TABLE = 'tw1gss_servers'
PREFERRED_PORTS = {1080: 0, 1081: 1, 10808: 1, 9050: 2, 4145: 2, 8888: 3}


def fetch_source(timeout=45):
    request = urllib.request.Request(SOURCE, headers={'Accept': 'application/vnd.github.raw',
                                                      'User-Agent': 'Tw1gss catalog sync'})
    context = ssl.create_default_context()
    with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
        return json.loads(response.read().decode('utf-8'))


def candidates(rows):
    """Best SOCKS5 row per country: known ports first, then a real city name."""
    best = {}
    for row in rows:
        if row.get('protocol') != 'socks5':
            continue
        geo = row.get('geolocation') or {}
        country = str(geo.get('country') or '').upper()
        city = ' '.join(str(geo.get('city') or '').split())
        if len(country) != 2 or not city or city.lower() == 'unknown':
            continue
        try:
            port = int(row['port'])
        except (KeyError, TypeError, ValueError):
            continue
        weight = (PREFERRED_PORTS.get(port, 5), len(city))
        if country not in best or weight < best[country][0]:
            best[country] = (weight, row, city, port)
    return best


def reachable(host, port, timeout=3.0):
    """A cheap TCP probe: it only drops relays that no longer listen."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def build_rows(data, probe=True):
    best = candidates(data)
    rows = []
    for country, (_weight, row, city, port) in sorted(best.items()):
        host = row['ip']
        if probe and not reachable(host, port):
            continue
        rows.append({'name': f'{city} · {country}', 'country': country, 'city': city,
                     'host': host, 'port': port, 'protocol': 'socks5',
                     'kind': 'test', 'enabled': True})
    return rows


def replace_table(rows, url, key):
    endpoint = f'{url.rstrip("/")}/rest/v1/{TABLE}'
    headers = {'apikey': key, 'Authorization': f'Bearer {key}',
               'Content-Type': 'application/json', 'Prefer': 'return=minimal'}
    delete = urllib.request.Request(f'{endpoint}?id=gte.0', method='DELETE', headers=headers)
    urllib.request.urlopen(delete, timeout=30).read()
    insert = urllib.request.Request(endpoint, method='POST', headers=headers,
                                    data=json.dumps(rows).encode('utf-8'))
    urllib.request.urlopen(insert, timeout=30).read()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true', help='print rows, do not upload')
    parser.add_argument('--no-probe', action='store_true', help='skip the TCP reachability probe')
    parser.add_argument('--out', help='write the rows to this JSON file')
    args = parser.parse_args(argv)
    rows = build_rows(fetch_source(), probe=not args.no_probe)
    if not rows:
        print('No relays survived the probe; keeping the current catalogue.', file=sys.stderr)
        return 1
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2)
    counts = collections.Counter(row['protocol'] for row in rows)
    print(f'{len(rows)} relays, {len({r["country"] for r in rows})} countries, {dict(counts)}')
    if args.dry_run:
        for row in rows[:10]:
            print(row)
        return 0
    url, key = os.environ.get('SUPABASE_URL'), os.environ.get('SUPABASE_SERVICE_KEY')
    if not url or not key:
        print('Set SUPABASE_URL and SUPABASE_SERVICE_KEY to upload.', file=sys.stderr)
        return 2
    replace_table(rows, url, key)
    print('Catalogue replaced.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
