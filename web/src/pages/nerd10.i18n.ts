// Inhalte fuer die Nerd-Analysen Teil 10 (Performance-Board; veroeffentlicht 22.12.2026). Nur Englisch + Deutsch, die anderen
// Sprachen fallen auf Englisch zurueck. Rich-Markup wie Teil 9: **fett**, `code`, *kursiv*, [label](/pfad).
//
// Zahlen belegt aus server/app/api/community.py (SAISON_PUNKTE, SAISON_KATS, PERF_MIN_FELD, Top 10 + Freunde). Keine Partnernamen.
import type { Lang } from "../i18n";

export interface N10 {
  nav: string;
  back: string;
  h1: string;
  subtitle: string;
  frist: { h: string; p: string; li: string[] };
  intro: string;
  warum: { h: string; p: string; li: string[]; p2: string };
  board: { h: string; p: string; li: string[] };
  tour: {
    h: string; p: string;
    tage: { h: string; p: string; kacheln: string[]; reiter: string[] };
    rang: { h: string; p: string; li: string[]; days: string; points: string; you: string };
    verlauf: { h: string; p: string; titel: string; kats: string[]; hint: string };
    punkte: { h: string; p: string };
    spiel: string;
  };
  wege: { h: string; p: string; app: { titel: string; li: string[] }; konto: { titel: string; li: string[] }; p2: string };
  privat: { h: string; p: string };
  netz: { h: string; p: string };
  hinweis: string;
}

