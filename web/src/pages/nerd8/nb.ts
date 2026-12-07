import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Tillit uten sentrum";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Tillit uten sentrum: nøkler, en signert serverliste og kvitteringer";

const t: N8 = {
  back: "← Del 7: Federation",
  h1: "Del 8: Tillit uten sentrum",
  subtitle: "Nøkler, en signert serverliste og kvitteringer — hvordan en node vet hvem den kan tro på",
  intro:
    "Del 7 viste ideen: mange uavhengige servere, én felles analyse. Det reiser et spørsmål som alle nettverk må svare på: **hvem tror en node på når det ikke finnes noen sentral server?** Hvem får være med, hvem sine tall teller, og hvordan kan en node være sikker på at en økt virkelig kommer fra foilerens hjemmenode? Svaret har tre deler: hver node har en **nøkkel**, en **signert serverliste** sier hvilke nøkler som hører til nettverket, og hver oppføring bærer en **kvittering** fra hjemmenoden sin.",
  schluessel: {
    h: "Hver node har en nøkkel",
    p: "Når en node settes opp, lager den sitt eget nøkkelpar (**Ed25519**). Den private nøkkelen forlater aldri serveren; den offentlige er nodens identitet i nettverket.",
    li: [
      "**Hver forespørsel mellom servere er signert** — med klokkeslett (±5 minutter), bundet til mottakerserveren; skrivende forespørsler kan ikke spilles av på nytt.",
      "Også avslag kommer signert tilbake (blokkert, ikke partner, på sperrelisten). Etter det spør avsenderen bare hvert 30. minutt.",
      "Hver node publiserer et signert **manifest**: operatør, personvernkontakt, jurisdiksjon, vertsland, nivåene den tilbyr og versjonen av nettverksavtalen den har godtatt.",
    ],
  },
  liste: {
    h: "Serverlisten og rotnøklene",
    p: "Hvilke nøkler som hører til nettverket, står i **serverlisten**. Den er bare gyldig med signaturer fra **2 av 3 rotnøkler**. De private delene deres oppbevares offline hos separate forvaltere; de offentlige delene ligger fast i koden — slik sjekker hver node listen selv, og ingen trenger å stole på en nedlastingsserver.",
    li: [
      "Listen er et **register** (server, nøkkel, operatør, land, hash av manifestet) og en **sperreliste**.",
      "Bare en **høyere versjon** erstatter den gjeldende — en gammel liste kan ikke spilles inn igjen.",
      "En oppført server godtas bare med **sin** oppførte nøkkel.",
      "En sperret server får og leverer ingenting lenger, heller ikke via andre noder, og dataene dens slettes overalt.",
    ],
    p2: "Hvorfor 2 av 3? Én enkelt mistet eller stjålet nøkkel ødelegger ingenting: alene kan den verken signere en liste eller hindre nettverket i å signere en ny.",
  },
  arbeit: {
    h: "En arbeidsnøkkel for rutinen",
    p: "Rotnøklene brukes så sjelden som mulig. Dokumentene i hverdagen — **versjonene av analysen** fra del 7 og de frigitte kodeversjonene — signeres av en **arbeidsnøkkel**. Rotnøklene utnevner den i serverlisten, bare til dette formålet, og bare de kan bytte den ut eller trekke den tilbake. Blir den trukket tilbake eller utløper den, slutter dokumentene dens å gjelde umiddelbart.",
  },
  relay: {
    h: "Sende videre — uten å måtte stole på budbringeren",
    p: "Ikke alle noder er direkte partnere med alle andre. Derfor reiser data også **via noder imellom** (relay). Knepet: budbringeren trenger ikke å være til å stole på.",
    li: [
      "**Hjemmenoden signerer hver oppføring** (en kvittering). Noder imellom sender den uendret videre — de kan verken endre den eller smugle inn noe hjemmenoden ikke har signert.",
      "Mottakeren sjekker signaturen mot hjemmenodens nøkkel **fra serverlisten**. Den lagrer en oppføring bare hvis kvitteringen er gyldig og sier at foileren deler i hele nettverket.",
      "En kvittering som spilles inn igjen senere, har ingen virkning og sendes ikke videre.",
      "Detaljer (nivå 2) reiser bare over forbindelser der begge sider tillater nivå 2. Eventdata for et event i hele federasjonen er **forseglet** for vertsnoden (X25519, AES-GCM) — noder imellom kan ikke lese dem.",
      "Hver 6. time signerer hver hjemmenode en liste over det den har i nettverket. Det som ikke står på den, sletter mottakerne; uten gyldig liste på 7 dager forsvinner dataene fra den hjemmenoden.",
    ],
    p2: "Hver operatør bestemmer for sin egen node om den i det hele tatt sender videre data fra andre, og kan blokkere en node helt.",
  },
  loeschen: {
    h: "Også slettingen reiser med",
    p: "Det som er sendt videre, må kunne hentes tilbake. Derfor tar slettingen de samme veiene som dataene:",
    li: [
      "Hvis en foiler sletter en økt, trekker tilbake samtykket eller sletter kontoen, sender hjemmenoden **signerte slettemerker**.",
      "De reiser samme vei som dataene — vanligvis er kopiene borte overalt i løpet av minutter.",
      "Slettemerker godtas bare med en kvittering fra hjemmenoden, nøyaktig for denne typen sletting.",
    ],
  },
  next: {
    h: "Hva som kommer",
    p: "I del 9: hva som skjer når en node faller ut — hvordan en reserveserver hos samme operatør holder en løpende kopi og trer inn, og hvordan klokker og apper finner den av seg selv.",
  },
  bild: {
    wurzeln: "Rotnøkler", zweiVonDrei: "2 av 3 signerer · lagret offline", liste: "Serverliste", listeInhalt: "noder · nøkler · operatører · sperreliste",
    arbeit: "Arbeidsnøkkel", arbeitInhalt: "analyseversjoner · utgivelser", heimat: "Hjemmenode", weiter: "Node imellom",
    empfaenger: "Mottakernode", signiert: "signerer oppføringen", unveraendert: "sender den uendret videre", prueft: "sjekker signaturen",
    schluesselVon: "hjemmenodens nøkkel", links: "Hvem hører til nettverket", rechts: "Slik reiser data", cap:
      "Venstre: rotnøklene signerer serverlisten, som nevner hver node med nøkkelen sin; for rutinedokumenter utnevner de en arbeidsnøkkel. Høyre: hjemmenoden signerer hver oppføring, noder imellom sender den uendret videre, mottakeren sjekker signaturen med hjemmenodens nøkkel fra serverlisten.",
  },
  g: {
    knoten: "Node {x}", anfrage: "Forespørsel", zeit: "tid ±5 min", an: "til: node B", signatur: "signatur fra A",
    privat: "privat nøkkel blir her", prueft: "sjekker med A sin offentlige nøkkel", wiederholt: "samme forespørsel igjen → avvist",
    version: "Versjon", server: "Server", schluessel: "Nøkkel", betreiber: "Operatør", land: "Land", gesperrt: "sperret",
    signaturen: "signaturer", alt: "eldre", neu: "nyere", nurHoeher: "bare en høyere versjon erstatter den gjeldende",
    selten: "sjelden · offline", setztEin: "utnevner · formål · gyldig til", routine: "signerer rutinen",
    fassung: "Analyseversjon", freigabe: "Frigitt kodeversjon", entzogen: "trukket tilbake → dok. ugyldige",
    gastgeber: "Vertsnode", versiegelt: "forseglet for verten", kannNicht: "kan ikke lese den", oeffnet: "åpner og analyserer",
    loescht: "Foileren sletter", marke: "signert slettemerke", weg: "kopi slettet", minuten: "som regel innen minutter",
    cap1: "Hver forespørsel bærer klokkeslett, mottaker og avsenderens signatur. Mottakeren sjekker den med avsenderens offentlige nøkkel; en forespørsel som spilles av en gang til, avvises.",
    cap2: "Serverlisten nevner hver node med nøkkel, operatør og land, i tillegg til de sperrede. Den trenger 2 av de 3 rotsignaturene, og bare en høyere versjon erstatter den gjeldende.",
    cap3: "Rotnøklene utnevner arbeidsnøkkelen én gang, for et formål og en periode. Den signerer rutinen; blir den trukket tilbake eller utløper den, slutter dokumentene dens å gjelde umiddelbart.",
    cap4: "Eventdata er forseglet for vertsnoden. Noder imellom sender den forseglede pakken videre, men kan ikke åpne den.",
    cap5: "En sletting reiser som signert merke langs de samme veiene som dataene — kopiene forsvinner overalt.",
  },
};
export default t;
