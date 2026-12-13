#!/usr/bin/env python3
"""Arma catalog-<family>.sqlite desde TCGdex. Sin imágenes: nunca lee image/logo/symbol.

Uso: build_catalog.py --family intl --langs en,es,pt,fr,de,it --out build/catalog-intl.sqlite
     [--sets swsh3,sv1] [--offline] [--cache DIR]
"""
import argparse, datetime, json, os, sqlite3, sys, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from number_norm import normalize  # noqa: E402

API = 'https://api.tcgdex.net/v2/'
PRIMARY = {'intl': 'en', 'ja': 'ja', 'zht': 'zh-tw'}
VARIANT_ORDER = ['normal', 'reverse', 'holo', 'firstEdition']
MIN_INTERVAL = 0.2  # 5 req/s
HERE = os.path.dirname(os.path.abspath(__file__))


class Fetcher:
    def __init__(self, cache, offline):
        self.cache, self.offline, self.last = cache, offline, 0.0

    def get(self, path):
        """path tipo 'en/sets/swsh3'. 404 → None (también se guarda en caché)."""
        f = os.path.join(self.cache, path + '.json')
        if os.path.exists(f):
            with open(f, encoding='utf-8') as fh:
                return json.load(fh)
        if self.offline:
            return None
        data = self._fetch(path)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, ensure_ascii=False)
        return data

    def _fetch(self, path):
        for attempt in range(4):
            wait = self.last + MIN_INTERVAL - time.time()
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            req = urllib.request.Request(API + path, headers={'User-Agent': 'valuo-catalog-builder'})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code != 429 and e.code < 500 or attempt == 3:
                    raise
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                # Red inestable / lectura que expira: reintentar con espera creciente.
                if attempt == 3:
                    raise
            time.sleep(2 ** attempt)


def variants_of(card):
    v = card.get('variants') or {}
    out = [k for k in VARIANT_ORDER if v.get(k)]
    return ','.join(out or ['normal'])


def reprint_key(name):
    """'Metagross δ' = 'Metagross', 'Rayquaza-EX' = 'Rayquaza EX': la reedición a veces se escribe distinto."""
    for ch in 'δ☆★-':
        name = name.replace(ch, ' ')
    return ' '.join(name.lower().split())


def link_reprints(db):
    """Classic Collection (sets *-c y cel25c*): reedición con el dibujo y el número de una carta vieja.
    Se enlaza con la original de mismo nombre e ilustrador (la más antigua) y, si TCGdex no tiene foto, usa la de la original."""
    is_classic = lambda set_id: set_id.endswith('-c') or 'cel25c' in set_id
    rows = db.execute("""select c.id, c.set_id, json_extract(c.names,'$.en'), c.illustrator, c.image
        from cards c join sets s on s.id = c.set_id where c.illustrator is not null order by s.release_date""").fetchall()
    is_promo = lambda set_id: set_id.split(':', 1)[-1].endswith('p')   # bwp, smp, swshp…: el mismo dibujo sale también en un set normal
    originals = {}
    for cid, set_id, name, ill, img in sorted(rows, key=lambda r: is_promo(r[1])):   # estable: set normal y luego la más antigua
        if name and img and not is_classic(set_id):
            originals.setdefault((reprint_key(name), ill), (cid, img))
    links = []
    for cid, set_id, name, ill, img in rows:
        if name and is_classic(set_id) and (orig := originals.get((reprint_key(name), ill))):
            links.append((orig[0], orig[1], cid))
    db.executemany("update cards set reprint_of = ?, image = coalesce(image, ?) where id = ?", links)
    db.commit()
    return len(links)


def build(family, langs, out, only_sets, fetcher):
    primary = PRIMARY[family]
    if primary not in langs:
        langs = [primary] + langs
    sets = fetcher.get(f'{primary}/sets') or []
    if only_sets:
        sets = [s for s in sets if s['id'] in only_sets]

    if os.path.exists(out):
        os.remove(out)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    db = sqlite3.connect(out)
    with open(os.path.join(HERE, 'schema.sql'), encoding='utf-8') as fh:
        db.executescript(fh.read())

    n_cards = 0
    for i, s in enumerate(sets, 1):
        detail = {lang: fetcher.get(f'{lang}/sets/{s["id"]}') for lang in langs}
        base = detail[primary]
        if not base:
            continue
        set_id = f'{family}:{s["id"]}'
        set_names = {lang: d['name'] for lang, d in detail.items() if d and d.get('name')}
        count = base.get('cardCount') or {}
        db.execute('insert into sets values (?,?,?,?,?,?,?)',
                   (set_id, family, s['id'], json.dumps(set_names, ensure_ascii=False),
                    count.get('official'), count.get('total'), base.get('releaseDate')))
        names_by_card = {}
        for lang, d in detail.items():
            for c in (d or {}).get('cards', []):
                if c.get('name'):
                    names_by_card.setdefault(c['id'], {})[lang] = c['name']
        for brief in base.get('cards', []):
            card = fetcher.get(f'{primary}/cards/{brief["id"]}') or brief
            names = names_by_card.get(brief['id'], {primary: brief.get('name', '')})
            cid = f'{family}:{brief["id"]}'
            local = card.get('localId', brief.get('localId', ''))
            img = card.get('image') or ''
            img = img.split('assets.tcgdex.net/', 1)[1] if 'assets.tcgdex.net/' in img else None
            db.execute('insert into cards (id,family,tcgdex_id,set_id,local_id,number_norm,names,rarity,illustrator,variants,image) '
                       'values (?,?,?,?,?,?,?,?,?,?,?)',
                       (cid, family, brief['id'], set_id, local, normalize(local),
                        json.dumps(names, ensure_ascii=False), card.get('rarity'),
                        card.get('illustrator'), variants_of(card), img))
            text = ' '.join(sorted(set(names.values())) + [local] + sorted(set(set_names.values())))
            db.execute('insert into cards_fts(card_id, text) values (?,?)', (cid, text))
            n_cards += 1
        db.commit()
        print(f'[{i}/{len(sets)}] {s["id"]}: total {n_cards}', file=sys.stderr, flush=True)

    print(f'reediciones enlazadas: {link_reprints(db)}', file=sys.stderr)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    db.executemany('insert into meta values (?,?)', [
        ('schema_version', '1'), ('catalog_version', now[:10].replace('-', '')), ('built_at', now),
        ('family', family)])
    db.commit()
    db.execute('vacuum')
    db.close()
    return n_cards


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--family', required=True, choices=PRIMARY.keys())
    ap.add_argument('--langs', default='en')
    ap.add_argument('--out', required=True)
    ap.add_argument('--sets', default='')
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--cache', default=os.path.join(HERE, 'cache'))
    a = ap.parse_args()
    n = build(a.family, [l for l in a.langs.split(',') if l], a.out,
              {x for x in a.sets.split(',') if x}, Fetcher(a.cache, a.offline))
    print(f'OK {n} cartas → {a.out}', file=sys.stderr)


if __name__ == '__main__':
    main()
