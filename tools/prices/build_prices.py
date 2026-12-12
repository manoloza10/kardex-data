#!/usr/bin/env python3
"""Precios del día → prices/latest.json.gz + manifest.json (SHA-256). Fuente: campo `pricing` de TCGdex
(TCGplayer USD primero, Cardmarket EUR de respaldo). Tipo de cambio: ECB vía frankfurter.app.

Uso: build_prices.py [--catalog build/catalog-intl.sqlite] --out build/data [--offline] [--cache DIR]
  --offline usa la caché del catálogo (tools/catalog/cache); sin él baja cada carta (≈75 min a 5/s).
"""
import argparse, datetime, gzip, hashlib, json, os, sqlite3, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'catalog'))
from build_catalog import Fetcher  # noqa: E402

# Variante de Valuo → claves de TCGplayer en orden de preferencia.
TP_KEYS = {'n': ['normal', 'unlimited'], 'h': ['holofoil', 'unlimited-holofoil'],
           'r': ['reverse-holofoil'], 'f': ['1st-edition-holofoil', '1st-edition']}
# Cardmarket: el "-holo" es la versión reverse; la holo rara es el precio base.
CM_KEYS = {'n': 'trend', 'h': 'trend', 'r': 'trend-holo', 'f': None}


def card_prices(pricing):
    """{'n'|'h'|'r'|'f': [precio, 'tp'|'cm']}. Sin dato (o $0) no aparece: nunca se inventa."""
    out = {}
    tp = (pricing or {}).get('tcgplayer') or {}
    cm = (pricing or {}).get('cardmarket') or {}
    for v, keys in TP_KEYS.items():
        for k in keys:
            price = (tp.get(k) or {}).get('marketPrice')
            if price:
                out[v] = [round(price, 2), 'tp']
                break
        # El precio base de Cardmarket solo cubre normal/holo si TCGplayer no trae nada (si no, sería otra versión).
        base_ok = v == 'r' or not any(k not in ('unit', 'updated') for k in tp)
        if v not in out and base_ok and CM_KEYS[v] and cm.get(CM_KEYS[v]):
            out[v] = [round(cm[CM_KEYS[v]], 2), 'cm']
    return out


def fx_rates():
    with urllib.request.urlopen('https://api.frankfurter.app/latest?from=USD&to=MXN,EUR', timeout=30) as r:
        usd = json.load(r)
    mxn_per_usd = usd['rates']['MXN']
    mxn_per_eur = mxn_per_usd / usd['rates']['EUR']
    return {'USD': round(mxn_per_usd, 4), 'EUR': round(mxn_per_eur, 4), 'date': usd['date'], 'source': 'ECB'}


def write(cards, fx, out_dir, date):
    os.makedirs(os.path.join(out_dir, 'prices'), exist_ok=True)
    path = os.path.join(out_dir, 'prices', 'latest.json.gz')
    body = json.dumps({'v': 1, 'date': date, 'fx': fx, 'sources': {'tp': 'TCGplayer (USD)', 'cm': 'Cardmarket (EUR)'},
                       'cards': cards}, separators=(',', ':'), ensure_ascii=False).encode()
    with gzip.GzipFile(path, 'wb', mtime=0) as fh:
        fh.write(body)
    raw = open(path, 'rb').read()
    manifest = {'v': 1, 'date': date, 'prices': {'path': 'prices/latest.json.gz', 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}}
    json.dump(manifest, open(os.path.join(out_dir, 'manifest.json'), 'w'), indent=1)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--catalog', help='catalog-intl.sqlite; sin él, la lista de cartas sale de la API (en/cards)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--cache', default=os.path.join(HERE, '..', 'catalog', 'cache'))
    a = ap.parse_args()
    fetcher = Fetcher(a.cache if a.offline else os.path.join(a.out, '.fresh'), a.offline)
    if a.catalog:
        ids = [r[0] for r in sqlite3.connect(a.catalog).execute("select tcgdex_id from cards where family='intl'")]
    else:
        ids = [c['id'] for c in fetcher.get('en/cards') or []]
    cards = {}
    for i, tid in enumerate(ids, 1):
        p = card_prices((fetcher.get(f'en/cards/{tid}') or {}).get('pricing'))
        if p:
            cards[f'intl:{tid}'] = p
        if i % 2000 == 0:
            print(f'[{i}/{len(ids)}] con precio {len(cards)}', file=sys.stderr, flush=True)
    today = datetime.date.today().isoformat()
    path = write(cards, fx_rates(), a.out, today)
    print(f'OK {len(cards)} cartas con precio → {path} ({os.path.getsize(path) // 1024} KB)')


if __name__ == '__main__':
    main()
