import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "De Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "De Federation: veel servers, één analyse — hoe een platform een netwerk wordt";

const t: N7 = {
  back: "← Deel 6: Pumps en glijden",
  h1: "Deel 7: De Federation",
  subtitle: "Veel servers, één analyse — hoe een platform een netwerk wordt",
  intro:
    "Tot nu toe liep alles via één enkele server: pumpfoil.org. Dat is handig, maar er zit een addertje onder het gras: server, sleutels en data hangen allemaal aan één plek. Valt die uit, dan ligt alles stil. En een club of een andere app die mee wil doen, moet zijn riders naar ons sturen. De **Pumpfoil Federation** draait dat om: pumpfoil.org is niet langer *het* platform, maar de **eerste node** in een netwerk van vele.",
  why: {
    h: "Waar het om gaat",
    p: "Eén doel staat voorop: **een gedeelde ranglijst waarvan de cijfers echt vergelijkbaar zijn** — ongeacht op welke server iemand rijdt, met welk horloge of via welke app. Daarnaast:",
    li: [
      "**Geen single point of failure.** Valt een server uit, dan verliest de community één node, niet het netwerk.",
      "**Datasoevereiniteit.** De data van een club of aanbieder staat op diens eigen server, niet bij ons.",
      "**Open code.** Alles staat onder de AGPL op GitHub. Elke node draait precies deze code, en wijzigingen moeten worden gepubliceerd — de codebasis blijft één geheel.",
    ],
  },
  algo: {
    h: "Dezelfde analyse voor iedereen",
    p: "Een ranglijst is alleen eerlijk als elke run op dezelfde manier wordt herkend en gemeten. Daarom **rekent elke node met precies hetzelfde algoritme** — de rundetectie, de pump- en glijdetectie en de sprints uit deel 2 tot en met 6.",
    li: [
      "Over de broncode, modellen en tabellen van de analyse wordt een **vingerafdruk** berekend. Elke node meldt zijn vingerafdruk, en elke vermelding in het netwerk draagt hem mee.",
      "Welke versie geldt, staat in een **ondertekende lijst**. Een nieuwe versie wordt **7 dagen vooraf** aangekondigd; in die tijd rekenen alle nodes op de achtergrond vooruit en schakelen ze op dezelfde dag om. Tijdens een lopend event verandert er niets.",
      "Een vermelding die met een andere analyse is berekend, telt na de overgangsperiode niet meer mee in gedeelde klassementen.",
    ],
    p2: "Zo kan niemand records neerzetten met een *ruimhartigere* detectie — ook niet per ongeluk.",
  },
  nodes: {
    h: "Nodes bij verschillende beheerders",
    p: "Een **node** is een volledige pumpfoilserver: database, analyse, accounts, ranglijsten. Elke beheerder — een bond, een club, een app-aanbieder — draait zijn eigen node.",
    li: [
      "Elke rider heeft **precies één thuisnode**. Daar komen zijn opnames binnen, daar worden ze geanalyseerd en daar blijft de ruwe data. **Ruwe GPS-data en versnellingswaarden verlaten de thuisnode nooit.**",
      "Welke servers bij het netwerk horen, staat in een **ondertekende serverlijst**. Die is alleen geldig met handtekeningen van 2 van de 3 rootsleutels, die offline bij aparte bewaarders liggen. Een server die onzin levert, gaat via de blokkeerlijst eruit — in zijn geheel.",
      "Elke beheerder is zelf verantwoordelijk voor zijn riders, ook onder de AVG. Er is geen centrale database en geen gedeelde account-backend.",
    ],
  },
  rest: {
    h: "Aansluiten via REST: de app blijft, de node rekent",
    p: "Niet elke aanbieder wil een eigen webinterface. Een trainingsapp heeft zijn riders, zijn design, zijn horloge-integratie — en moet toch mee kunnen doen. Daarvoor is er de **REST-interface** van de node:",
    li: [
      "De app stuurt de opname (FIT, GPX of TCX) naar **zijn eigen node**.",
      "De node **analyseert hem** — met dezelfde detectie als elke andere node — en geeft runs, afstanden, pumps en sprints terug.",
      "Als de rider toestemming heeft gegeven, **draagt de node** de resultaten over aan het netwerk: ondertekend, volgens zijn privacy-instellingen en met verwijdermarkeringen als hij iets verwijdert.",
    ],
    p2: "De app hoeft de analyse dus niet na te bouwen en ook het netwerkprotocol niet te spreken. Hij blijft wat hij is; analyse en netwerk neemt de node voor zijn rekening. Een node kan daarvoor zelfs **headless** draaien — zonder openbare website, alleen met de interface.",
  },
  consent: {
    h: "Niets zonder toestemming",
    p: "Naar het netwerk gaat alleen wat de rider uitdrukkelijk vrijgeeft. De standaard is: **niet meedoen**.",
    li: [
      "**Niveau 1:** kengetallen per sessie voor de wereldwijde ranglijsten en het Performance Board.",
      "**Niveau 2:** daarnaast runs, track en foto’s, zichtbaar op partnerservers.",
      "Locatie, exacte starttijd en hartslag zijn afzonderlijk uit te zetten (hartslag staat vanaf het begin uit). Voor riders onder de 16 gaat er niets naar buiten.",
      "Intrekken werkt meteen: ondertekende verwijdermarkeringen halen de data van alle servers terug.",
    ],
  },
  next: {
    h: "Hoe het verdergaat",
    p: "In de volgende delen: hoe de servers elkaar vertrouwen (handtekeningen, serverlijst, rootsleutels), hoe data wordt doorgegeven via nodes die geen directe partners zijn, en hoe een reserveserver inspringt als een node uitvalt.",
  },
  bild: {
    betreiber: "Beheerder {x}", weitere: "meer beheerders", app: "App {x}", rest: "REST-API", knoten: "Node {x}",
    direkt: "Web · apps · horloges", auswertung: "pumpfoil.org-analyse",
    legende: ["Ruwe data blijft bij de beheerder — alleen resultaten worden gedeeld.", "Elke node rekent met dezelfde analyse.", "Updates van de analyse hebben een versie en worden vooraf op vaste data uitgerold."],
    cap: "Elke beheerder draait zijn eigen node, en elke node rekent met dezelfde pumpfoil.org-analyse. Apps sluiten aan via de REST-API, de node analyseert en praat met het netwerk. Bij pumpfoil.org zit er geen app tussen: web, apps en horloges praten rechtstreeks met de node.",
  },
  alt: {
    dream: "Onze droom: alle platforms, één ranglijst. Pumpfoilen wordt decentraal.",
    email: "In één zin: zoals e-mail, maar dan voor pumpfoilen. Verschillende aanbieders, één netwerk.",
    anyApp: "Gedeelde ranglijsten: rijd met elke app, samen in het klassement. Riders van verschillende platforms in één ranglijst.",
    nothingChanges: "Er verandert niets zolang jij geen ja zegt. Je account, je apps, je sessies blijven waar ze zijn.",
    oneTick: "Jouw keuze, niveau 1: één vinkje en je staat op de lijst — het toestemmingsvenster met niveau 1 en niveau 2.",
    gdpr: "Jouw data: de AVG is lastig, wij maken het je makkelijk. Niets wordt gedeeld zonder jouw ja.",
  },
};
export default t;