const en: N10 = {
  nav: "One board, every watch",
  back: "← Part 9: Legal stuff",
  h1: "Part 10: One board, every watch",
  subtitle: "Everyone against everyone, every day, with any watch — and why the network behind it waits",
  intro:
    "On pumpfoil.org every rider races everyone else in the same sport, every single day — no matter which watch or app recorded the ride. This part shows the Performance board in detail. And it says honestly why the bigger plan behind it, the decentralized network from Parts 7 and 8, is waiting for now.",
  warum: {
    h: "Behind it: why the network waits",
    p: "I built a decentralized platform: several pump foiling platforms, one shared leaderboard, every rider deciding what travels. It runs, the code is open. But a shared leaderboard only works if every rider can be in it. That is exactly where the providers' terms get in the way — not a law, but the licence conditions of the services:",
    li: [
      "Rides that come in through a **linked account** (Garmin Connect, and most likely the same for the other services) may not be passed on to third parties — not even to a fixed, pre-agreed circle of partner platforms.",
      "Rides recorded with **our own watch apps** could travel. But a board where some riders count and others do not, depending only on how their watch talks to us, is not one board.",
      "So the network stays switched off for now. *So far* — if the rules change or a clean way appears, the code is ready.",
    ],
    p2: "No legal advice here, only our reading of the licence texts (details in [Part 9](/nerd-analysen-9)).",
  },
  board: {
    h: "The Performance board",
    p: "Everyone rides against everyone else in the same sport on pumpfoil.org — every calendar day is its own race, no matter which watch or app recorded it.",
    li: [
      "**Four categories:** flying 100 m, flying minute, longest run and time on foil per day.",
      "**Points per day and category:** places 1–10 score 25, 20, 16, 13, 11, 9, 7, 5, 3, 2 — on days with at least 5 riders. Plus **1 point for every day on the water** (at least one detected run).",
      "**Season 2027 starts January 1.** Everyone starts at zero; the season is the sum of all days.",
      "The running day is provisional and is recomputed about every ten minutes. Besides your place you see how many riders you beat.",
    ],
  },
  frist: {
    h: "Join any time until July 1, 2027",
    p: "Everyone on pumpfoil.org is in automatically. And nobody has to be there on day one: rides from January 1, 2027 count even if you add them later, as long as they reach us **before July 1, 2027**.",
    li: [
      "**From July 1** a ride only counts if it reaches us within 14 days. Later uploads still work — they just do not count on the Performance board.",
      "**Garmin Connect and Polar** only send us new rides from the moment you link your account, never older ones. So [link it](/konten) before your first session of 2027.",
      "**Linked too late?** Export the missing rides from Garmin or Polar as files and [import them here](/import) before July 1, 2027.",
    ],
  },
  tour: {
    h: "A tour of the board",
    p: "The board sits on your home page under **Performance**, in three tabs. Each one compares you with all riders of the same sport on the same day. The pictures here are rebuilt with made-up riders and display names.",
    tage: {
      h: "Daily results",
      p: "Six numbers sum up your ranked days: how many there were, how many riders you beat on average, how often you won, how often you were on the podium or in the top 10 — and your season points. Above them you choose the season. A day only counts in a category once at least 5 riders took part.",
      kacheln: ["Ranked days", "Better than", "Wins", "Podium (top 3)", "Top 10", "Season 2027"],
      reiter: ["Daily results", "Season ranking", "Points"],
    },
    rang: {
      h: "Season ranking",
      p: "All riders of the season, sorted by points. Two switches change the view:",
      li: [
        "**Avg per day** sorts by points per day instead of the total — so someone who rides rarely but strongly moves up. It needs at least 10 days, otherwise one great day would beat everyone.",
        "**Points breakdown** shows where the points come from, as a coloured bar per rider: the sprints, the longest run and time on foil, and the points for showing up.",
      ],
      days: "days", points: "points", you: "YOU",
    },
    verlauf: {
      h: "Place per day",
      p: "Your history per category: the height is the share of riders you beat that day, the number is your place. Green means better than 80 %, yellow better than half — one look shows whether you are getting faster or just had a good day.",
      titel: "Place per day",
      kats: ["Flying 100 m", "Flying minute", "Longest run", "Time on foil"],
      hint: "Height = share of riders beaten, number = place.",
    },
    punkte: {
      h: "Points",
      p: "The third tab is a grid: one row per category, one column per day, each cell your place — and below it the points that day earned under the season rules. Your best day is marked. Until January 1 the points are only for orientation; then everyone starts at zero.",
    },
    spiel: "Close places in the sprints are often within the measuring accuracy of the watches. Take them as a game, not a verdict.",
  },
  wege: {
    h: "Two ways in",
    p: "So everyone can join anyway — even with other apps. You do not have to change your watch or your app.",
    app: {
      titel: "Our free watch app",
      li: ["Garmin (130+ models)", "Apple Watch", "Wear OS", "Amazfit", "Huawei Watch 5, Huawei GT / Fit / D (beta)", "or just your phone"],
    },
    konto: {
      titel: "Keep your app, link your account",
      li: ["Garmin Connect", "Polar", "Suunto", "COROS", "Xiaomi (through the official Suunto connection)"],
    },
    p2: "Apple, Google and Amazfit have no account link for us — on those watches, our app is the way in. Linking is done under [Linked accounts](/konten).",
  },
  privat: {
    h: "You race everyone — and stay private",
    p: "Your daily places are yours alone: nobody else sees them. The season table shows only the top 10 — plus you and your friends — and what it shows is your **display name**, which you choose freely. It does not have to be your real name. Your data stays on pumpfoil.org.",
  },
  netz: {
    h: "And the network?",
    p: "The federation code stays open source, documented in Parts 7 and 8. It is not deleted, it is waiting. The dream is unchanged: all platforms, one leaderboard — as soon as that is possible without asking anyone to give up a right.",
  },
  hinweis: "Numbers as of December 22, 2026, checked against the code of the board. If a rule changes, this page changes with it.",
};

