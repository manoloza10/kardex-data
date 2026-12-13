#!/usr/bin/env python3
"""Firma del contenido del catálogo y manifest del release catalog-latest.
  publish.py signature CAT            → imprime la firma (cambia solo si cambian cartas, nombres, fotos o reediciones)
  publish.py manifest CAT EMB_GZ CAT_GZ OUT_JSON"""
import hashlib, json, os, sqlite3, sys

def signature(cat):
    h = hashlib.sha256()
    for row in sqlite3.connect(cat).execute('select id, names, image, reprint_of, variants from cards order by id'):
        h.update(json.dumps(row, ensure_ascii=False).encode()); h.update(b'\n')
    return h.hexdigest()

def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''): h.update(chunk)
    return h.hexdigest()

if __name__ == '__main__':
    if sys.argv[1] == 'signature':
        print(signature(sys.argv[2]))
    else:
        cat, emb_gz, cat_gz, out = sys.argv[2:6]
        version = sqlite3.connect(cat).execute("select value from meta where key='catalog_version'").fetchone()[0]
        m = {'version': version, 'signature': signature(cat),
             'catalog': {'name': os.path.basename(cat_gz), 'sha256': sha(cat_gz)},
             'embeddings': {'name': os.path.basename(emb_gz), 'sha256': sha(emb_gz)}}
        json.dump(m, open(out, 'w'), indent=1)
        print(json.dumps(m))
