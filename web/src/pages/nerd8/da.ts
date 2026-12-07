import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Tillid uden centrum";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Tillid uden centrum: nøgler, en signeret serverliste og kvitteringer";
const t: N8 = {
  back: "← Del 7: Federationen",
  h1: "Del 8: Tillid uden centrum",
  subtitle: "Nøgler, en signeret serverliste og kvitteringer — sådan ved en node, hvem den kan tro på",
  intro:
    "Del 7 viste idéen: mange uafhængige servere, én fælles analyse. Det rejser et spørgsmål, som ethvert netværk må besvare: **Hvem tror en node på, når der ikke er nogen central server?** Hvem må være med, hvis tal tæller, og hvordan kan en node være sikker på, at en session virkelig kommer fra rytterens hjemmenode? Svaret har tre dele: Hver node har en **nøgle**, en **signeret serverliste** siger, hvilke nøgler der hører til netværket, og hver post bærer en **kvittering** fra sin hjemmenode.",
  schluessel: {
    h: "Hver node har en nøgle",
    p: "Når en node sættes op, laver den sit eget nøglepar (**Ed25519**). Den private nøgle forlader aldrig serveren; den offentlige er nodens identitet i netværket.",
    li: [
      "**Hver forespørgsel mellem servere er signeret** — med klokkeslæt (±5 minutter) og bundet til den modtagende server; skrivende forespørgsler kan ikke afspilles igen.",
      "Også afvisninger kommer signeret tilbage (blokeret, ikke partner, på blokeringslisten). Derefter spørger afsenderen kun igen hvert 30. minut.",
      "Hver node offentliggør et signeret **manifest**: operatør, kontakt for databeskyttelse, retsområde, hostingland, de niveauer den tilbyder, og den version af netværksaftalen den har accepteret.",
    ],
  },
  liste: {
    h: "Serverlisten og rodnøglerne",
    p: "Hvilke nøgler der hører til netværket, står i **serverlisten**. Den er kun gyldig med signaturer fra **2 af 3 rodnøgler**. Deres private dele opbevares offline hos adskilte forvaltere; de offentlige dele er bygget ind i koden — så hver node tjekker selv listen, og ingen behøver at stole på en downloadserver.",
    li: [
      "Listen er et **register** (server, nøgle, operatør, land, hash af manifestet) og en **blokeringsliste**.",
      "Kun en **højere version** erstatter den aktuelle — en gammel liste kan ikke spilles ind igen.",
      "En listet server accepteres kun med **sin egen** listede nøgle.",
      "En blokeret server får intet og leverer intet, heller ikke via andre noder, og dens data slettes overalt.",
    ],
    p2: "Hvorfor 2 af 3? En enkelt mistet eller stjålet nøgle ødelægger intet: Den kan hverken signere en liste alene eller forhindre netværket i at signere en ny.",
  },
  arbeit: {
    h: "En arbejdsnøgle til rutinen",
    p: "Rodnøglerne bruges så sjældent som muligt. Hverdagens dokumenter — **versionerne af analysen** fra del 7 og de frigivne kodeversioner — signeres af en **arbejdsnøgle**. Rødderne indsætter den i serverlisten, kun til dette formål, og kun de kan udskifte eller tilbagekalde den. Bliver den tilbagekaldt eller udløber den, holder dens dokumenter straks op med at gælde.",
  },
  relay: {
    h: "Videregivelse — uden at skulle stole på budbringeren",
    p: "Ikke hver node er direkte partner med alle andre. Data rejser derfor også **gennem noder imellem** (relay). Tricket: Budbringeren behøver man ikke at stole på.",
    li: [
      "**Hjemmenoden signerer hver post** (kvittering). Noder imellem sender den uændret videre — de kan hverken ændre den eller smugle noget ind, som hjemmenoden ikke har signeret.",
      "Modtageren tjekker signaturen med hjemmenodens nøgle **fra serverlisten**. En post gemmes kun, hvis kvitteringen er gyldig og siger, at rytteren deler den i hele netværket.",
      "En kvittering, der spilles ind igen senere, har ingen virkning og sendes ikke videre.",
      "Detaljer (niveau 2) rejser kun over forbindelser, hvor begge sider tillader niveau 2. Eventdata fra et federationsdækkende event er **forseglet** til værtsnoden (X25519, AES-GCM) — noder imellem kan ikke læse dem.",
      "Hver 6. time signerer hver hjemmenode en liste over det, den har i netværket. Det, der ikke står på listen, sletter modtagerne; uden en gyldig liste i 7 dage forsvinder den hjemmenodes data.",
    ],
    p2: "Hver operatør bestemmer for sin egen node, om den overhovedet sender andres data videre, og kan blokere en node helt.",
  },
  loeschen: {
    h: "Sletning rejser også med",
    p: "Det, der er givet videre, skal kunne hentes tilbage. Derfor tager sletningen de samme veje som dataene:",
    li: [
      "Sletter en rytter en session, tilbagekalder sit samtykke eller sletter sin konto, sender hjemmenoden **signerede sletmarkører**.",
      "De rejser ad samme vej som dataene — som regel er kopierne væk overalt inden for få minutter.",
      "Sletmarkører accepteres kun med en kvittering fra hjemmenoden, netop for denne type sletning.",
    ],
  },
  next: {
    h: "Hvad der kommer",
    p: "I del 9: hvad der sker, når en node falder ud — hvordan en reserveserver hos samme operatør holder en kørende kopi og træder til, og hvordan ure og apps finder den af sig selv.",
  },
  bild: {
    wurzeln: "Rodnøgler", zweiVonDrei: "2 af 3 signerer · opbevares offline", liste: "Serverliste", listeInhalt: "noder · nøgler · operatører · blokering",
    arbeit: "Arbejdsnøgle", arbeitInhalt: "analyseversioner · frigivelser", heimat: "Hjemmenode", weiter: "Node imellem",
    empfaenger: "Modtagende node", signiert: "signerer posten", unveraendert: "sender uændret videre", prueft: "tjekker signaturen",
    schluesselVon: "hjemmenodens nøgle", links: "Hvem hører til netværket", rechts: "Sådan rejser data", cap:
      "Til venstre: Rodnøglerne signerer serverlisten, som nævner hver node med dens nøgle; til rutinedokumenter indsætter de en arbejdsnøgle. Til højre: Hjemmenoden signerer hver post, noder imellem sender den uændret videre, og modtageren tjekker signaturen med hjemmenodens nøgle fra serverlisten.",
  },
  g: {
    knoten: "Node {x}", anfrage: "Forespørgsel", zeit: "tid ±5 min", an: "til: node B",
    signatur: "A’s signatur", privat: "privat nøgle bliver her", prueft: "tjekker med A’s offentlige nøgle", wiederholt: "samme forespørgsel igen → afvist",
    version: "Version", server: "Server", schluessel: "Nøgle", betreiber: "Operatør",
    land: "Land", gesperrt: "blokeret", signaturen: "signaturer", alt: "ældre",
    neu: "nyere", nurHoeher: "kun en højere version erstatter den aktuelle", selten: "sjældent · offline", setztEin: "indsætter · formål · gyldig til",
    routine: "signerer rutinen", fassung: "Analyseversion", freigabe: "Frigivet kodeversion", entzogen: "tilbagekaldt → dokumenter ugyldige",
    gastgeber: "Værtsnode", versiegelt: "forseglet til værten", kannNicht: "kan ikke læse den", oeffnet: "åbner og beregner",
    loescht: "Rytter sletter", marke: "signeret sletmarkør", weg: "kopi slettet", minuten: "som regel inden for minutter",
    cap1: "Hver forespørgsel bærer tidspunktet, modtageren og afsenderens signatur. Modtageren tjekker den med afsenderens offentlige nøgle; en forespørgsel, der afspilles igen, afvises.",
    cap2: "Serverlisten nævner hver node med dens nøgle, operatør og land, plus de blokerede. Den kræver 2 af de 3 rodsignaturer, og kun en højere version erstatter den aktuelle.",
    cap3: "Rodnøglerne indsætter arbejdsnøglen én gang, til et formål og for en periode. Den signerer rutinen; bliver den tilbagekaldt eller udløber den, holder dens dokumenter straks op med at gælde.",
    cap4: "Eventdata er forseglet til værtsnoden. Noder imellem sender den forseglede pakke videre, men kan ikke åbne den.",
    cap5: "En sletning rejser som en signeret markør ad de samme veje som dataene — kopierne forsvinder overalt.",
  },
};
export default t;
