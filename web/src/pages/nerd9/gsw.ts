import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: zwei Garmin-Lizänze, was is Netz gaht und was nie";
const t: N9 = {
  back: "← Teil 8: Vertroue ohni Zentrale",
  h1: "Teil 9: Legal stuff",
  subtitle: "Zwei Garmin-Lizänze, zwei Regelwerk — was is Netz dörf, was nie, und werum’s en Umschalter git",
  intro:
    "Garmin-Uhre chömed uf zwei Wäg uf pumpfoil.org. Euseri eiget **Connect-IQ-App** zeichnet uf de Uhr uf und ladt übers Handy diräkt zu eus ue. Oder en Fahrer verchnüpft **Garmin Connect**, und Garmin schickt eus d Aktivitätsdatei vo de gliiche Fahrt. Technisch isch’s di gliich Fahrt — rächtlich sind’s zwei Wäg mit je ere eigete Garmin-Lizänz. Sit Teil 7 chönd d Ergebnis vonere Fahrt zu andere Server im Netz reise. Da staht, was das für Garmin-Date bedüütet.",
  wege: {
    h: "Zwei Wäg, zwei Lizänze",
    p: "Beidi Lizänze verlanged e Dateschutzerchlärig, Zuestimmig und Lösche uf Wunsch. De Unterschiid liit i dem, was si zur Wiitergab säged.",
    ciq: {
      titel: "Ufgnoh mit eusere Connect-IQ-App", tag: "macht mit", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "E Dateschutzerchlärig, wo seit, was mir sammled, ufbewahred und **wiitergänd** (Abschnitt I.a).",
        "Standort nur nach Opt-in (I.c); Date nur mit **usdrücklicher vorheriger Zuestimmig** vom Fahrer und nur für dä Zwäck (I.d).",
        "Nach Widerruef oder Löschwunsch nüüt meh bhalte (I.d ii).",
      ],
    },
    gc: {
      titel: "Gliferet vo Garmin Connect", tag: "zrugggstellt", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Date us de Schnittstell nur, zum si **i eusere eigete Aawändig** ufzbereite, aazzeige und z nutze (4.1).",
        "Kei Schnittstell, wo d Date a **Plattforme vo Dritte** git, ohni schriftlichi Bewilligung vo Garmin (5.2 o) — Server vo andere Betriiber sind settigi Plattforme.",
        "Wo d Date zeigt oder wiitergäh wärded, blibt d Quälle sichtbar: **Garmin [Grät]** (6.4).",
      ],
    },
    frage:
      "En Satz vo de Connect-IQ-Lizänz laht Platz für Uslegig: Er verbüütet, Date über d Aktivitäte vomne Nutzer z verchaufe, z vermiete oder wiiterzgäh, wo mir **vo Garmin überchömed** (I.d iii). Mir läsed das als Date, wo Garmin liferet — nöd als das, was euseri eiget App uf de Uhr ufzeichnet; d Lizänz nennt das sälber Date, wo zu eus gönd und nöd zu Garmin. Das lönd mir eus vo Garmin bestätige.",
  },
  daten: {
    h: "Was is Netz gaht — und was nie",
    p: "Pro Session und nur mit Zuestimmig vom Fahrer (Teil 7). Beschlünigung und d Rohufnahme verlönd i de Stufe 1 und 2 nie de Heimatserver.",
    zeilen: [
      { stufe: "Stufe 1", wer: "alli Partner-Server", was: "Aazeigname, Land, Profilbild · Startziit (oder nur di voll Stund) · Sportart, Usrüstig, Ortsname wänn erlaubt, Grät · Zahle us eusere eigete Uswärtig: Läuf, Strecki und Ziit uf em Foil, Höchsttempo, beschte Lauf, Pumps, fliegendi Sprints · es Bild vo de Fahrtform ohni Charte, Koordinate und Ziite" },
      { stufe: "Stufe 2", wer: "Server, wo de Fahrer uswählt", was: "D Läuf einzeln · d Spur, usdünnt uf höchstens 600 Positione (pro Lauf höchstens 400, mit Tempo), wiit versetzt bi verstecktem Ort · Puls pro Punkt nur mit eigeter Erlaubnis" },
      { stufe: "Nie", wer: "", was: "Beschlünigung und anderi Sensor-Rohdate · d original FIT-Datei · d GPS-Ufzeichnig i voller Uflösig · irgendöppis für Wärbig, Dateverchauf oder KI-Training" },
    ],
    p2: "Di gnau Feldliste samt em Code, wo si durchsetzt, isch öffentlich: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Bis Garmin entschiede hät",
    li: [
      "Aktivitäte us **Garmin Connect** bliibed uf pumpfoil.org (und uf eusem eigete Ersatzserver, de gliich Betriiber). Si gönd nöd a Server vo andere Betriiber.",
      "Hät **euseri eiget App** di gliich Fahrt au ufzeichnet, überchunnt s Netz statt dem d Ergebnis vo dere Ufnahm — näbe de Garmin-Fassig grächnet und aktuell ghalte.",
      "**Lokali Bestelischte und Rekord** uf pumpfoil.org nämed wie bis jetzt di besseri Ufnahm.",
      "S **netzwiite Performance-Board** und **globali Events** nämed nur d Fassig, wo teilt wärde dörf — damit jede Server di gliiche Zahle zeigt.",
      "**Sälber ufeglade FIT-Dateie** sind dini eigete Dateie: Si mached mit wie jedi anderi Ufnahm.",
    ],
  },
  umschalter: {
    h: "De Umschalter i de Session-Details",
    p: "Git’s e Fahrt i beidne Fassige und unterscheided si sich, zeigt d Session-Siite **Datequelle: Garmin Connect / Pumpfoil-App**. Do zellt di besseri Ufnahm, im Netz d Ufnahm vo de App. De Umschalter zeigt beidi, damit sich niemer wunderet, werum d Zahle andersch es bitzeli anders sind.",
    beispiel: "Biispil us em Dezämber 2026: Garmin-Datei 14 Läuf, Ufnahm vo de App 13 Läuf — di gliich Fahrt, de gliich Fahrer.",
  },
  garmin: {
    h: "Was mir Garmin fröged",
    p: "Mir bitted Garmin schriftlich um zwei Sache: d Bewilligung, Aktivitäte us Garmin Connect mit Zuestimmig vom Fahrer, Quälleaagab und netzwiitem Lösche in Uustusch ufzneh — und d Bestätigung, dass Ufnahme vo eusere eigete App mit Zuestimmig teilt wärde dörfed. Chunnt d Antwort, änderet en einzige Schalter am Server d Regle; es App-Update bruuchts defür nöd.",
  },
  hinweis: "Kei Rächtsberatig — so läsed mir d Verträg. Jedi Klausle staht mit Abschnittsnummere i [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin-Uhr", app: "Pumpfoil-App", appUnter: "Connect IQ · ladt diräkt ue", gc: "Garmin Connect",
    gcUnter: "Aktivitätsdatei vo Garmin", server: "pumpfoil.org", netz: "Netz", teilt: "teilt mit Zuestimmig",
    bleibt: "blibt, bis Garmin entscheidet", eigene: "hät d App au ufzeichnet: die Fassig",
    cap: "Di gliich Fahrt cha uf zwei Wäg uf pumpfoil.org cho. Ufnahme vo eusere Connect-IQ-App mached mit Zuestimmig vom Fahrer im Netz mit. Aktivitäte us Garmin Connect bliibed uf pumpfoil.org, bis Garmin entschiede hät — hät euseri App di gliich Fahrt ufzeichnet, überchunnt s Netz statt dem die Fassig.",
  },
};
export default t;
