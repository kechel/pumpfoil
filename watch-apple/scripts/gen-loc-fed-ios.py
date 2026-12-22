# Erzeugt die Federation-Texte der iOS-App aus dem Federation-Woerterbuch des Webs (07.12.2026):
#   web/src/federation/i18n/<sprache>.ts  ->  watch-apple/Sources-iOS/LocFed.swift
#   web/src/federation/stufen.svg         ->  watch-apple/Sources-iOS/FedSchaubild.swift (Schaubild im Reiter „Stufen")
#   transparenz.tsx BILD_STAND            ->  FedSchaubild.bildStand (Stand der Beispielbilder)
# Wortlaut nie in den erzeugten Dateien aendern — im Web aendern (de.ts ist die Quelle, en.ts vollstaendig) und neu
# erzeugen. Uebernommen werden nur die Schluessel der Fahrer-Seite (PRAEFIXE/EXTRA), kein Admin-Bereich.
# Aufruf: python3 watch-apple/scripts/gen-loc-fed-ios.py
import io, json, re, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
FED = ROOT / "web/src/federation"
IOS = ROOT / "watch-apple/Sources-iOS"
LANGS = ["de", "gsw", "de-AT", "en", "fr", "it", "es", "fi", "nl", "cs", "pl", "pt", "pt-PT", "ja", "zh", "ru", "id", "nb", "hr", "da", "sv", "hu"]
# Fahrer-Seite: Zustimmung (Login-Dialog, Performance-Tor, Einstellungen › Federation mit allen Reitern)
PRAEFIXE = ["ruht.", "consent.", "netzweit.", "netzweitBeenden.", "perfTor.", "einstellungen.", "meineDaten.", "mesh.status.",
            "mesh.satz.", "schaufenster.", "transparenz.", "stufen."]
# einzelne Schluessel ausserhalb der Praefixe (mesh.* sonst teils Admin: Durchsatz)
EXTRA = ["fed.gast", "settings.fedLink", "mesh.operatorUnderTheLawOf", "mesh.serverInEuEea", "mesh.serverInOutsideTheEu",
         "mesh.s5HotSwap", "mesh.thisInstance", "mesh.theseServersAreOutsideThe", "mesh.close", "mesh.federationMesh"]
# Kaesten „rest" und „wer" zeigt das Web nur im Admin-Bereich (FedSchaubilder.tsx), nicht in FedStufen
OHNE = ["stufen.k.rest.", "stufen.k.wer."]


def lies(code):
    s = io.open(FED / "i18n" / f"{code}.ts", encoding="utf-8").read()
    m = re.search(r"^const \w+[^=\n]*=\s*(\{.*\})\s*;\s*export default", s, re.S | re.M)
    if not m:
        sys.exit(f"{code}.ts: Objekt nicht gefunden")
    return json.loads(m.group(1))


T = {c: lies(c) for c in LANGS}
KEYS = sorted(k for k in T["de"] if (any(k.startswith(p) for p in PRAEFIXE) or k in EXTRA)
              and not any(k.startswith(p) for p in OHNE))
fehlt = [k for k in KEYS if k not in T["en"]]
if fehlt:
    sys.exit(f"FEHLT in en: {fehlt}")
fehlt_extra = [k for k in EXTRA if k not in T["de"]]
if fehlt_extra:
    sys.exit(f"EXTRA nicht in de: {fehlt_extra}")


def sw(v):
    j = json.dumps(v, ensure_ascii=False)
    return re.sub(r"\\u([0-9a-fA-F]{4})", r"\\u{\1}", j)