const de: N10 = {
  nav: "Ein Board, jede Uhr",
  back: "← Teil 9: Legal stuff",
  h1: "Teil 10: Ein Board, jede Uhr",
  subtitle: "Jeder gegen alle, jeden Tag, mit jeder Uhr — und warum das Netz dahinter wartet",
  intro:
    "Auf pumpfoil.org fährt jeder gegen alle anderen derselben Sportart, jeden Tag — egal, welche Uhr oder App die Fahrt aufgenommen hat. Dieser Teil zeigt das Performance-Board im Detail. Und er sagt ehrlich, warum der größere Plan dahinter, das dezentrale Netz aus Teil 7 und 8, vorerst wartet.",
  warum: {
    h: "Dahinter: warum das Netz wartet",
    p: "Ich habe eine dezentrale Plattform gebaut: mehrere Pumpfoil-Plattformen, eine gemeinsame Bestenliste, und jeder Fahrer entscheidet, was reist. Sie läuft, der Code ist offen. Aber eine gemeinsame Bestenliste funktioniert nur, wenn jeder Fahrer darin vorkommen kann. Genau da stehen die Bedingungen der Anbieter im Weg — kein Gesetz, sondern die Lizenzbedingungen der Dienste:",
    li: [
      "Fahrten, die über ein **verknüpftes Konto** kommen (Garmin Connect, und sehr wahrscheinlich genauso bei den anderen Diensten), dürfen nicht an Dritte weitergegeben werden — auch nicht an einen festen, vorab vereinbarten Kreis von Partner-Plattformen.",
      "Fahrten aus **unseren eigenen Uhren-Apps** dürften reisen. Aber eine Bestenliste, in der manche zählen und andere nicht, nur je nachdem, wie ihre Uhr mit uns spricht, ist keine gemeinsame Bestenliste.",
      "Deshalb bleibt das Netz vorerst aus. *Bisher* — ändern sich die Regeln oder findet sich ein sauberer Weg, ist der Code bereit.",
    ],
    p2: "Keine Rechtsberatung, nur unsere Lesart der Lizenztexte (Einzelheiten in [Teil 9](/nerd-analysen-9)).",
  },
  board: {
    h: "Das Performance-Board",
    p: "Jeder fährt gegen alle anderen derselben Sportart auf pumpfoil.org — jeder Kalendertag ist ein eigenes Rennen, egal mit welcher Uhr oder App aufgenommen.",
    li: [
      "**Vier Kategorien:** fliegende 100 m, fliegende Minute, längster Lauf und Zeit auf dem Foil am Tag.",
      "**Punkte je Tag und Kategorie:** Platz 1–10 bekommt 25, 20, 16, 13, 11, 9, 7, 5, 3, 2 — an Tagen mit mindestens 5 Fahrern. Dazu **1 Punkt für jeden Tag auf dem Wasser** (mindestens ein erkannter Lauf).",
      "**Die Saison 2027 beginnt am 1. Januar.** Alle starten bei null, die Saison ist die Summe aller Tage.",
      "Der laufende Tag ist vorläufig und wird etwa alle zehn Minuten neu gerechnet. Neben deinem Platz siehst du, wie viele Fahrer du hinter dir lässt.",
    ],
  },
  frist: {
    h: "Einsteigen bis zum 1. Juli 2027",
    p: "Auf pumpfoil.org ist jeder automatisch dabei. Und niemand muss am ersten Tag da sein: Fahrten ab dem 1. Januar 2027 zählen auch nachträglich, wenn sie **vor dem 1. Juli 2027** bei uns ankommen.",
    li: [
      "**Ab dem 1. Juli** zählt eine Fahrt nur noch, wenn sie innerhalb von 14 Tagen ankommt. Später hochladen geht weiterhin — es zählt nur nicht mehr im Performance-Board.",
      "**Garmin Connect und Polar** schicken uns nur neue Fahrten ab dem Moment der Verknüpfung, nie ältere. [Verknüpfe dein Konto](/konten) also vor deiner ersten Fahrt im neuen Jahr.",
      "**Zu spät verknüpft?** Exportiere die fehlenden Fahrten bei Garmin oder Polar als Datei und [importiere sie hier](/import) vor dem 1. Juli 2027.",
    ],
  },
  tour: {
    h: "Ein Rundgang durch das Board",
    p: "Das Board steht auf deiner Startseite unter **Performance**, in drei Reitern. Jeder vergleicht dich mit allen Fahrern derselben Sportart am selben Tag. Die Bilder hier sind mit erfundenen Fahrern und Anzeigenamen nachgebaut.",
    tage: {
      h: "Tagesergebnisse",
      p: "Sechs Zahlen fassen deine gewerteten Tage zusammen: wie viele es waren, wie viele Fahrer du im Schnitt hinter dir lässt, wie oft du gewonnen hast, wie oft du auf dem Podium oder in den Top 10 warst — und deine Saisonpunkte. Darüber wählst du die Saison. Ein Tag zählt in einer Kategorie erst ab 5 Fahrern.",
      kacheln: ["Gewertete Tage", "Besser als", "Siege", "Podium (Top 3)", "Top 10", "Saison 2027"],
      reiter: ["Tagesergebnisse", "Saison-Rangliste", "Punkte"],
    },
    rang: {
      h: "Saison-Rangliste",
      p: "Alle Fahrer der Saison, nach Punkten sortiert. Zwei Schalter ändern die Sicht:",
      li: [
        "**Schnitt pro Tag** sortiert nach Punkten je Tag statt nach der Summe — so rückt nach vorn, wer selten, aber stark fährt. Dafür braucht es mindestens 10 Tage, sonst stünde ein einziger guter Tag vor allen.",
        "**Punkteverteilung** zeigt als farbigen Balken je Fahrer, woher die Punkte kommen: aus den Sprints, aus längstem Lauf und Zeit auf dem Foil, und aus den Punkten fürs Dabeisein.",
      ],
      days: "Tage", points: "Punkte", you: "DU",
    },
    verlauf: {
      h: "Platz je Tag",
      p: "Dein Verlauf je Kategorie: Die Höhe ist der Anteil der Fahrer, die du an dem Tag hinter dir gelassen hast, die Zahl ist dein Platz. Grün heißt besser als 80 %, gelb besser als die Hälfte — ein Blick zeigt, ob du schneller wirst oder nur einen guten Tag hattest.",
      titel: "Platz je Tag",
      kats: ["Fliegende 100 m", "Fliegende Minute", "Längster Lauf", "Zeit auf dem Foil"],
      hint: "Höhe = Anteil geschlagener Fahrer, Zahl = Platz.",
    },
    punkte: {
      h: "Punkte",
      p: "Der dritte Reiter ist ein Raster: eine Zeile je Kategorie, eine Spalte je Tag, in jeder Zelle dein Platz — und darunter die Punkte, die der Tag nach den Saisonregeln gebracht hat. Dein bester Tag ist markiert. Bis zum 1. Januar dienen die Punkte nur zur Orientierung, dann starten alle bei null.",
    },
    spiel: "Knappe Plätze in den Sprints liegen oft innerhalb der Messgenauigkeit der Uhren. Nimm sie als Spiel, nicht als Urteil.",
  },
  wege: {
    h: "Zwei Wege hinein",
    p: "Mitmachen kann trotzdem jeder — auch mit anderen Apps. Du musst weder Uhr noch App wechseln.",
    app: {
      titel: "Unsere kostenlose Uhren-App",
      li: ["Garmin (130+ Modelle)", "Apple Watch", "Wear OS", "Amazfit", "Huawei Watch 5, Huawei GT / Fit / D (Beta)", "oder einfach das Handy"],
    },
    konto: {
      titel: "Bei deiner App bleiben, Konto verknüpfen",
      li: ["Garmin Connect", "Polar", "Suunto", "COROS", "Xiaomi (über die offizielle Suunto-Kopplung)"],
    },
    p2: "Für Apple, Google und Amazfit gibt es keine Kontoverknüpfung für uns — auf diesen Uhren ist unsere App der Weg. Verknüpfen geht unter [Verknüpfte Konten](/konten).",
  },
  privat: {
    h: "Du fährst gegen alle — und bleibst privat",
    p: "Deine Tagesplätze siehst nur du. Die Saisontabelle zeigt nur die Top 10 — dazu dich selbst und deine Freunde —, und zwar mit deinem **Anzeigenamen**, den du frei wählst. Das muss nicht dein echter Name sein. Deine Daten bleiben auf pumpfoil.org.",
  },
  netz: {
    h: "Und das Netz?",
    p: "Der Federation-Code bleibt Open Source, beschrieben in Teil 7 und 8. Er ist nicht gelöscht, er wartet. Der Traum bleibt derselbe: alle Plattformen, eine Bestenliste — sobald das geht, ohne dass jemand auf ein Recht verzichten muss.",
  },
  hinweis: "Zahlen Stand 22. Dezember 2026, gegen den Code des Boards geprüft. Ändert sich eine Regel, ändert sich diese Seite mit.",
};

export const NERD10: Partial<Record<Lang, N10>> = { en, de };
