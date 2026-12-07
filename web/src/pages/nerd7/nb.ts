import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "Federation: mange servere, én analyse — slik blir en plattform et nettverk";

const t: N7 = {
  back: "← Del 6: Pump og gli",
  h1: "Del 7: Federation",
  subtitle: "Mange servere, én analyse — slik blir en plattform et nettverk",
  intro:
    "Til nå har alt gått gjennom én enkelt server: pumpfoil.org. Det er praktisk, men det har en hake: server, nøkler og data henger alle på ett sted. Faller det ut, stopper alt. Og en klubb eller en annen app som vil være med, må sende foilerne sine til oss. **Pumpfoil Federation** snur dette: pumpfoil.org er ikke lenger *plattformen*, men den **første noden** i et nettverk av mange.",
  why: {
    h: "Hva det handler om",
    p: "Ett mål står over alt: **en felles toppliste der tallene virkelig kan sammenlignes** — uansett hvilken server noen kjører på, hvilken klokke de bruker eller hvilken app de tar opp med. I tillegg:",
    li: [
      "**Ikke ett enkelt feilpunkt.** Går en server ned, mister fellesskapet én node, ikke nettverket.",
      "**Datasuverenitet.** Dataene til en klubb eller tilbyder ligger på deres egen server, ikke hos oss.",
      "**Åpen kode.** Alt ligger på GitHub under AGPL. Hver node kjører nøyaktig denne koden, og endringer må publiseres — kodebasen forblir én.",
    ],
  },
  algo: {
    h: "Samme analyse for alle",
    p: "En rangering er bare rettferdig hvis hver tur blir gjenkjent og målt på samme måte. Derfor **regner hver node med nøyaktig samme algoritme** — turgjenkjenningen, pump- og glidegjenkjenningen og sprintene fra del 2 til 6.",
    li: [
      "Over kildekoden, modellene og tabellene i analysen beregnes et **fingeravtrykk**. Hver node melder sitt fingeravtrykk, og hver oppføring i nettverket bærer det med seg.",
      "Hvilken versjon som gjelder, står i en **signert liste**. En ny versjon varsles **7 dager i forveien**; i den tiden forhåndsberegner alle noder i bakgrunnen og bytter samme dag. Under et pågående event endres ingenting.",
      "En oppføring som er beregnet med en annen analyse, teller ikke lenger i felles rangeringer når overgangsperioden er over.",
    ],
    p2: "Slik kan ingen lage rekorder med en *rausere* gjenkjenning — heller ikke ved et uhell.",
  },
  nodes: {
    h: "Noder hos ulike operatører",
    p: "En **node** er en komplett pumpfoil-server: database, analyse, kontoer, topplister. Hver operatør — et forbund, en klubb, en apptilbyder — driver sin egen.",
    li: [
      "Hver foiler har **nøyaktig én hjemmenode**. Der kommer opptakene inn, der blir de analysert, og der blir rådataene liggende. **Rå GPS-data og akselerasjonsverdier forlater aldri hjemmenoden.**",
      "Hvilke servere som hører til nettverket, står i en **signert serverliste**. Den er bare gyldig med signaturer fra 2 av 3 rotnøkler, som oppbevares offline hos separate forvaltere. En server som leverer tull, blir fjernet via sperrelisten — i sin helhet.",
      "Hver operatør er selv ansvarlig for sine foilere, også etter GDPR (personvernforordningen). Det finnes ingen sentral database og ingen felles konto-backend.",
    ],
  },
  rest: {
    h: "Tilkobling via REST: appen blir, noden regner",
    p: "Ikke alle tilbydere vil ha sitt eget webgrensesnitt. En treningsapp har sine foilere, sitt design, sin klokkeintegrasjon — og skal likevel kunne være med. Til det finnes nodens **REST-grensesnitt**:",
    li: [
      "Appen sender opptaket (FIT, GPX eller TCX) til **sin egen node**.",
      "Noden **analyserer det** — med samme gjenkjenning som alle andre noder — og sender tilbake turer, distanser, pump og sprinter.",
      "Hvis foileren har samtykket, **overfører noden** resultatene til nettverket: signert, etter personverninnstillingene til foileren og med slettemerker når noe blir slettet.",
    ],
    p2: "Appen trenger altså verken å bygge analysen på nytt eller å snakke nettverksprotokollen. Den forblir det den er; analysen og nettverket tar noden seg av. En node kan til og med kjøre **headless** for dette — helt uten offentlig nettside, bare med grensesnittet.",
  },
  consent: {
    h: "Ingenting uten samtykke",
    p: "Bare det foileren uttrykkelig frigir, går ut i nettverket. Standarden er: **ikke delta**.",
    li: [
      "**Nivå 1:** nøkkeltall per økt til de verdensomspennende topplistene og Performance Board.",
      "**Nivå 2:** i tillegg turer, spor og bilder, synlige på partnerservere.",
      "Sted, nøyaktig starttid og puls kan slås av hver for seg (puls er av fra start). For foilere under 16 går ingenting ut.",
      "En tilbaketrekking virker umiddelbart: signerte slettemerker henter dataene tilbake fra alle servere.",
    ],
  },
  next: {
    h: "Hva som kommer",
    p: "I de neste delene: hvordan serverne stoler på hverandre (signaturer, serverliste, rotnøkler), hvordan data sendes videre gjennom noder som ikke er direkte partnere, og hvordan en reserveserver trer inn når en node faller ut.",
  },
  bild: {
    betreiber: "Operatør {x}", weitere: "flere operatører", app: "App {x}", rest: "REST-API", knoten: "Node {x}",
    direkt: "Web · apper · klokker", auswertung: "pumpfoil.org-analyse",
    legende: ["Rådata blir hos operatøren — bare resultater deles.", "Hver node kjører den samme analysen.", "Analyseoppdateringer er versjonert og rulles ut på forhånd til faste datoer."],
    cap: "Hver operatør driver sin egen node, og hver node kjører den samme pumpfoil.org-analysen. Apper kobler seg til via REST-API-et, noden analyserer og snakker med nettverket. Hos pumpfoil.org er det ingen app imellom: web, apper og klokker snakker direkte med noden.",
  },
  alt: {
    dream: "Drømmen vår: alle plattformer, én toppliste. Pumpfoiling blir desentralisert.",
    email: "Med én setning: som e-post, bare for pumpfoiling. Ulike tilbydere, ett nettverk.",
    anyApp: "Felles topplister: kjør med hvilken som helst app, kom på listen sammen. Foilere fra ulike plattformer i én rangering.",
    nothingChanges: "Ingenting endres så lenge du ikke sier ja. Kontoen din, appene dine og øktene dine blir der de er.",
    oneTick: "Ditt valg, nivå 1: én hake, og du er på listen — samtykkedialogen med nivå 1 og nivå 2.",
    gdpr: "Dine data: GDPR er vanskelig, vi gjør det enkelt for deg. Ingenting deles uten ditt ja.",
  },
};
export default t;
