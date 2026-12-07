import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "A Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "A Federation: sok szerver, egy kiértékelés — hogyan lesz egy platformból hálózat";
const t: N7 = {
  back: "← 6. rész: Pumpák és siklás",
  h1: "7. rész: A Federation",
  subtitle: "Sok szerver, egy kiértékelés — hogyan lesz egy platformból hálózat",
  intro:
    "Eddig minden egyetlen szerveren futott: a pumpfoil.org-on. Ez kényelmes, de van egy bökkenője: a szerver, a kulcsok és az adatok mind egy helyen függnek. Ha az kiesik, minden leáll. Egy klubnak vagy egy másik alkalmazásnak pedig, amely csatlakozni szeretne, hozzánk kell küldenie a versenyzőit. A **Pumpfoil Federation** ezt megfordítja: a pumpfoil.org már nem *a* platform, hanem az **első csomópont** egy sok csomópontból álló hálózatban.",
  why: {
    h: "Miről van szó",
    p: "Egy cél mindennél előbbre való: **egy közös ranglista, amelynek számai valóban összevethetők** — mindegy, ki melyik szerveren, milyen órával és melyik alkalmazással rögzít. Ezen felül:",
    li: [
      "**Nincs egyetlen hibapont.** Ha egy szerver kiesik, a közösség egy csomópontot veszít, nem a hálózatot.",
      "**Adatszuverenitás.** Egy klub vagy szolgáltató adatai a saját szerverén vannak, nem nálunk.",
      "**Nyílt forráskód.** Minden a GitHubon van, AGPL licenc alatt. Minden csomópont pontosan ezzel a kóddal fut, a változtatásokat pedig közzé kell tenni — a kódbázis egy marad.",
    ],
  },
  algo: {
    h: "Ugyanaz a kiértékelés mindenkinek",
    p: "Egy rangsor csak akkor igazságos, ha minden menetet ugyanúgy ismerünk fel és mérünk. Ezért **minden csomópont pontosan ugyanazzal az algoritmussal számol** — menetfelismerés, pumpa- és siklásfelismerés, valamint a sprintek a 2–6. részből.",
    li: [
      "A kiértékelés forráskódjából, modelljeiből és táblázataiból **ujjlenyomat** készül. Minden csomópont jelenti a sajátját, és minden hálózati bejegyzés magával viszi.",
      "Hogy melyik változat érvényes, az egy **aláírt listában** áll. Az új változatot **7 nappal előre** bejelentik; ez idő alatt minden csomópont a háttérben előre számol, és ugyanazon a napon vált át. Futó esemény közben soha semmi nem változik.",
      "Az eltérő kiértékeléssel számolt bejegyzés az átmeneti időszak után már nem számít a közös rangsorokban.",
    ],
    p2: "Így senki sem érhet el rekordot *nagyvonalúbb* felismeréssel — még véletlenül sem.",
  },
  nodes: {
    h: "Csomópontok különböző üzemeltetőknél",
    p: "Egy **csomópont** teljes pumpfoil-szerver: adatbázis, kiértékelés, fiókok, ranglisták. Minden üzemeltető — egy szövetség, egy klub, egy alkalmazásszolgáltató — a sajátját működteti.",
    li: [
      "Minden versenyzőnek **pontosan egy otthoni csomópontja** van. Oda érkeznek a felvételei, ott értékelik ki őket, és ott maradnak a nyers adatok. **A nyers GPS-adatok és a gyorsulási értékek soha nem hagyják el az otthoni csomópontot.**",
      "Hogy mely szerverek tartoznak a hálózathoz, az egy **aláírt szerverlistában** áll. Csak a 3 gyökérkulcsból 2 aláírásával érvényes; a kulcsokat offline, egymástól független őrzők tartják. Az a szerver, amely értelmetlen adatot szolgáltat, a tiltólistán keresztül kikerül — egészében.",
      "Minden üzemeltető maga felel a versenyzőiért, a GDPR szerint is. Nincs központi adatbázis és nincs közös fiók-backend.",
    ],
  },
  rest: {
    h: "Csatlakozás REST-en: az alkalmazás marad, a csomópont számol",
    p: "Nem minden szolgáltató akar saját webes felületet. Egy edzésalkalmazásnak megvannak a saját versenyzői, a saját dizájnja, a saját óraintegrációja — és mégis részt kell tudnia venni. Erre szolgál a csomópont **REST interfésze**:",
    li: [
      "Az alkalmazás elküldi a felvételt (FIT, GPX vagy TCX) a **saját csomópontjának**.",
      "A csomópont **kiértékeli** — ugyanazzal a felismeréssel, mint bármely más csomópont —, és visszaadja a meneteket, távolságokat, pumpákat és sprinteket.",
      "Ha a versenyző hozzájárult, a csomópont **továbbítja** az eredményeket a hálózatba: aláírva, az adatvédelmi beállításai szerint, és törlési jelölésekkel, ha valamit töröl.",
    ],
    p2: "Az alkalmazásnak tehát sem a kiértékelést nem kell újraépítenie, sem a hálózati protokollt beszélnie. Az marad, ami; a kiértékelést és a hálózatot a csomópont intézi. Egy csomópont ehhez akár **fej nélkül** (headless) is futhat — nyilvános weboldal nélkül, csak az API-val.",
  },
  consent: {
    h: "Semmi hozzájárulás nélkül",
    p: "A hálózatba csak az kerül, amit a versenyző kifejezetten engedélyez. Az alapértelmezés: **nem vesz részt**.",
    li: [
      "**1. szint:** mutatók sessionönként a világranglistákhoz és a Performance Boardhoz.",
      "**2. szint:** ezen felül menetek, útvonal és fotók, a partnerszervereken is láthatóan.",
      "A helyszín, a pontos kezdési idő és a pulzus egyenként kikapcsolható (a pulzus eleve ki van kapcsolva). 16 év alatti versenyzőktől semmi nem megy ki.",
      "A visszavonás azonnal hat: az aláírt törlési jelölések minden szerverről visszahívják az adatokat.",
    ],
  },
  next: {
    h: "Hogyan tovább",
    p: "A következő részekben: hogyan bíznak meg egymásban a szerverek (aláírások, szerverlista, gyökérkulcsok), hogyan jutnak tovább az adatok olyan csomópontokon át, amelyek nem közvetlen partnerek, és hogyan ugrik be egy tartalékszerver, ha egy csomópont kiesik.",
  },
  bild: {
    betreiber: "Üzemeltető {x}", weitere: "további üzemeltetők", app: "Alkalmazás {x}", rest: "REST API", knoten: "Csomópont {x}",
    direkt: "Web · alkalmazások · órák", auswertung: "pumpfoil.org-kiértékelés",
    legende: ["A nyers adatok az üzemeltetőnél maradnak — csak az eredmények közösek.", "Minden csomópont ugyanazzal a kiértékeléssel számol.", "A kiértékelés frissítései verziózottak, és előre, rögzített napokra élesednek."],
    cap: "Minden üzemeltető saját csomópontot működtet, és minden csomópont ugyanazzal a pumpfoil.org-kiértékeléssel számol. Az alkalmazások REST API-n csatlakoznak, a csomópont kiértékel és kommunikál a hálózattal. A pumpfoil.org-nál nincs külön alkalmazás közöttük: a web, az alkalmazások és az órák közvetlenül a csomóponttal beszélnek.",
  },
  alt: {
    dream: "Az álmunk: minden platform, egy ranglista. A pumpfoiling decentralizálttá válik.",
    email: "Egy mondatban: mint az e-mail, csak pumpfoilinghoz. Különböző szolgáltatók, egy hálózat.",
    anyApp: "Közös ranglisták: bármelyik alkalmazással mehetsz, a rangsor közös. Különböző platformok versenyzői egy rangsorban.",
    nothingChanges: "Semmi nem változik, amíg nem mondasz igent. A fiókod, az alkalmazásaid, a sessionjeid maradnak, ahol vannak.",
    oneTick: "A te döntésed, 1. szint: egy pipa, és máris a listán vagy — a hozzájárulási párbeszédablak az 1. és 2. szinttel.",
    gdpr: "A te adataid: a GDPR bonyolult, mi megkönnyítjük neked. Semmit nem osztunk meg az igened nélkül.",
  },
};
export default t;
