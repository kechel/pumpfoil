import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "Federationen";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "Federationen: många servrar, en analys — hur en plattform blir ett nätverk";
const t: N7 = {
  back: "← Del 6: Pumps och glid",
  h1: "Del 7: Federationen",
  subtitle: "Många servrar, en analys — hur en plattform blir ett nätverk",
  intro:
    "Hittills har allt gått genom en enda server: pumpfoil.org. Det är bekvämt, men det finns en hake: server, nycklar och data hänger alla på ett ställe. Faller det bort, står allt still. Och en klubb eller en annan app som vill vara med måste skicka sina åkare till oss. **Pumpfoil Federation** vänder på det: pumpfoil.org är inte längre *den* plattformen, utan den **första noden** i ett nätverk av många.",
  why: {
    h: "Vad det handlar om",
    p: "Ett mål står över allt annat: **en gemensam topplista vars siffror verkligen går att jämföra** — oavsett vilken server någon åker på, vilken klocka de använder eller vilken app de spelar in med. Därtill kommer:",
    li: [
      "**Ingen enskild felpunkt.** Om en server går ner förlorar gemenskapen en nod, inte nätverket.",
      "**Datasuveränitet.** En klubbs eller leverantörs data ligger på dess egen server, inte hos oss.",
      "**Öppen kod.** Allt finns på GitHub under AGPL. Varje nod kör exakt den här koden, och ändringar måste publiceras — kodbasen förblir en.",
    ],
  },
  algo: {
    h: "Samma analys för alla",
    p: "En rankning är bara rättvis om varje åk upptäcks och mäts på samma sätt. Därför **räknar varje nod med exakt samma algoritm** — åkupptäckt, pump- och glidupptäckt och sprintar från del 2 till 6.",
    li: [
      "Över analysens källkod, modeller och tabeller beräknas ett **fingeravtryck**. Varje nod rapporterar sitt fingeravtryck, och varje post i nätverket bär det med sig.",
      "Vilken version som gäller står i en **signerad lista**. En ny version aviseras **7 dagar i förväg**; under den tiden förberäknar alla noder i bakgrunden och byter samma dag. Under ett pågående event ändras ingenting.",
      "En post som beräknats med en annan analys räknas inte längre i gemensamma rankningar när övergångsperioden är över.",
    ],
    p2: "Så ingen kan skapa rekord med en *generösare* upptäckt — inte ens av misstag.",
  },
  nodes: {
    h: "Noder hos olika operatörer",
    p: "En **nod** är en komplett pumpfoil-server: databas, analys, konton, topplistor. Varje operatör — ett förbund, en klubb, en appleverantör — driver sin egen.",
    li: [
      "Varje åkare har **exakt en hemnod**. Där hamnar inspelningarna, där analyseras de och där stannar rådatan. **Rå GPS-data och accelerationsvärden lämnar aldrig hemnoden.**",
      "Vilka servrar som hör till nätverket står i en **signerad serverlista**. Den gäller bara med signaturer från 2 av 3 rotnycklar, som förvaras offline hos åtskilda förvaltare. En server som levererar strunt kastas ut via blockeringslistan — i sin helhet.",
      "Varje operatör ansvarar själv för sina åkare, även enligt GDPR (dataskyddsförordningen). Det finns ingen central databas och ingen gemensam kontobackend.",
    ],
  },
  rest: {
    h: "Anslutning via REST: appen stannar, noden räknar",
    p: "Inte alla leverantörer vill ha ett eget webbgränssnitt. En träningsapp har sina åkare, sin design, sin klockintegration — och ska ändå kunna vara med. Det är vad nodens **REST-gränssnitt** är till för:",
    li: [
      "Appen skickar inspelningen (FIT, GPX eller TCX) till **sin egen nod**.",
      "Noden **analyserar den** — med samma upptäckt som alla andra noder — och returnerar åk, sträckor, pumps och sprintar.",
      "Har åkaren samtyckt **överför noden** resultaten till nätverket: signerat, enligt åkarens integritetsinställningar och med raderingsmarkörer när något raderas.",
    ],
    p2: "Appen behöver alltså varken bygga om analysen eller tala nätverksprotokollet. Den förblir vad den är; analys och nätverk sköter noden. En nod kan för detta även köras **headless** — helt utan offentlig webbplats, bara med gränssnittet.",
  },
  consent: {
    h: "Ingenting utan samtycke",
    p: "Bara det som åkaren uttryckligen släpper går ut i nätverket. Standard är: **delta inte**.",
    li: [
      "**Nivå 1:** nyckeltal per pass för de globala topplistorna och Performance Board.",
      "**Nivå 2:** dessutom åk, spår och foton, synliga på partnerservrar.",
      "Plats, exakt starttid och puls kan stängas av var för sig (puls är avstängd från början). För åkare under 16 går ingenting ut.",
      "Ett återkallande gäller direkt: signerade raderingsmarkörer hämtar tillbaka datan från alla servrar.",
    ],
  },
  next: {
    h: "Vad som kommer härnäst",
    p: "I nästa delar: hur servrarna litar på varandra (signaturer, serverlista, rotnycklar), hur data skickas vidare genom noder som inte är direkta partner, och hur en reservserver kliver in när en nod faller bort.",
  },
  bild: {
    betreiber: "Operatör {x}", weitere: "fler operatörer", app: "App {x}", rest: "REST-API", knoten: "Nod {x}",
    direkt: "Webb · appar · klockor", auswertung: "pumpfoil.org-analys",
    legende: ["Rådata stannar hos operatören — bara resultat delas.", "Varje nod kör samma analys.", "Analysuppdateringar är versionerade och rullas ut i förväg till fasta brytdatum."],
    cap: "Varje operatör driver sin egen nod, och varje nod kör samma pumpfoil.org-analys. Appar ansluter via REST-API:et, noden analyserar och pratar med nätverket. Hos pumpfoil.org finns ingen app emellan: webb, appar och klockor pratar direkt med noden.",
  },
  alt: {
    dream: "Vår dröm: alla plattformar, en topplista. Pumpfoiling blir decentraliserat.",
    email: "I en mening: som e-post, fast för pumpfoiling. Olika leverantörer, ett nätverk.",
    anyApp: "Gemensamma topplistor: åk med vilken app som helst, ranka tillsammans. Åkare från olika plattformar i en rankning.",
    nothingChanges: "Ingenting ändras förrän du säger ja. Ditt konto, dina appar, dina pass stannar där de är.",
    oneTick: "Ditt val, nivå 1: en bock och du är på listan — samtyckesdialogen med nivå 1 och nivå 2.",
    gdpr: "Dina data: GDPR är svårt, vi gör det enkelt för dig. Ingenting delas utan ditt ja.",
  },
};
export default t;
