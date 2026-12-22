#!/usr/bin/env python3
# Erzeugt android/app/src/main/java/org/pumpfoil/app/I18nFed.kt aus dem Federation-Woerterbuch des Webs
# (web/src/federation/i18n/<sprache>.ts, de = Quelle, en vollstaendig, Rest Partial). Nur die Fahrer-Seite
# (Einwilligung, Performance-Tor, Einstellungen › Federation) — Admin-Schluessel bleiben draussen.
# Wortlaut nie in der erzeugten Datei aendern: im Web aendern und neu erzeugen.
# Aufruf: python3 android/scripts/gen-i18n-fed.py
import json, pathlib, re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
WEB = ROOT / "web/src/federation/i18n"
ZIEL = ROOT / "android/app/src/main/java/org/pumpfoil/app/I18nFed.kt"
LANGS = ["de", "gsw", "de-AT", "en", "fr", "it", "es", "fi", "nl", "cs", "pl", "pt", "pt-PT", "ja", "zh", "ru", "id", "nb",
         "hr", "da", "sv", "hu"]
# Namensraeume der Fahrer-Seite (web: NetzweitWahl, FedGlobalAbfrage, FedPerformanceTor, FedEinstellungen und Eingebundenes)
PRAEFIXE = ("ruht.", "consent.", "netzweit.", "netzweitBeenden.", "perfTor.", "einstellungen.", "meineDaten.", "mesh.",
            "schaufenster.", "stufen.", "transparenz.")
EINZELN = {"fed.gast", "settings.fedLink"}


def lesen(lang: str) -> dict:
    p = WEB / f"{lang}.ts"
    if not p.exists():
        return {}
    s = p.read_text(encoding="utf-8")
    m = re.search(r"^const [\w$]+[^=\n]*=\s*(\{.*?\n\});", s, re.S | re.M)
    if not m:
        raise SystemExit(f"{p}: Woerterbuch nicht gefunden")
    return json.loads(m.group(1))


def kt(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("\n", "\\n") + '"'


def fname(lang: str) -> str:
    return "fed" + lang.replace("-", "").upper()


quelle = lesen("de")
schluessel = [k for k in quelle if k.startswith(PRAEFIXE) or k in EINZELN]
o = ["package org.pumpfoil.app", "",
     "// Federation-Texte der Fahrer-Seite. ERZEUGT von android/scripts/gen-i18n-fed.py aus",
     "// web/src/federation/i18n/<sprache>.ts — Wortlaut im Web aendern und neu erzeugen, nie hier.",
     "// Rueckfall wie im Web (fedKette): de-AT/gsw -> de, alle anderen -> en.",
     "// Zustimmungstexte (consent.*) gelten in der deutschen Fassung; andere Sprachen sind Lesehilfen.", "",
     "private val FED_TEXTE: Map<String, Map<String, String>> by lazy {", "    mapOf("]
for l in LANGS:
    o.append(f'        "{l}" to {fname(l)}(),')
o += ["    )", "}", "",
      "internal fun fedKette(lang: String): List<String> = when (lang) {",
      '    "de" -> listOf("de")', '    "en" -> listOf("en")', '    "de-AT", "gsw" -> listOf(lang, "de")',
      '    else -> listOf(lang, "en")', "}", "",
      "/** Text in der Kette der Sprache; null, wenn der Schluessel nirgends steht. */",
      "internal fun fedText(key: String, lang: String): String? {",
      "    for (l in fedKette(lang)) FED_TEXTE[l]?.get(key)?.let { return it }",
      "    return null", "}", ""]
n = {}
for l in LANGS:
    d = lesen(l)
    eintraege = [(k, d[k]) for k in schluessel if k in d]
    n[l] = len(eintraege)
    # in Haelften je Sprache, damit keine Methode an die 64-KB-Grenze kommt
    o.append(f"private fun {fname(l)}(): Map<String, String> = {fname(l)}A() + {fname(l)}B()")
    mitte = len(eintraege) // 2
    for teil, liste in (("A", eintraege[:mitte]), ("B", eintraege[mitte:])):
        o.append(f"private fun {fname(l)}{teil}(): Map<String, String> = mapOf(")
        o += [f"    {kt(k)} to {kt(v)}," for k, v in liste]
        o.append(")")
    o.append("")
ZIEL.write_text("\n".join(o), encoding="utf-8")
print(f"{ZIEL.relative_to(ROOT)}: {len(schluessel)} Schluessel; je Sprache: " + ", ".join(f"{l} {c}" for l, c in n.items()))
