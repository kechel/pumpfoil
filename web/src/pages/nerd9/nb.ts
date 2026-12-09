import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: to Garmin-lisenser, hva som går inn i nettverket og hva som aldri gjør det";

const t: N9 = {
  back: "← Del 8: Tillit uten sentrum",
  h1: "Del 9: Legal stuff",
  subtitle: "To Garmin-lisenser, to regelsett — hva som kan gå inn i nettverket, hva som aldri gjør det, og hvorfor det finnes en bryter",
  intro:
    "Garmin-klokker når pumpfoil.org på to måter. Vår egen **Connect IQ-app** tar opp på klokka og laster opp direkte til oss via telefonen. Eller en foiler kobler til **Garmin Connect**, og Garmin sender oss aktivitetsfilen fra den samme turen. Teknisk er det samme tur — juridisk er det to ulike veier, hver under sin egen Garmin-lisens. Siden del 7 kan resultatene fra en tur reise til andre servere i nettverket. Denne delen forklarer hva det betyr for Garmin-data.",
  wege: {
    h: "To veier, to lisenser",
    p: "Begge lisensene krever en personvernerklæring, samtykke og sletting på forespørsel. Forskjellen ligger i hva de sier om å gi data videre.",
    ciq: {
      titel: "Tatt opp med vår Connect IQ-app", tag: "deltar", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "En personvernerklæring som sier hva vi samler inn, oppbevarer og **gir videre** (avsnitt I.a).",
        "Posisjon bare etter opt-in (I.c); data bare med foilerens **uttrykkelige forhåndssamtykke** og bare til det formålet (I.d).",
        "Ingenting beholdes etter tilbaketrekking eller en sletteforespørsel (I.d ii).",
      ],
    },
    gc: {
      titel: "Levert av Garmin Connect", tag: "satt på vent", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Data fra API-et bare for å formatere, vise og bruke dem **i vår egen applikasjon** (4.1).",
        "Ingen grensesnitt som gir dataene videre til **tredjepartsplattformer** uten skriftlig godkjenning fra Garmin (5.2 o) — servere hos andre operatører er slike plattformer.",
        "Uansett hvor dataene vises eller gis videre, forblir kilden synlig: **Garmin [enhetsmodell]** (6.4).",
      ],
    },
    frage:
      "Én setning i Connect IQ-lisensen er åpen for tolkning: den forbyr å selge, leie ut eller overføre data om en brukers aktiviteter som vi **mottar fra Garmin** (I.d iii). Vi leser det som data Garmin leverer — ikke det vår egen app tar opp på klokka, som den samme lisensen kaller data sendt til oss og ikke til Garmin. Vi ber Garmin bekrefte dette.",
  },
  daten: {
    h: "Hva som går inn i nettverket — og hva som aldri gjør det",
    p: "Per økt, og bare med foilerens opt-in (del 7). Akselerometerdata og de rå opptakene forlater aldri hjemmeserveren på nivå 1 eller 2.",
    zeilen: [
      { stufe: "Nivå 1", wer: "alle partnerservere", was: "Visningsnavn, land, profilbilde · starttid (eller bare hele timen) · sport, utstyr, stedsnavn hvis tillatt, enhet · tall fra vår egen analyse: runs, distanse og tid på foilen, toppfart, beste run, pumps, flygende spurter · et bilde av turens form uten kart, koordinater eller tider" },
      { stufe: "Nivå 2", wer: "servere foileren velger", was: "Runsene én og én · sporet tynnet ut til høyst 600 posisjoner (hver run høyst 400, med fart), flyttet langt bort hvis stedet er skjult · puls per punkt bare med egen tillatelse" },
      { stufe: "Aldri", wer: "", was: "Akselerometer og andre rå sensordata · den originale FIT-filen · GPS-opptaket i full oppløsning · noe som helst til reklame, datasalg eller KI-trening" },
    ],
    p2: "Den nøyaktige feltlisten, med koden som håndhever den, er offentlig: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Til Garmin har bestemt seg",
    li: [
      "Aktiviteter fra **Garmin Connect** blir på pumpfoil.org (og på vår egen reserveserver, samme operatør). De går ikke til servere hos andre operatører.",
      "Har **vår egen app** også tatt opp den samme turen, får nettverket i stedet resultatene fra det opptaket — beregnet og holdt oppdatert ved siden av Garmin-versjonen.",
      "**Lokale lister og rekorder** på pumpfoil.org bruker det beste opptaket, som før.",
      "Det **nettverksomfattende Performance Board** og **globale events** bruker bare versjonen som kan deles — slik at alle servere viser de samme tallene.",
      "**FIT-filer du laster opp selv** er dine egne filer: de deltar som alle andre opptak.",
    ],
  },
  umschalter: {
    h: "Bryteren i øktdetaljene",
    p: "Finnes en tur i begge versjoner og de er forskjellige, viser øktsiden **Datakilde: Garmin Connect / Pumpfoil-app**. Her teller det beste opptaket; nettverket teller app-opptaket. Bryteren viser begge, så ingen lurer på hvorfor tallene et annet sted er litt annerledes.",
    beispiel: "Eksempel fra desember 2026: Garmin-fil 14 runs, app-opptak 13 runs — samme tur, samme foiler.",
  },
  garmin: {
    h: "Hva vi spør Garmin om",
    p: "Vi ber Garmin skriftlig om to ting: godkjenning til å ta med aktiviteter fra Garmin Connect i utvekslingen, med foilerens samtykke, kildeangivelse og sletting i hele nettverket — og bekreftelse på at opptak fra vår egen app er våre å dele med samtykke. Når svaret kommer, endrer én enkelt bryter på serveren reglene; ingen app-oppdatering trengs.",
  },
  hinweis: "Ikke juridisk rådgivning — slik leser vi avtalene. Hver klausul er sitert med avsnittsnummer i [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin-klokke", app: "Pumpfoil-app", appUnter: "Connect IQ · laster opp direkte", gc: "Garmin Connect",
    gcUnter: "aktivitetsfil fra Garmin", server: "pumpfoil.org", netz: "Nettverk", teilt: "delt med samtykke",
    bleibt: "blir til Garmin bestemmer seg", eigene: "tok appen også opp: den versjonen",
    cap: "Den samme turen kan nå pumpfoil.org på to måter. Opptak fra vår Connect IQ-app deltar i nettverket med foilerens samtykke. Aktiviteter fra Garmin Connect blir på pumpfoil.org til Garmin har bestemt seg — har appen vår tatt opp den samme turen, får nettverket den versjonen i stedet.",
  },
};
export default t;
