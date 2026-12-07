import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "Federation: monta palvelinta, yksi analyysi — miten alustasta tulee verkko";

const t: N7 = {
  back: "← Osa 6: Pumppaukset ja liuku",
  h1: "Osa 7: Federation",
  subtitle: "Monta palvelinta, yksi analyysi — miten alustasta tulee verkko",
  intro:
    "Tähän asti kaikki on kulkenut yhden ainoan palvelimen kautta: pumpfoil.org. Se on kätevää, mutta siinä on yksi ongelma: palvelin, avaimet ja data ovat kaikki yhden paikan varassa. Jos se kaatuu, kaikki pysähtyy. Ja seuran tai toisen sovelluksen, joka haluaa mukaan, on lähetettävä ajajansa meille. **Pumpfoil Federation** kääntää tämän toisin päin: pumpfoil.org ei ole enää *se* alusta, vaan **ensimmäinen solmu** monen solmun verkossa.",
  why: {
    h: "Mistä on kyse",
    p: "Yksi tavoite on kaiken yläpuolella: **yhteinen tulostaulukko, jonka luvut ovat todella vertailukelpoisia** — riippumatta siitä, millä palvelimella joku ajaa, millä kellolla tai minkä sovelluksen kautta hän tallentaa. Lisäksi:",
    li: [
      "**Ei yksittäistä vikapistettä.** Jos palvelin kaatuu, yhteisö menettää yhden solmun, ei verkkoa.",
      "**Datan itsemääräämisoikeus.** Seuran tai palveluntarjoajan data on sen omalla palvelimella, ei meillä.",
      "**Avoin koodi.** Kaikki on GitHubissa AGPL-lisenssillä. Jokainen solmu ajaa täsmälleen tätä koodia, ja muutokset on julkaistava — koodipohja pysyy yhtenä.",
    ],
  },
  algo: {
    h: "Sama analyysi kaikille",
    p: "Ranking on reilu vain, jos jokainen ajo tunnistetaan ja mitataan samalla tavalla. Siksi **jokainen solmu laskee täsmälleen samalla algoritmilla** — ajojen tunnistus, pumppausten ja liu’un tunnistus sekä sprintit osista 2–6.",
    li: [
      "Analyysin lähdekoodista, malleista ja taulukoista lasketaan **sormenjälki**. Jokainen solmu ilmoittaa sormenjälkensä, ja jokainen verkon merkintä kantaa sitä mukanaan.",
      "Voimassa oleva versio on kirjattu **allekirjoitettuun listaan**. Uusi versio ilmoitetaan **7 päivää etukäteen**; sinä aikana kaikki solmut laskevat taustalla valmiiksi ja vaihtavat samana päivänä. Käynnissä olevan tapahtuman aikana mikään ei muutu.",
      "Merkintä, joka on laskettu eri analyysillä, ei siirtymäajan jälkeen enää lasketa yhteisiin tuloksiin.",
    ],
    p2: "Näin kukaan ei voi tehdä ennätyksiä *anteliaammalla* tunnistuksella — ei edes vahingossa.",
  },
  nodes: {
    h: "Solmut eri ylläpitäjillä",
    p: "**Solmu** on täydellinen pumpfoil-palvelin: tietokanta, analyysi, tilit, tulostaulukot. Jokainen ylläpitäjä — liitto, seura tai sovellustarjoaja — pyörittää omaansa.",
    li: [
      "Jokaisella ajajalla on **täsmälleen yksi kotisolmu**. Sinne hänen tallennuksensa saapuvat, siellä ne analysoidaan ja siellä raakadata pysyy. **GPS-raakadata ja kiihtyvyysarvot eivät koskaan poistu kotisolmusta.**",
      "Verkkoon kuuluvat palvelimet on kirjattu **allekirjoitettuun palvelinlistaan**. Se on voimassa vain, jos siinä on allekirjoitukset kahdesta kolmesta juuriavaimesta, joita eri säilyttäjät pitävät offline-tilassa. Palvelin, joka toimittaa roskaa, poistetaan estolistan kautta — kokonaan.",
      "Jokainen ylläpitäjä vastaa itse omista ajajistaan, myös GDPR:n eli tietosuoja-asetuksen mukaan. Keskitettyä tietokantaa tai yhteistä tilien taustajärjestelmää ei ole.",
    ],
  },
  rest: {
    h: "Liittyminen RESTin kautta: sovellus pysyy, solmu laskee",
    p: "Kaikki palveluntarjoajat eivät halua omaa verkkokäyttöliittymää. Harjoitussovelluksella on omat ajajansa, oma ulkoasunsa, oma kelloyhteytensä — ja sen pitäisi silti päästä mukaan. Sitä varten solmulla on **REST-rajapinta**:",
    li: [
      "Sovellus lähettää tallennuksen (FIT, GPX tai TCX) **omaan solmuunsa**.",
      "Solmu **analysoi sen** — samalla tunnistuksella kuin kaikki muut solmut — ja palauttaa ajot, matkat, pumppaukset ja sprintit.",
      "Jos ajaja on antanut suostumuksensa, solmu **siirtää** tulokset verkkoon: allekirjoitettuina, ajajan yksityisyysasetusten mukaisesti ja poistomerkinnöin, kun hän poistaa jotain.",
    ],
    p2: "Sovelluksen ei siis tarvitse rakentaa analyysiä uudelleen eikä puhua verkon protokollaa. Se pysyy sellaisena kuin on; analyysin ja verkon hoitaa solmu. Solmu voi tätä varten toimia jopa **headless**-tilassa — ilman julkista verkkosivua, pelkällä rajapinnalla.",
  },
  consent: {
    h: "Ei mitään ilman suostumusta",
    p: "Verkkoon menee vain se, minkä ajaja nimenomaisesti sallii. Oletus on: **ei osallistumista**.",
    li: [
      "**Taso 1:** sessiokohtaiset tunnusluvut maailmanlaajuisiin tulostaulukoihin ja Performance Boardiin.",
      "**Taso 2:** lisäksi ajot, reitti ja kuvat, näkyvissä kumppanipalvelimilla.",
      "Sijainnin, tarkan aloitusajan ja sykkeen voi kytkeä pois erikseen (syke on alusta asti pois päältä). Alle 16-vuotiailta ei lähde mitään.",
      "Suostumuksen peruminen tulee voimaan heti: allekirjoitetut poistomerkinnät vetävät datan takaisin kaikilta palvelimilta.",
    ],
  },
  next: {
    h: "Mitä seuraavaksi",
    p: "Seuraavissa osissa: miten palvelimet luottavat toisiinsa (allekirjoitukset, palvelinlista, juuriavaimet), miten data välitetään sellaisten solmujen kautta, jotka eivät ole suoria kumppaneita, ja miten varapalvelin astuu tilalle, kun solmu kaatuu.",
  },
  bild: {
    betreiber: "Ylläpitäjä {x}", weitere: "muut ylläpitäjät", app: "Sovellus {x}", rest: "REST API", knoten: "Solmu {x}",
    direkt: "Web · sovellukset · kellot", auswertung: "pumpfoil.org-analyysi",
    legende: ["Raakadata pysyy ylläpitäjällä — vain tulokset jaetaan.", "Jokainen solmu laskee samalla analyysillä.", "Analyysin päivitykset versioidaan ja otetaan käyttöön ennalta sovittuina päivinä."],
    cap: "Jokainen ylläpitäjä pyörittää omaa solmuaan, ja jokainen solmu laskee samalla pumpfoil.org-analyysillä. Sovellukset liittyvät REST API:n kautta, solmu analysoi ja keskustelee verkon kanssa. pumpfoil.orgissa välissä ei ole sovellusta: web, sovellukset ja kellot puhuvat suoraan solmun kanssa.",
  },
  alt: {
    dream: "Unelmamme: kaikki alustat, yksi tulostaulukko. Pumpfoilaus hajautuu.",
    email: "Yhdellä lauseella: kuin sähköposti, mutta pumpfoilaukseen. Eri palveluntarjoajat, yksi verkko.",
    anyApp: "Yhteiset tulostaulukot: aja millä sovelluksella tahansa, tuloksiin yhdessä. Eri alustojen ajajat samassa rankingissa.",
    nothingChanges: "Mikään ei muutu, ellet sano kyllä. Tilisi, sovelluksesi ja sessiosi pysyvät siellä, missä ne ovat.",
    oneTick: "Sinun valintasi, taso 1: yksi rasti, ja olet listalla — suostumusikkuna, jossa on taso 1 ja taso 2.",
    gdpr: "Sinun datasi: GDPR on vaikea, me teemme siitä helppoa. Mitään ei jaeta ilman kyllä-vastaustasi.",
  },
};
export default t;
