import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Bizalom központ nélkül";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Bizalom központ nélkül: kulcsok, aláírt szerverlista és igazolások";
const t: N8 = {
  back: "← 7. rész: A Federation",
  h1: "8. rész: Bizalom központ nélkül",
  subtitle: "Kulcsok, aláírt szerverlista és igazolások — honnan tudja egy csomópont, kinek hihet",
  intro:
    "A 7. rész bemutatta az ötletet: sok független szerver, egy közös kiértékelés. Ebből egy kérdés következik, amelyre minden hálózatnak válaszolnia kell: **Kinek hisz egy csomópont, ha nincs központ?** Ki csatlakozhat, kinek a számai számítanak, és honnan tudja egy csomópont, hogy egy session valóban a versenyző otthoni csomópontjáról érkezik? A válasz három részből áll: minden csomópontnak van egy **kulcsa**, egy **aláírt szerverlista** megmondja, mely kulcsok tartoznak a hálózathoz, és minden bejegyzés hordozza az otthoni csomópontja **igazolását**.",
  schluessel: {
    h: "Minden csomópontnak van kulcsa",
    p: "Beállításkor minden csomópont saját kulcspárt hoz létre (**Ed25519**). A privát kulcs soha nem hagyja el a szervert; a nyilvános kulcs a csomópont identitása a hálózatban.",
    li: [
      "**Minden szerverek közötti kérés alá van írva** — időbélyeggel (±5 perc), a címzetthez kötve; az író kérések nem ismételhetők meg.",
      "Az elutasítások is aláírva érkeznek (letiltva, nem partner, tiltólistán). Ezután a küldő már csak 30 percenként kérdez újra.",
      "Minden csomópont aláírt **manifestet** tesz közzé: üzemeltető, adatvédelmi kapcsolattartó, joghatóság, tárhely országa, a kínált szintek és a hálózati megállapodás elfogadott változata.",
    ],
  },
  liste: {
    h: "A szerverlista és a gyökérkulcsok",
    p: "Hogy mely kulcsok tartoznak a hálózathoz, az a **szerverlistában** áll. Csak a **3 gyökérkulcsból 2** aláírásával érvényes. Ezek privát részeit offline, egymástól független őrzők tartják, a nyilvános részek be vannak építve a kódba — így minden csomópont maga ellenőrzi a listát, senkinek sem kell megbíznia egy letöltőszerverben.",
    li: [
      "A lista egy **névjegyzék** (szerver, kulcs, üzemeltető, ország, a manifest hash-e) és egy **tiltólista**.",
      "Az aktuálisat csak **magasabb verzió** válthatja fel — régi lista nem játszható vissza.",
      "Egy listázott szervert csak a **saját** listázott kulcsával fogadnak el.",
      "Egy letiltott szerver semmit nem kap és semmit nem szállít, más csomópontokon keresztül sem, az adatait pedig mindenhol törlik.",
    ],
    p2: "Miért 3-ból 2? Egyetlen elveszett vagy ellopott kulcs nem okoz kárt: egyedül nem írhat alá listát, és nem akadályozhatja meg, hogy a hálózat újat írjon alá.",
  },
  arbeit: {
    h: "Munkakulcs a rutinhoz",
    p: "A gyökérkulcsokat a lehető legritkábban használják. A mindennapi dokumentumokat — a 7. részben leírt **kiértékelési változatokat** és a jóváhagyott kódváltozatokat — egy **munkakulcs** írja alá. Ezt a gyökérkulcsok jelölik ki a szerverlistában, csak erre a célra, és csak ők cserélhetik le vagy vonhatják vissza. Ha visszavonják vagy lejár, a dokumentumai azonnal érvényüket vesztik.",
  },
  relay: {
    h: "Továbbadás — anélkül, hogy a futárban meg kellene bízni",
    p: "Nem minden csomópont közvetlen partnere minden másiknak. Ezért az adatok **köztes csomópontokon át** is utaznak (relay). A trükk: a futárban nem kell megbízni.",
    li: [
      "Az **otthoni csomópont minden bejegyzést aláír** (igazolás). A köztes csomópontok változatlanul adják tovább — semmit nem módosíthatnak, és semmit nem csempészhetnek be, amit az otthoni csomópont nem írt alá.",
      "A címzett az aláírást az otthoni csomópont **szerverlistában szereplő** kulcsával ellenőrzi. Csak akkor tárolja a bejegyzést, ha az igazolás érvényes, és azt mondja, hogy a versenyző az egész hálózattal megosztja.",
      "Egy később visszajátszott igazolásnak nincs hatása, és nem adják tovább.",
      "A részletek (2. szint) csak olyan kapcsolatokon utaznak, ahol mindkét fél engedélyezi a 2. szintet. Egy federation-szintű esemény adatai a rendező csomópont számára **le vannak pecsételve** (X25519, AES-GCM) — a köztes csomópontok nem olvashatják.",
      "Minden otthoni csomópont 6 óránként aláír egy listát arról, ami a hálózatban van tőle. Ami nincs rajta, azt a címzettek törlik; ha 7 napig nincs érvényes lista, az adott otthoni csomópont adatai eltűnnek.",
    ],
    p2: "Minden üzemeltető maga dönti el a csomópontjáról, hogy egyáltalán továbbadja-e mások adatait, és egy csomópontot teljesen le is tilthat.",
  },
  loeschen: {
    h: "A törlés is utazik",
    p: "Amit továbbadtak, annak visszahívhatónak kell lennie. Ezért a törlés ugyanazokon az utakon halad, mint az adatok:",
    li: [
      "Ha egy versenyző töröl egy sessiont, visszavonja a hozzájárulását vagy törli a fiókját, az otthoni csomópont **aláírt törlési jelöléseket** küld.",
      "Ezek ugyanazon az úton utaznak, mint az adatok — a másolatok általában perceken belül mindenhonnan eltűnnek.",
      "A törlési jelöléseket csak az otthoni csomópont igazolásával fogadják el, pontosan az adott fajta törlésre.",
    ],
  },
  next: {
    h: "Hogyan tovább",
    p: "A 9. részben: mi történik, ha egy csomópont kiesik — hogyan tart futó másolatot és ugrik be ugyanannak az üzemeltetőnek a tartalékszervere, és hogyan találják meg az órák és az alkalmazások maguktól.",
  },
  bild: {
    wurzeln: "Gyökérkulcsok", zweiVonDrei: "3-ból 2 ír alá · offline őrizve", liste: "Szerverlista", listeInhalt: "csomópont · kulcs · üzemeltető · tiltólista",
    arbeit: "Munkakulcs", arbeitInhalt: "kiértékelési változatok · kiadások", heimat: "Otthoni csomópont", weiter: "Köztes csomópont",
    empfaenger: "Címzett csomópont", signiert: "aláírja a bejegyzést", unveraendert: "változatlanul továbbadja", prueft: "ellenőrzi az aláírást",
    schluesselVon: "az otthoni csomópont kulcsa", links: "Ki tartozik a hálózathoz", rechts: "Hogyan utaznak az adatok", cap:
      "Balra: a gyökérkulcsok aláírják a szerverlistát, amely minden csomópontot a kulcsával együtt felsorol; a rutindokumentumokhoz munkakulcsot jelölnek ki. Jobbra: az otthoni csomópont minden bejegyzést aláír, a köztes csomópontok változatlanul továbbadják, a címzett pedig az otthoni csomópont szerverlistából vett kulcsával ellenőrzi az aláírást.",
  },
  g: {
    knoten: "Csomópont {x}", anfrage: "Kérés", zeit: "idő ±5 perc", an: "→ csomópont B",
    signatur: "az A aláírása", privat: "a privát kulcs itt marad", prueft: "az A nyilvános kulcsával ellenőrzi", wiederholt: "ugyanaz a kérés újra → elutasítva",
    version: "Verzió", server: "Szerver", schluessel: "Kulcs", betreiber: "Üzemeltető",
    land: "Ország", gesperrt: "letiltva", signaturen: "aláírás", alt: "régebbi",
    neu: "újabb", nurHoeher: "csak magasabb verzió váltja fel az aktuálisat", selten: "ritkán · offline", setztEin: "kijelöl · cél · lejárat",
    routine: "aláírja a rutint", fassung: "Kiértékelési változat", freigabe: "Jóváhagyott kódváltozat", entzogen: "visszavonva → érvénytelen dokumentumok",
    gastgeber: "Rendező", versiegelt: "a rendezőnek lepecsételve", kannNicht: "nem tudja olvasni", oeffnet: "kibontja és értékeli",
    loescht: "A versenyző töröl", marke: "aláírt törlési jelölés", weg: "másolat törölve", minuten: "általában perceken belül",
    cap1: "Minden kérés magában hordozza az időt, a címzettet és a küldő aláírását. A címzett a küldő nyilvános kulcsával ellenőrzi; a másodszor visszajátszott kérést elutasítja.",
    cap2: "A szerverlista minden csomópontot felsorol a kulcsával, üzemeltetőjével és országával, valamint a letiltottakat. A 3 gyökéraláírásból 2 kell hozzá, és az aktuálisat csak magasabb verzió válthatja fel.",
    cap3: "A gyökérkulcsok egyszer jelölik ki a munkakulcsot, egy célra és egy időszakra. Az írja alá a rutint; ha visszavonják vagy lejár, a dokumentumai azonnal érvényüket vesztik.",
    cap4: "Az esemény adatai a rendező csomópont számára le vannak pecsételve. A köztes csomópontok továbbadják a lepecsételt csomagot, de nem tudják kinyitni.",
    cap5: "A törlés aláírt jelölésként ugyanazokon az utakon halad, mint az adatok — a másolatok mindenhonnan eltűnnek.",
  },
};
export default t;
