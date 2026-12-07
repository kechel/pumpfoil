import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "Federationen";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "Federationen: mange servere, én analyse — sådan bliver en platform til et netværk";
const t: N7 = {
  back: "← Del 6: Pumps og glid",
  h1: "Del 7: Federationen",
  subtitle: "Mange servere, én analyse — sådan bliver en platform til et netværk",
  intro:
    "Indtil nu er alt gået gennem en enkelt server: pumpfoil.org. Det er bekvemt, men der er en hage: server, nøgler og data hænger alle på ét sted. Falder det ud, står alt stille. Og en klub eller en anden app, der vil være med, må sende sine ryttere over til os. **Pumpfoil Federation** vender det om: pumpfoil.org er ikke længere *den* platform, men den **første node** i et netværk af mange.",
  why: {
    h: "Hvad det handler om",
    p: "Ét mål står over alt andet: **en fælles rangliste, hvis tal virkelig kan sammenlignes** — uanset hvilken server man kører på, hvilket ur man bruger, og hvilken app man optager med. Dertil kommer:",
    li: [
      "**Intet enkelt fejlpunkt.** Går en server ned, mister fællesskabet en node, ikke netværket.",
      "**Datasuverænitet.** En klubs eller udbyders data ligger på dens egen server, ikke hos os.",
      "**Åben kode.** Alt ligger på GitHub under AGPL. Hver node kører netop denne kode, og ændringer skal offentliggøres — kodebasen forbliver én.",
    ],
  },
  algo: {
    h: "Samme analyse for alle",
    p: "En rangliste er kun fair, hvis hver tur registreres og måles på samme måde. Derfor **regner hver node med nøjagtig den samme algoritme** — turregistrering, pump- og glidregistrering og sprints fra del 2 til 6.",
    li: [
      "Ud fra analysens kildekode, modeller og tabeller beregnes et **fingeraftryk**. Hver node melder sit fingeraftryk, og hver post i netværket bærer det med sig.",
      "Hvilken version der gælder, står i en **signeret liste**. En ny version annonceres **7 dage i forvejen**; i den tid forudberegner alle noder i baggrunden og skifter samme dag. Under et igangværende event ændres intet.",
      "En post, der er beregnet med en anden analyse, tæller ikke længere i fælles ranglister, når overgangsperioden er forbi.",
    ],
    p2: "Så ingen kan lave rekorder med en mere *gavmild* registrering — heller ikke ved et uheld.",
  },
  nodes: {
    h: "Noder hos forskellige operatører",
    p: "En **node** er en komplet pumpfoil-server: database, analyse, konti, ranglister. Hver operatør — et forbund, en klub, en app-udbyder — driver sin egen.",
    li: [
      "Hver rytter har **præcis én hjemmenode**. Dér lander optagelserne, dér analyseres de, og dér bliver rådataene. **Rå GPS-data og accelerationsværdier forlader aldrig hjemmenoden.**",
      "Hvilke servere der hører til netværket, står i en **signeret serverliste**. Den er kun gyldig med signaturer fra 2 af 3 rodnøgler, som opbevares offline hos adskilte forvaltere. En server, der leverer vrøvl, smides ud via blokeringslisten — som helhed.",
      "Hver operatør er selv ansvarlig for sine ryttere, også efter GDPR (databeskyttelsesforordningen). Der er ingen central database og ingen fælles konto-backend.",
    ],
  },
  rest: {
    h: "Tilslutning via REST: appen bliver, noden regner",
    p: "Ikke alle udbydere ønsker deres egen weboverflade. En træningsapp har sine ryttere, sit design, sin ur-integration — og skal alligevel kunne være med. Det er det, nodens **REST-grænseflade** er til:",
    li: [
      "Appen sender optagelsen (FIT, GPX eller TCX) til **sin egen node**.",
      "Noden **analyserer den** — med samme registrering som alle andre noder — og returnerer ture, distancer, pumps og sprints.",
      "Har rytteren givet samtykke, **overfører noden** resultaterne til netværket: signeret, efter rytterens privatlivsindstillinger og med sletmarkører, når noget slettes.",
    ],
    p2: "Appen skal altså hverken genopbygge analysen eller tale netværksprotokollen. Den forbliver, hvad den er; analyse og netværk klarer noden. En node kan til det formål også køre **headless** — helt uden offentlig hjemmeside, kun med grænsefladen.",
  },
  consent: {
    h: "Intet uden samtykke",
    p: "Kun det, rytteren udtrykkeligt frigiver, går ud på netværket. Standarden er: **ikke deltage**.",
    li: [
      "**Niveau 1:** nøgletal pr. session til de globale ranglister og Performance Board.",
      "**Niveau 2:** derudover ture, spor og fotos, synlige på partnerservere.",
      "Sted, præcist starttidspunkt og puls kan slås fra enkeltvis (puls er slået fra fra starten). For ryttere under 16 går intet ud.",
      "En tilbagekaldelse virker med det samme: signerede sletmarkører henter dataene tilbage fra alle servere.",
    ],
  },
  next: {
    h: "Hvad der kommer",
    p: "I de næste dele: hvordan serverne stoler på hinanden (signaturer, serverliste, rodnøgler), hvordan data sendes videre gennem noder, der ikke er direkte partnere, og hvordan en reserveserver træder til, når en node falder ud.",
  },
  bild: {
    betreiber: "Operatør {x}", weitere: "flere operatører", app: "App {x}", rest: "REST-API", knoten: "Node {x}",
    direkt: "Web · apps · ure", auswertung: "pumpfoil.org-analyse",
    legende: ["Rådata bliver hos operatøren — kun resultater deles.", "Hver node kører den samme analyse.", "Analyseopdateringer er versionerede og rulles ud i forvejen til faste skæringsdatoer."],
    cap: "Hver operatør driver sin egen node, og hver node kører den samme pumpfoil.org-analyse. Apps tilslutter sig via REST-API’et, noden analyserer og taler med netværket. Hos pumpfoil.org er der ingen app imellem: web, apps og ure taler direkte med noden.",
  },
  alt: {
    dream: "Vores drøm: alle platforme, én rangliste. Pumpfoiling bliver decentral.",
    email: "I én sætning: ligesom e-mail, bare til pumpfoiling. Forskellige udbydere, ét netværk.",
    anyApp: "Fælles ranglister: kør med en hvilken som helst app, kom på listen sammen. Ryttere fra forskellige platforme i én rangliste.",
    nothingChanges: "Intet ændrer sig, før du siger ja. Din konto, dine apps, dine sessioner bliver, hvor de er.",
    oneTick: "Dit valg, niveau 1: ét flueben, og du er på listen — samtykkedialogen med niveau 1 og niveau 2.",
    gdpr: "Dine data: GDPR er svært, vi gør det let for dig. Intet deles uden dit ja.",
  },
};
export default t;