BLOCK = 45
out = ["import Foundation", "",
       "// Federation-Texte der Fahrer-Seite (07.12.2026). ERZEUGT von watch-apple/scripts/gen-loc-fed-ios.py aus",
       "// web/src/federation/i18n/<sprache>.ts — Wortlaut nie hier aendern, im Web aendern und neu erzeugen.",
       "// Rueckfall wie im Web (fedKette): de-AT/gsw -> de, alle anderen -> en. Zustimmungstexte gelten in der deutschen",
       "// Fassung; andere Sprachen sind Lesehilfen (consent.uebersetzungHinweis).",
       "//",
       f"// Je Sprache in Bloecke zu hoechstens {BLOCK} Eintraegen zerlegt (Swift-Type-Checker, wie LocTeams.swift).",
       "",
       "enum LocFed {",
       "    static func kette(_ lang: String) -> [String] {",
       "        if lang == \"de\" { return [\"de\"] }",
       "        if lang == \"en\" { return [\"en\"] }",
       "        if lang == \"de-AT\" || lang == \"gsw\" { return [lang, \"de\"] }",
       "        return [lang, \"en\"]",
       "    }",
       "",
       "    /// nil = Schluessel in der ganzen Kette unbekannt.",
       "    static func t(_ key: String, _ lang: String) -> String? {",
       "        for l in kette(lang) {",
       "            if let v = sprachen[l]?[key] { return v }",
       "        }",
       "        return nil",
       "    }",
       "",
       "    static let sprachen: [String: [String: String]] = {",
       "        var d: [String: [String: String]] = [:]"]
namen = {}
for c in LANGS:
    ident = "_" + c.replace("-", "_")
    keys = [k for k in KEYS if k in T[c]]
    bl = [keys[i:i + BLOCK] for i in range(0, len(keys), BLOCK)]
    namen[c] = [(f"{ident}{i}", b) for i, b in enumerate(bl)]
    if namen[c]:
        out.append(f"        d[\"{c}\"] = zusammen([{', '.join(n for n, _ in namen[c])}])")
out += ["        return d", "    }()", "",
        "    private static func zusammen(_ teile: [[String: String]]) -> [String: String] {",
        "        var d: [String: String] = [:]",
        "        for p in teile { d.merge(p) { a, _ in a } }",
        "        return d",
        "    }"]
for c in LANGS:
    for n, b in namen[c]:
        out.append("")
        out.append(f"    private static let {n}: [String: String] = [")
        for k in b:
            out.append(f"        {sw(k)}: {sw(T[c][k])},")
        out.append("    ]")
out.append("}")
io.open(IOS / "LocFed.swift", "w", encoding="utf-8").write("\n".join(out) + "\n")

# Schaubild: festes, eigenes SVG (kein Nutzerinhalt), als Raw-String
svg = io.open(FED / "stufen.svg", encoding="utf-8").read()
if '"""##' in svg or '\\##' in svg:
    sys.exit("stufen.svg enthaelt einen Raw-String-Begrenzer (\"\"\"## bzw. \\##) — Begrenzer anpassen")
# Stand der Beispielbilder (Cache-Brecher wie im Web, transparenz.tsx BILD_STAND)
bs = re.search(r'BILD_STAND\s*=\s*"([^"]+)"', io.open(FED / "transparenz.tsx", encoding="utf-8").read())
if not bs:
    sys.exit("BILD_STAND nicht in transparenz.tsx gefunden")
schaubild = ["import Foundation", "",
             "// Schaubild „Was wird je Stufe ausgetauscht?“ (Einstellungen › Federation › Stufen). ERZEUGT von",
             "// watch-apple/scripts/gen-loc-fed-ios.py aus web/src/federation/stufen.svg — nie hier aendern.",
             "",
             "enum FedSchaubild {",
             "    /// Stand der Beispielbilder /federation/*.webp (web transparenz.tsx BILD_STAND) — Cache-Brecher",
             f"    static let bildStand: String = {json.dumps(bs.group(1))}",
             "",
             "    static let svg: String = ##\"\"\"",
             svg.rstrip("\n"),
             "\"\"\"##",
             "}"]
io.open(IOS / "FedSchaubild.swift", "w", encoding="utf-8").write("\n".join(schaubild) + "\n")
print(len(KEYS), "Schluessel,", sum(len(v) for v in namen.values()), "Bloecke; Schaubild", len(svg), "Zeichen")
