import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: två Garmin-licenser, vad som går ut i nätverket och vad som aldrig gör det";
const t: N9 = {
  back: "← Del 8: Tillit utan centrum",
  h1: "Del 9: Legal stuff",
  subtitle: "Två Garmin-licenser, två regelverk — vad som får gå ut i nätverket, vad som aldrig gör det, och varför det finns en omkopplare",
  intro:
    "Garmin-klockor når pumpfoil.org på två sätt. Vår egen **Connect IQ-app** spelar in på klockan och laddar upp direkt till oss via telefonen. Eller så kopplar en åkare **Garmin Connect**, och Garmin skickar oss aktivitetsfilen för samma tur. Tekniskt är det samma tur — juridiskt är det två olika vägar, var och en under sin egen Garmin-licens. Sedan del 7 kan resultaten av en tur resa till andra servrar i nätverket. Den här delen förklarar vad det betyder för Garmin-data.",
  wege: {
    h: "Två vägar, två licenser",
    p: "Båda licenserna kräver en integritetspolicy, samtycke och radering på begäran. Skillnaden ligger i vad de säger om att lämna data vidare.",
    ciq: {
      titel: "Inspelat med vår Connect IQ-app", tag: "deltar", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "En integritetspolicy som anger vad vi samlar in, sparar och **lämnar vidare** (avsnitt I.a).",
        "Position bara efter opt-in (I.c); data bara med åkarens **uttryckliga förhandssamtycke** och bara för det ändamålet (I.d).",
        "Ingenting sparas efter återkallelse eller en begäran om radering (I.d ii).",
      ],
    },
    gc: {
      titel: "Levererat av Garmin Connect", tag: "vilande", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Data från API:et bara för att formatera, visa och använda dem **i vår egen applikation** (4.1).",
        "Inget gränssnitt som lämnar data till **tredjepartsplattformar** utan Garmins skriftliga godkännande (5.2 o) — servrar hos andra operatörer är sådana plattformar.",
        "Var än data visas eller lämnas vidare förblir källan synlig: **Garmin [enhetsmodell]** (6.4).",
      ],
    },
    frage:
      "En mening i Connect IQ-licensen kan tolkas på olika sätt: den förbjuder att sälja, hyra ut eller överföra data om en användares aktiviteter som vi **får från Garmin** (I.d iii). Vi läser det som data som Garmin levererar — inte det som vår egen app spelar in på klockan, vilket samma licens kallar data som skickas till oss och inte till Garmin. Vi ber Garmin bekräfta detta.",
  },
  daten: {
    h: "Vad som går ut i nätverket — och vad som aldrig gör det",
    p: "Per pass, och bara med åkarens opt-in (del 7). Accelerometerdata och råinspelningarna lämnar aldrig hemservern på nivå 1 eller 2.",
    zeilen: [
      { stufe: "Nivå 1", wer: "alla partnerservrar", was: "Visningsnamn, land, profilbild · starttid (eller bara hela timmen) · sport, utrustning, platsnamn om det är tillåtet, enhet · siffror från vår egen analys: åk, sträcka och tid på foilen, toppfart, bästa åk, pumpar, flygande sprinter · en bild av turens form utan karta, koordinater eller tider" },
      { stufe: "Nivå 2", wer: "servrar som åkaren väljer", was: "Åken ett och ett · spåret glesat till högst 600 positioner (varje åk högst 400, med fart), förflyttat långt bort om platsen är dold · puls per punkt bara med ett separat tillstånd" },
      { stufe: "Aldrig", wer: "", was: "Accelerometerdata och andra råa sensordata · den ursprungliga FIT-filen · GPS-inspelningen i full upplösning · något för reklam, dataförsäljning eller AI-träning" },
    ],
    p2: "Den exakta fältlistan, med koden som upprätthåller den, är offentlig: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Tills Garmin har bestämt sig",
    li: [
      "Aktiviteter från **Garmin Connect** stannar på pumpfoil.org (och på vår egen reservserver, samma operatör). De går inte till servrar hos andra operatörer.",
      "Om **vår egen app** också spelade in samma tur får nätverket i stället resultaten av den inspelningen — beräknade och hållna aktuella bredvid Garmin-versionen.",
      "**Lokala topplistor och rekord** på pumpfoil.org använder som tidigare den bättre inspelningen.",
      "Den **nätverksövergripande performance-tavlan** och **globala event** använder bara den version som får delas — så att varje server visar samma siffror.",
      "**FIT-filer som du laddar upp själv** är dina egna filer: de deltar som vilken annan inspelning som helst.",
    ],
  },
  umschalter: {
    h: "Omkopplaren i passdetaljerna",
    p: "Om en tur finns i båda versionerna och de skiljer sig åt visar passidan **Datakälla: Garmin Connect / Pumpfoil-appen**. Här räknas den bättre inspelningen; i nätverket räknas appens inspelning. Omkopplaren visar båda, så att ingen undrar varför siffrorna är lite annorlunda på andra ställen.",
    beispiel: "Exempel från december 2026: Garmin-filen 14 åk, appens inspelning 13 åk — samma tur, samma åkare.",
  },
  garmin: {
    h: "Vad vi frågar Garmin",
    p: "Vi ber Garmin skriftligen om två saker: godkännande att ta med aktiviteter från Garmin Connect i utbytet, med åkarens samtycke, källangivelse och radering i hela nätverket — och en bekräftelse på att inspelningar från vår egen app får delas med samtycke. När svaret kommer ändrar en enda omkopplare på servern reglerna; ingen appuppdatering behövs.",
  },
  hinweis: "Ingen juridisk rådgivning — så här läser vi avtalen. Varje klausul citeras med sitt avsnittsnummer i [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin-klocka", app: "Pumpfoil-appen", appUnter: "Connect IQ · laddar upp direkt", gc: "Garmin Connect",
    gcUnter: "aktivitetsfil från Garmin", server: "pumpfoil.org", netz: "Nätverk", teilt: "delas med samtycke",
    bleibt: "stannar tills Garmin bestämmer", eigene: "om appen också spelade in: den versionen",
    cap: "Samma tur kan nå pumpfoil.org på två sätt. Inspelningar från vår Connect IQ-app deltar i nätverket med åkarens samtycke. Aktiviteter från Garmin Connect stannar på pumpfoil.org tills Garmin har bestämt sig — om vår app spelade in samma tur får nätverket den versionen i stället.",
  },
};
export default t;
