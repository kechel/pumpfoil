import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: két Garmin-licenc, mi kerül a hálózatba, és mi soha";
const t: N9 = {
  back: "← 8. rész: Bizalom központ nélkül",
  h1: "9. rész: Legal stuff",
  subtitle: "Két Garmin-licenc, két szabályrendszer — mi kerülhet a hálózatba, mi soha, és miért van egy átkapcsoló",
  intro:
    "A Garmin órák kétféleképpen jutnak el a pumpfoil.org-ra. A saját **Connect IQ alkalmazásunk** az órán rögzít, és a telefonon keresztül közvetlenül hozzánk tölt fel. Vagy egy versenyző összekapcsolja a **Garmin Connectet**, és a Garmin elküldi nekünk ugyanannak a menetnek a tevékenységfájlját. Technikailag ugyanaz a menet — jogilag két különböző út, mindkettő saját Garmin-licenc alatt. A 7. rész óta egy menet eredményei a hálózat más szervereire is eljuthatnak. Ez a rész elmagyarázza, mit jelent ez a Garmin-adatok számára.",
  wege: {
    h: "Két út, két licenc",
    p: "Mindkét licenc adatvédelmi tájékoztatót, hozzájárulást és kérésre törlést ír elő. A különbség abban van, mit mondanak az adatok továbbadásáról.",
    ciq: {
      titel: "A Connect IQ alkalmazásunkkal rögzítve", tag: "részt vesz", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Adatvédelmi tájékoztató, amely megnevezi, mit gyűjtünk, tárolunk és **adunk tovább** (I.a szakasz).",
        "Helyadat csak kifejezett bekapcsolás után (I.c); adatok csak a versenyző **kifejezett előzetes hozzájárulásával**, és csak erre a célra (I.d).",
        "Visszavonás vagy törlési kérés után semmit nem őrzünk meg (I.d ii).",
      ],
    },
    gc: {
      titel: "A Garmin Connect szállította", tag: "felfüggesztve", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Az API adatai csak formázásra, megjelenítésre és felhasználásra **a saját alkalmazásunkban** (4.1).",
        "Semmilyen felület, amely az adatokat a Garmin írásos jóváhagyása nélkül **harmadik fél platformjainak** adja át (5.2 o) — más üzemeltetők szerverei ilyen platformok.",
        "Ahol az adatok megjelennek vagy továbbadásra kerülnek, a forrás látható marad: **Garmin [készülékmodell]** (6.4).",
      ],
    },
    frage:
      "A Connect IQ licenc egyik mondata értelmezhető többféleképpen: tiltja a felhasználó tevékenységeiről szóló, a **Garmintól kapott** adatok eladását, bérbeadását vagy átadását (I.d iii). Mi ezt a Garmin által szállított adatokként értjük — nem pedig azt, amit a saját alkalmazásunk az órán rögzít, amit ugyanez a licenc nekünk és nem a Garminnak beküldött adatnak nevez. Ennek megerősítését kérjük a Garmintól.",
  },
  daten: {
    h: "Mi kerül a hálózatba — és mi soha",
    p: "Sessionönként, és csak a versenyző hozzájárulásával (7. rész). A gyorsulásmérő adatai és a nyers felvételek az 1. vagy 2. szinten soha nem hagyják el a saját szervert.",
    zeilen: [
      { stufe: "1. szint", wer: "minden partnerszerver", was: "Megjelenített név, ország, profilkép · kezdési idő (vagy csak az egész óra) · sportág, felszerelés, helynév, ha engedélyezett, eszköz · a saját kiértékelésünk számai: menetek, távolság és idő a foilon, végsebesség, legjobb menet, pumpálások, repülőrajtos sprintek · a menet formájának képe térkép, koordináták és időpontok nélkül" },
      { stufe: "2. szint", wer: "a versenyző által választott szerverek", was: "A menetek egyenként · legfeljebb 600 pontra ritkított útvonal (menetenként legfeljebb 400, sebességgel), messzire eltolva, ha a hely rejtett · pulzus pontonként csak külön engedéllyel" },
      { stufe: "Soha", wer: "", was: "Gyorsulásmérő és más nyers szenzoradatok · az eredeti FIT-fájl · a teljes felbontású GPS-felvétel · bármi reklámhoz, adateladáshoz vagy MI-tanításhoz" },
    ],
    p2: "A mezők pontos listája a betartatását végző kóddal együtt nyilvános: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Amíg a Garmin nem döntött",
    li: [
      "A **Garmin Connect** tevékenységei a pumpfoil.org-on maradnak (és a saját tartalék szerverünkön, ugyanaz az üzemeltető). Más üzemeltetők szervereire nem kerülnek.",
      "Ha ugyanazt a menetet **a saját alkalmazásunk** is rögzítette, a hálózat helyette annak a felvételnek az eredményeit kapja — a Garmin-változat mellett kiszámítva és naprakészen tartva.",
      "A pumpfoil.org **helyi ranglistái és rekordjai** a jobb felvételt használják, mint eddig.",
      "A **hálózatszintű Performance Board** és a **globális események** csak a megosztható változatot használják — így minden szerver ugyanazokat a számokat mutatja.",
      "**A saját magad által feltöltött FIT-fájlok** a te saját fájljaid: ugyanúgy részt vesznek, mint bármely más felvétel.",
    ],
  },
  umschalter: {
    h: "Az átkapcsoló a session részleteiben",
    p: "Ha egy menet mindkét változatban létezik, és ezek eltérnek, a session oldala ezt mutatja: **Adatforrás: Garmin Connect / Pumpfoil alkalmazás**. Itt a jobb felvétel számít; a hálózat az alkalmazás felvételét számolja. Az átkapcsoló mindkettőt megmutatja, így senki sem csodálkozik, miért kicsit mások a számok máshol.",
    beispiel: "Példa 2026 decemberéből: Garmin-fájl 14 menet, alkalmazásfelvétel 13 menet — ugyanaz a menet, ugyanaz a versenyző.",
  },
  garmin: {
    h: "Mit kérünk a Garmintól",
    p: "Írásban két dolgot kérünk a Garmintól: jóváhagyást, hogy a Garmin Connect tevékenységeit bevonhassuk a cserébe, a versenyző hozzájárulásával, a forrás feltüntetésével és az egész hálózatra kiterjedő törléssel — és megerősítést, hogy a saját alkalmazásunk felvételeit hozzájárulással megoszthatjuk. Amikor megjön a válasz, egyetlen kapcsoló a szerveren megváltoztatja a szabályokat; alkalmazásfrissítésre nincs szükség.",
  },
  hinweis: "Nem jogi tanácsadás — mi így olvassuk a szerződéseket. Minden kikötés a szakasz számával idézve szerepel itt: [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin óra", app: "Pumpfoil alkalmazás", appUnter: "Connect IQ · közvetlenül feltölt", gc: "Garmin Connect",
    gcUnter: "tevékenységfájl a Garmintól", server: "pumpfoil.org", netz: "Hálózat", teilt: "hozzájárulással megosztva",
    bleibt: "marad, amíg a Garmin nem dönt", eigene: "ha az alkalmazás is rögzítette: az a változat",
    cap: "Ugyanaz a menet kétféleképpen juthat el a pumpfoil.org-ra. A Connect IQ alkalmazásunk felvételei a versenyző hozzájárulásával részt vesznek a hálózatban. A Garmin Connect tevékenységei a pumpfoil.org-on maradnak, amíg a Garmin nem döntött — ha az alkalmazásunk is rögzítette ugyanazt a menetet, a hálózat helyette azt a változatot kapja.",
  },
};
export default t;
