"""Huellas DINOv2 de todo el catálogo con el MISMO modelo Core ML que usa la app.
Imágenes de TCGdex solo en memoria, 5 peticiones/s, reanudable. Uso: build_embeddings.py [--limit N]"""
import io, sqlite3, sys, time, datetime, concurrent.futures as cf, urllib.request
import numpy as np, coremltools as ct
from PIL import Image

REV = 100   # dinov2-small v1 (si cambia el modelo o el preproceso, subir y regenerar)
import os
CAT = os.environ.get('CATALOG', '../../build/catalog-intl.sqlite')
OUT = os.environ.get('EMBEDDINGS', '../../build/embeddings-intl.sqlite')
model = ct.models.MLModel(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'CardEmbedder.mlpackage'))

def embed(im):
    return model.predict({'image': im.convert('RGB').resize((224, 224), Image.BILINEAR)})['embedding'].reshape(-1).astype(np.float32)

def fetch(path):
    for a in range(3):
        try:
            with urllib.request.urlopen(f'https://assets.tcgdex.net/{path}/low.png', timeout=20) as r:
                return Image.open(io.BytesIO(r.read()))
        except Exception:
            time.sleep(1 + a)
    return None

if __name__ == '__main__':
    out = sqlite3.connect(OUT)
    out.executescript('create table if not exists fingerprints (card_id TEXT PRIMARY KEY, revision INT NOT NULL, dims INT NOT NULL, vec BLOB NOT NULL);'
                      'create table if not exists meta (key TEXT PRIMARY KEY, value TEXT);')
    done = {r[0] for r in out.execute('select card_id from fingerprints where revision=?', (REV,))}
    cards = [r for r in sqlite3.connect(CAT).execute('select id, image from cards where image is not null order by id') if r[0] not in done]
    if '--limit' in sys.argv: cards = cards[:int(sys.argv[sys.argv.index('--limit') + 1])]
    print('pendientes', len(cards), flush=True)
    fails = []
    with cf.ThreadPoolExecutor(5) as ex:
        for start in range(0, len(cards), 5):
            t0 = time.time()
            batch = cards[start:start + 5]
            for (cid, _), im in zip(batch, ex.map(lambda c: fetch(c[1]), batch)):
                if im is None: fails.append(cid); continue
                v = embed(im)
                out.execute('insert or replace into fingerprints values (?,?,?,?)', (cid, REV, len(v), v.astype(np.float16).tobytes()))
            out.commit()
            if start % 500 == 0: print(f'[{start}/{len(cards)}] fallas {len(fails)}', flush=True)
            time.sleep(max(0, 1 - (time.time() - t0)))
    n = out.execute('select count(*) from fingerprints').fetchone()[0]
    out.executemany('insert or replace into meta values (?,?)', [('revision', str(REV)), ('count', str(n)),
                    ('built_at', datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')), ('model', 'dinov2-small Apache-2.0')])
    out.commit()
    print('OK', n, 'fallas', len(fails), ','.join(fails))
