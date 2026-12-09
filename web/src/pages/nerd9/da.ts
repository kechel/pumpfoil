import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: to Garmin-licenser, hvad der går ud i netværket, og hvad der aldrig gør";
const t: N9 = {
  back: "← Del 8: Tillid uden centrum",
  h1: "Del 9: Legal stuff",
  subtitle: "To Garmin-licenser, to regelsæt — hvad der må gå ud i netværket, hvad der aldrig gør, og hvorfor der er en omskifter",
  intro:
    "Garmin-ure når pumpfoil.org ad to veje. Vores egen **Connect IQ-app** optager på uret og uploader direkte til os via telefonen. Eller en rytter forbinder **Garmin Connect**, og Garmin sender os aktivitetsfilen fra den samme session. Teknisk er det den samme session — juridisk er det to forskellige veje, hver under sin egen Garmin-licens. Siden del 7 kan resultaterne af en session rejse til andre servere i netværket. Denne del forklarer, hvad det betyder for Garmin-data.",
  wege: {
    h: "To veje, to licenser",
    p: "Begge licenser kræver en privatlivspolitik, samtykke og sletning på anmodning. Forskellen ligger i, hvad de siger om at give data videre.",
    ciq: {
      titel: "Optaget med vores Connect IQ-app", tag: "deltager", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "En privatlivspolitik, der nævner, hvad vi indsamler, gemmer og **giver videre** (afsnit I.a).",
        "Position kun efter opt-in (I.c); data kun med rytterens **udtrykkelige forudgående samtykke** og kun til det formål (I.d).",
        "Intet gemmes efter tilbagetrækning eller en anmodning om sletning (I.d ii).",
      ],
    },
    gc: {
      titel: "Leveret af Garmin Connect", tag: "sat i bero", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Data fra API’et kun til at formatere, vise og bruge dem **i vores egen applikation** (4.1).",
        "Ingen grænseflade, der giver data videre til **tredjepartsplatforme** uden Garmins skriftlige godkendelse (5.2 o) — servere hos andre operatører er sådanne platforme.",
        "Hvor end data vises eller gives videre, forbliver kilden synlig: **Garmin [enhedsmodel]** (6.4).",
      ],
    },
    frage:
      "Én sætning i Connect IQ-licensen kan fortolkes: den forbyder at sælge, udleje eller overføre data om en brugers aktiviteter, som vi **modtager fra Garmin** (I.d iii). Vi læser det som data, Garmin leverer — ikke det, vores egen app optager på uret, som samme licens kalder data sendt til os og ikke til Garmin. Vi beder Garmin bekræfte dette.",
  },
  daten: {
    h: "Hvad der går ud i netværket — og hvad der aldrig gør",
    p: "Pr. session og kun med rytterens opt-in (del 7). Accelerometerdata og de rå optagelser forlader aldrig hjemserveren på niveau 1 eller 2.",
    zeilen: [
      { stufe: "Niveau 1", wer: "alle partnerservere", was: "Visningsnavn, land, profilbillede · starttid (eller kun den hele time) · sportsgren, udstyr, stednavn hvis tilladt, enhed · tal fra vores egen analyse: ture, distance og tid på foilen, topfart, bedste tur, pumps, flyvende sprints · et billede af sessionens form uden kort, koordinater eller tidspunkter" },
      { stufe: "Niveau 2", wer: "servere, som rytteren vælger", was: "Turene én for én · sporet udtyndet til højst 600 positioner (hver tur højst 400, med fart), flyttet langt væk hvis stedet er skjult · puls pr. punkt kun med en separat tilladelse" },
      { stufe: "Aldrig", wer: "", was: "Accelerometerdata og andre rå sensordata · den originale FIT-fil · GPS-optagelsen i fuld opløsning · noget som helst til reklame, datasalg eller AI-træning" },
    ],
    p2: "Den præcise liste over felter, med koden der håndhæver den, er offentlig: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Indtil Garmin har besluttet sig",
    li: [
      "Aktiviteter fra **Garmin Connect** bliver på pumpfoil.org (og på vores egen reserveserver, samme operatør). De går ikke til servere hos andre operatører.",
      "Har **vores egen app** også optaget den samme session, får netværket i stedet resultaterne af den optagelse — beregnet og holdt opdateret ved siden af Garmin-versionen.",
      "**Lokale ranglister og rekorder** på pumpfoil.org bruger som hidtil den bedste optagelse.",
      "Den **netværksdækkende performance-tavle** og **globale events** bruger kun den version, der må deles — så hver server viser de samme tal.",
      "**FIT-filer, du selv uploader**, er dine egne filer: de deltager som enhver anden optagelse.",
    ],
  },
  umschalter: {
    h: "Omskifteren i sessionsdetaljerne",
    p: "Findes en session i begge versioner, og er de forskellige, viser sessionssiden **Datakilde: Garmin Connect / Pumpfoil-appen**. Her tæller den bedste optagelse; i netværket tæller appens optagelse. Omskifteren viser begge, så ingen undrer sig over, hvorfor tallene andre steder er lidt anderledes.",
    beispiel: "Eksempel fra december 2026: Garmin-filen 14 ture, appens optagelse 13 ture — samme session, samme rytter.",
  },
  garmin: {
    h: "Hvad vi spørger Garmin om",
    p: "Vi beder Garmin skriftligt om to ting: godkendelse til at tage aktiviteter fra Garmin Connect med i udvekslingen, med rytterens samtykke, kildeangivelse og sletning i hele netværket — og en bekræftelse på, at optagelser fra vores egen app må deles med samtykke. Når svaret kommer, ændrer en enkelt omskifter på serveren reglerne; der kræves ingen app-opdatering.",
  },
  hinweis: "Ikke juridisk rådgivning — sådan læser vi kontrakterne. Hver klausul er citeret med sit afsnitsnummer i [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin-ur", app: "Pumpfoil-appen", appUnter: "Connect IQ · uploader direkte", gc: "Garmin Connect",
    gcUnter: "aktivitetsfil fra Garmin", server: "pumpfoil.org", netz: "Netværk", teilt: "deles med samtykke",
    bleibt: "bliver, indtil Garmin beslutter", eigene: "har appen også optaget: den version",
    cap: "Den samme session kan nå pumpfoil.org ad to veje. Optagelser fra vores Connect IQ-app deltager i netværket med rytterens samtykke. Aktiviteter fra Garmin Connect bliver på pumpfoil.org, indtil Garmin har besluttet sig — har vores app optaget den samme session, får netværket i stedet den version.",
  },
};
export default t;
