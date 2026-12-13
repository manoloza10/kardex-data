-- Fuente única del esquema del catálogo (la usan build_catalog.py y las pruebas Swift).
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE sets(
  id TEXT PRIMARY KEY,
  family TEXT NOT NULL,
  tcgdex_id TEXT NOT NULL,
  names TEXT NOT NULL,          -- JSON lang→nombre
  official_count INT,
  total_count INT,
  release_date TEXT
);
CREATE TABLE cards(
  id TEXT PRIMARY KEY,          -- "{family}:{tcgdexId}"
  game TEXT NOT NULL DEFAULT 'pokemon',
  family TEXT NOT NULL,
  tcgdex_id TEXT NOT NULL,
  set_id TEXT NOT NULL REFERENCES sets(id),
  local_id TEXT NOT NULL,
  number_norm TEXT NOT NULL,
  names TEXT NOT NULL,          -- JSON lang→nombre
  rarity TEXT,
  illustrator TEXT,
  variants TEXT NOT NULL,   -- "normal,reverse,holo,firstEdition"
  image TEXT,               -- ruta relativa en assets.tcgdex.net (la imagen se carga en vivo)
  reprint_of TEXT           -- Classic Collection: id de la carta original (mismo dibujo, mismo número impreso)
);
CREATE INDEX cards_number ON cards(number_norm);
CREATE INDEX cards_set ON cards(set_id);
CREATE VIRTUAL TABLE cards_fts USING fts5(card_id UNINDEXED, text, tokenize='trigram remove_diacritics 1');
