"""Pumpfoil Federation — Abgleich zwischen Instanzen.

Probelauf (10.11.2026): zwei Knoten node1/node2.pumpfoil.org, leere DBs, getrennt vom Live-System.
Konzept: docs/FEDERATION.md, Formate: docs/federation/FORMATE.md.

Aufbau:
  konfig.py      Instanz-Name, Basis-URL, Schluesselpaar (Ed25519), an/aus
  modelle.py     eigene Tabellen (fed_*); die vorhandenen Tabellen bleiben unberuehrt
  signatur.py    signierte Anfragen zwischen Instanzen
  ausgabe.py     was diese Instanz weitergibt (Stufe 1): Aenderungs-Log aus dem Vergleich mit dem letzten Stand
  abgleich.py    holt die Aenderungen der Partner und spielt sie ein
  anmeldung.py   Anmeldung ueber die Heimat (Gast-Konto auf dem Partner)
  api.py         Endpunkte /fed/v1/* (Instanz zu Instanz) und /api/fed/* (Nutzer, Admin)

Grundsatz: so wenig wie moeglich am oeffentlichen Code aendern (der wird taeglich hierher gemergt).
Abschalten: FED_INSTANZ leer lassen -> alle Endpunkte antworten 404.
"""
