import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Luottamus ilman keskusta";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Luottamus ilman keskusta: avaimet, allekirjoitettu palvelinlista ja kuitit";

const t: N8 = {
  back: "← Osa 7: Federation",
  h1: "Osa 8: Luottamus ilman keskusta",
  subtitle: "Avaimet, allekirjoitettu palvelinlista ja kuitit — mistä solmu tietää, keneen se voi luottaa",
  intro:
    "Osa 7 esitteli idean: monta itsenäistä palvelinta, yksi yhteinen analyysi. Siitä seuraa kysymys, johon jokaisen verkon on vastattava: **keneen solmu luottaa, kun keskuspalvelinta ei ole?** Kuka saa liittyä, kenen luvut lasketaan, ja mistä solmu voi olla varma, että sessio todella tulee ajajan kotisolmusta? Vastauksessa on kolme osaa: jokaisella solmulla on **avain**, **allekirjoitettu palvelinlista** kertoo, mitkä avaimet kuuluvat verkkoon, ja jokainen merkintä kantaa kotisolmunsa **kuittia**.",
  schluessel: {
    h: "Jokaisella solmulla on avain",
    p: "Käyttöönoton yhteydessä jokainen solmu luo oman avainparinsa (**Ed25519**). Yksityinen avain ei koskaan poistu palvelimelta; julkinen avain on solmun identiteetti verkossa.",
    li: [
      "**Jokainen palvelinten välinen pyyntö on allekirjoitettu** — kellonajalla (±5 minuuttia) ja sidottuna vastaanottavaan palvelimeen; kirjoittavia pyyntöjä ei voi toistaa.",
      "Myös kieltäytymiset palaavat allekirjoitettuina (estetty, ei kumppani, estolistalla). Sen jälkeen lähettäjä kysyy uudelleen vain 30 minuutin välein.",
      "Jokainen solmu julkaisee allekirjoitetun **manifestin**: ylläpitäjä, tietosuojayhteyshenkilö, lainkäyttöalue, palvelinsijainnin maa, tarjotut tasot ja hyväksytty verkkosopimuksen versio.",
    ],
  },
  liste: {
    h: "Palvelinlista ja juuriavaimet",
    p: "Se, mitkä avaimet kuuluvat verkkoon, on kirjattu **palvelinlistaan**. Se on voimassa vain, jos siinä on allekirjoitukset **kahdesta kolmesta juuriavaimesta**. Niiden yksityiset osat ovat offline-tilassa eri säilyttäjillä; julkiset osat on kirjoitettu kiinteästi koodiin — näin jokainen solmu tarkistaa listan itse, eikä kenenkään tarvitse luottaa latauspalvelimeen.",
    li: [
      "Lista on **hakemisto** (palvelin, avain, ylläpitäjä, maa, manifestin tiiviste) ja **estolista**.",
      "Vain **korkeampi versio** korvaa nykyisen — vanhaa listaa ei voi syöttää uudelleen.",
      "Listattu palvelin hyväksytään vain **sen omalla** listatulla avaimella.",
      "Estetty palvelin ei enää saa eikä toimita mitään, ei edes muiden solmujen kautta, ja sen data poistetaan kaikkialta.",
    ],
    p2: "Miksi kaksi kolmesta? Yksittäinen kadonnut tai varastettu avain ei riko mitään: se ei yksin pysty allekirjoittamaan listaa eikä estämään verkkoa allekirjoittamasta uutta.",
  },
  arbeit: {
    h: "Työavain rutiineihin",
    p: "Juuriavaimia käytetään mahdollisimman harvoin. Arjen asiakirjat — osan 7 **analyysin versiot** ja hyväksytyt koodiversiot — allekirjoittaa **työavain**. Juuriavaimet nimeävät sen palvelinlistassa vain tähän tarkoitukseen, ja vain ne voivat vaihtaa tai peruuttaa sen. Jos se peruutetaan tai vanhenee, sen asiakirjat lakkaavat heti olemasta voimassa.",
  },
  relay: {
    h: "Välittäminen — ilman että viestinviejään tarvitsee luottaa",
    p: "Kaikki solmut eivät ole kaikkien muiden suoria kumppaneita. Siksi data kulkee myös **välissä olevien solmujen kautta** (relay). Niksi: viestinviejään ei tarvitse luottaa.",
    li: [
      "**Kotisolmu allekirjoittaa jokaisen merkinnän** (kuitti). Välissä olevat solmut välittävät sen muuttamattomana — ne eivät voi muuttaa sitä eivätkä ujuttaa mukaan mitään, mitä kotisolmu ei ole allekirjoittanut.",
      "Vastaanottaja tarkistaa allekirjoituksen kotisolmun avaimella **palvelinlistasta**. Se tallentaa merkinnän vain, jos kuitti on voimassa ja kertoo, että ajaja jakaa koko verkkoon.",
      "Myöhemmin uudelleen syötetty kuitti jää vaikutuksettomaksi eikä sitä välitetä eteenpäin.",
      "Yksityiskohdat (taso 2) kulkevat vain yhteyksiä pitkin, joissa molemmat osapuolet sallivat tason 2. Koko federaation tapahtuman data on **sinetöity** isäntäsolmulle (X25519, AES-GCM) — välissä olevat solmut eivät voi lukea sitä.",
      "Kuuden tunnin välein jokainen kotisolmu allekirjoittaa listan siitä, mitä sillä on verkossa. Mitä listassa ei ole, sen vastaanottajat poistavat; jos voimassa olevaa listaa ei ole ollut 7 päivään, sen kotisolmun data katoaa.",
    ],
    p2: "Jokainen ylläpitäjä päättää omasta solmustaan, välittääkö se muiden dataa lainkaan, ja voi estää solmun kokonaan.",
  },
  loeschen: {
    h: "Myös poistaminen kulkee mukana",
    p: "Mitä on välitetty eteenpäin, täytyy voida hakea takaisin. Siksi poistaminen kulkee samoja reittejä kuin data:",
    li: [
      "Jos ajaja poistaa session, peruu suostumuksensa tai poistaa tilinsä, kotisolmu lähettää **allekirjoitetut poistomerkinnät**.",
      "Ne kulkevat samaa reittiä kuin data — yleensä kopiot ovat poissa kaikkialta muutamassa minuutissa.",
      "Poistomerkinnät hyväksytään vain kotisolmun kuitin kanssa, juuri tämänlaiselle poistolle.",
    ],
  },
  next: {
    h: "Mitä seuraavaksi",
    p: "Osassa 9: mitä tapahtuu, kun solmu kaatuu — miten saman ylläpitäjän varapalvelin pitää käynnissä olevaa kopiota ja astuu tilalle, ja miten kellot ja sovellukset löytävät sen itsestään.",
  },
  bild: {
    wurzeln: "Juuriavaimet", zweiVonDrei: "2 kolmesta allekirjoittaa · offline", liste: "Palvelinlista", listeInhalt: "solmut · avaimet · ylläpitäjät · estolista",
    arbeit: "Työavain", arbeitInhalt: "analyysiversiot · julkaisut", heimat: "Kotisolmu", weiter: "Välissä oleva solmu",
    empfaenger: "Vastaanottava solmu", signiert: "allekirjoittaa merkinnän", unveraendert: "välittää muuttamattomana", prueft: "tarkistaa allekirjoituksen",
    schluesselVon: "kotisolmun avain", links: "Ketkä kuuluvat verkkoon", rechts: "Miten data kulkee", cap:
      "Vasemmalla: juuriavaimet allekirjoittavat palvelinlistan, joka nimeää jokaisen solmun avaimineen; rutiiniasiakirjoja varten ne nimeävät työavaimen. Oikealla: kotisolmu allekirjoittaa jokaisen merkinnän, välissä olevat solmut välittävät sen muuttamattomana, vastaanottaja tarkistaa allekirjoituksen kotisolmun avaimella palvelinlistasta.",
  },
  g: {
    knoten: "Solmu {x}", anfrage: "Pyyntö", zeit: "aika ±5 min", an: "kohde: solmu B", signatur: "A:n allekirjoitus",
    privat: "yksityinen avain pysyy täällä", prueft: "tarkistaa A:n julkisella avaimella", wiederholt: "sama pyyntö uudelleen → hylätty",
    version: "Versio", server: "Palvelin", schluessel: "Avain", betreiber: "Ylläpitäjä", land: "Maa", gesperrt: "estetty",
    signaturen: "allekirjoitukset", alt: "vanhempi", neu: "uudempi", nurHoeher: "vain korkeampi versio korvaa nykyisen",
    selten: "harvoin · offline", setztEin: "nimeää · tarkoitus · voimassaolo", routine: "allekirjoittaa rutiinit",
    fassung: "Analyysiversio", freigabe: "Hyväksytty koodiversio", entzogen: "peruutettu → asiakirjat mitättömiä",
    gastgeber: "Isäntäsolmu", versiegelt: "sinetöity isännälle", kannNicht: "ei voi lukea sitä", oeffnet: "avaa ja analysoi",
    loescht: "Ajaja poistaa", marke: "allekirjoitettu poistomerkintä", weg: "kopio poistettu", minuten: "yleensä minuuteissa",
    cap1: "Jokaisessa pyynnössä on kellonaika, vastaanottaja ja lähettäjän allekirjoitus. Vastaanottaja tarkistaa sen lähettäjän julkisella avaimella; toiseen kertaan toistettu pyyntö hylätään.",
    cap2: "Palvelinlista nimeää jokaisen solmun avaimineen, ylläpitäjineen ja maineen sekä estetyt solmut. Se tarvitsee 2 kolmesta juuriallekirjoituksesta, ja vain korkeampi versio korvaa nykyisen.",
    cap3: "Juuriavaimet nimeävät työavaimen kerran, tiettyyn tarkoitukseen ja määräajaksi. Se allekirjoittaa rutiinit; jos se peruutetaan tai vanhenee, sen asiakirjat lakkaavat heti olemasta voimassa.",
    cap4: "Tapahtuman data on sinetöity isäntäsolmulle. Välissä olevat solmut välittävät sinetöidyn paketin eteenpäin, mutta eivät voi avata sitä.",
    cap5: "Poisto kulkee allekirjoitettuna merkintänä samoja reittejä kuin data — kopiot katoavat kaikkialta.",
  },
};
export default t;
