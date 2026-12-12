# kardex-data

Datos públicos de **Valuo**. Un GitHub Action diario baja los precios de referencia de TCGdex (originados en TCGplayer en USD y Cardmarket en EUR) y el tipo de cambio del BCE (frankfurter.app), y los publica como release:

- `latest/manifest.json`: fecha y SHA-256 de cada archivo.
- `latest/latest.json.gz`: `cards[id][n|h|r|f] = [precio, "tp"|"cm"]` y `fx` (MXN por USD y EUR).

Sin secretos ni datos de usuarios. Los precios son de referencia: no es una oferta de compra. Datos de cartas: TCGdex (MIT).
