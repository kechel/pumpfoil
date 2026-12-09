import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: twee Garmin-licenties, wat het netwerk in gaat en wat nooit";

const t: N9 = {
  back: "← Deel 8: Vertrouwen zonder centrum",
  h1: "Deel 9: Legal stuff",
  subtitle: "Twee Garmin-licenties, twee regelsets — wat het netwerk in mag, wat nooit, en waarom er een schakelaar is",
  intro:
    "Garmin-horloges bereiken pumpfoil.org op twee manieren. Onze eigen **Connect IQ-app** neemt op het horloge op en uploadt via de telefoon rechtstreeks naar ons. Of een rider koppelt **Garmin Connect**, en Garmin stuurt ons het activiteitsbestand van dezelfde rit. Technisch is het dezelfde rit — juridisch zijn het twee verschillende wegen, elk onder een eigen Garmin-licentie. Sinds deel 7 kunnen de resultaten van een rit naar andere servers van het netwerk reizen. Dit deel legt uit wat dat betekent voor Garmin-data.",
  wege: {
    h: "Twee wegen, twee licenties",
    p: "Beide licenties vragen om een privacyverklaring, toestemming en verwijdering op verzoek. Het verschil zit in wat ze zeggen over het doorgeven van data.",
    ciq: {
      titel: "Opgenomen met onze Connect IQ-app", tag: "doet mee", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Een privacyverklaring die noemt wat we verzamelen, bewaren en **doorgeven** (sectie I.a).",
        "Locatie alleen na opt-in (I.c); data alleen met **uitdrukkelijke voorafgaande toestemming** van de rider en alleen voor dat doel (I.d).",
        "Niets meer bewaren na intrekking of een verwijderverzoek (I.d ii).",
      ],
    },
    gc: {
      titel: "Geleverd door Garmin Connect", tag: "aangehouden", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Data uit de API alleen om ze **in onze eigen applicatie** op te maken, te tonen en te gebruiken (4.1).",
        "Geen interface die de data zonder schriftelijke goedkeuring van Garmin doorgeeft aan **platforms van derden** (5.2 o) — servers van andere beheerders zijn zulke platforms.",
        "Waar de data ook getoond of doorgegeven worden, de bron blijft zichtbaar: **Garmin [toestelmodel]** (6.4).",
      ],
    },
    frage:
      "Eén zin van de Connect IQ-licentie laat ruimte voor interpretatie: hij verbiedt data over de activiteiten van een gebruiker te verkopen, te verhuren of over te dragen die we **van Garmin ontvangen** (I.d iii). Wij lezen dat als data die Garmin levert — niet wat onze eigen app op het horloge opneemt; dezelfde licentie noemt dat data die aan ons wordt aangeleverd en niet aan Garmin. We vragen Garmin dit te bevestigen.",
  },
  daten: {
    h: "Wat het netwerk in gaat — en wat nooit",
    p: "Per sessie, en alleen met opt-in van de rider (deel 7). Versnellingsdata en de ruwe opnames verlaten op niveau 1 of 2 nooit de thuisserver.",
    zeilen: [
      { stufe: "Niveau 1", wer: "alle partnerservers", was: "Weergavenaam, land, profielfoto · starttijd (of alleen het hele uur) · sport, uitrusting, plaatsnaam indien toegestaan, toestel · cijfers uit onze eigen analyse: runs, afstand en tijd op de foil, topsnelheid, beste run, pumps, vliegende sprints · een beeld van de vorm van de rit zonder kaart, coördinaten of tijden" },
      { stufe: "Niveau 2", wer: "servers die de rider kiest", was: "De runs één voor één · het spoor uitgedund tot hoogstens 600 posities (elke run hoogstens 400, met snelheid), ver verschoven als de plaats verborgen is · hartslag per punt alleen met aparte toestemming" },
      { stufe: "Nooit", wer: "", was: "Versnellingsdata en andere ruwe sensordata · het originele FIT-bestand · de GPS-opname in volle resolutie · wat dan ook voor reclame, dataverkoop of AI-training" },
    ],
    p2: "De exacte lijst met velden, met de code die hem afdwingt, is openbaar: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Tot Garmin heeft beslist",
    li: [
      "Activiteiten uit **Garmin Connect** blijven op pumpfoil.org (en op onze eigen reserveserver, zelfde beheerder). Ze gaan niet naar servers van andere beheerders.",
      "Heeft **onze eigen app** dezelfde rit ook opgenomen, dan krijgt het netwerk in plaats daarvan de resultaten van die opname — naast de Garmin-versie berekend en actueel gehouden.",
      "**Lokale ranglijsten en records** op pumpfoil.org gebruiken zoals voorheen de betere opname.",
      "Het **netwerkbrede Performance Board** en **wereldwijde events** gebruiken alleen de versie die gedeeld mag worden — zodat elke server dezelfde cijfers toont.",
      "**FIT-bestanden die je zelf uploadt** zijn je eigen bestanden: ze doen mee zoals elke andere opname.",
    ],
  },
  umschalter: {
    h: "De schakelaar in de sessiedetails",
    p: "Bestaat een rit in beide versies en verschillen ze, dan toont de sessiepagina **Databron: Garmin Connect / Pumpfoil-app**. Hier telt de betere opname; het netwerk telt de app-opname. De schakelaar toont beide, zodat niemand zich afvraagt waarom de cijfers elders net iets anders zijn.",
    beispiel: "Voorbeeld uit december 2026: Garmin-bestand 14 runs, app-opname 13 runs — dezelfde rit, dezelfde rider.",
  },
  garmin: {
    h: "Wat we Garmin vragen",
    p: "We vragen Garmin schriftelijk om twee dingen: goedkeuring om activiteiten uit Garmin Connect op te nemen in de uitwisseling, met toestemming van de rider, bronvermelding en verwijdering in het hele netwerk — en bevestiging dat opnames van onze eigen app met toestemming gedeeld mogen worden. Komt het antwoord, dan verandert één schakelaar op de server de regels; een app-update is niet nodig.",
  },
  hinweis: "Geen juridisch advies — zo lezen wij de contracten. Elke clausule staat met sectienummer geciteerd in [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin-horloge", app: "Pumpfoil-app", appUnter: "Connect IQ · uploadt rechtstreeks", gc: "Garmin Connect",
    gcUnter: "activiteitsbestand van Garmin", server: "pumpfoil.org", netz: "Netwerk", teilt: "gedeeld met toestemming",
    bleibt: "blijft tot Garmin beslist", eigene: "heeft de app ook opgenomen: die versie",
    cap: "Dezelfde rit kan pumpfoil.org op twee manieren bereiken. Opnames van onze Connect IQ-app doen met toestemming van de rider mee in het netwerk. Activiteiten uit Garmin Connect blijven op pumpfoil.org tot Garmin heeft beslist — heeft onze app dezelfde rit opgenomen, dan krijgt het netwerk in plaats daarvan die versie.",
  },
};
export default t;
