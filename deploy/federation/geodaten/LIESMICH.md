# Geodaten für Knoten

Gleiche Dateien auf allen Knoten — die Küste fließt in die Sportart-Regel und damit in den Fingerabdruck der gemeinsamen
Auswertung ein (`app/federation/netzprofil.py`). `node-setup.sh` legt sie nach `server/data/geo/`.

| Datei | Inhalt | Quelle, Lizenz |
|---|---|---|
| `kueste_xyz.npy` | Küstenlinie als Punkte (Abstand ~1 km), aus `ne_10m_coastline.geojson` per `app/analysis/sportregel.kueste_bauen` | Natural Earth, gemeinfrei |
| `orte.npz` | Orte für Spot-Namen ohne Netz, aus `cities1000` per `scripts/orte-offline-bauen.py` | GeoNames (geonames.org), CC BY 4.0 — Namensnennung: „Ortsdaten © GeoNames" |
