// Inhalte fuer die Nerd-Analysen Teil 10 (ENTWURF, 18.12.2026). Jan: „du kannst schonmal einen neuen nerd-artikel passend
// anfangen, aber nur fuer admins verlinken" — passend zur Kampagne „Performance Board" (die Federation scheitert bisher an
// rechtlichen Huerden, trotzdem kann jeder mitmachen). Nur Englisch + Deutsch; die anderen Sprachen fallen auf Englisch
// zurueck, bis der Text steht. Rich-Markup wie Teil 9: **fett**, `code`, *kursiv*, [label](/pfad).
//
// Zahlen belegt aus server/app/api/community.py (SAISON_PUNKTE, SAISON_KATS, PERF_MIN_FELD, Top 10 + Freunde) und
// server/app/api/appmeta.py (Release-Stand 18.12.). Keine Partnernamen. Der Consent im Performance-Tab bleibt vorerst
// (Jan 18.12.) — der Text legt sich dazu NICHT fest.
import type { Lang } from "../i18n";

export interface N10 {
  nav: string;
  back: string;
  h1: string;
  subtitle: string;
  entwurf: string;
  intro: string;
  warum: { h: string; p: string; li: string[]; p2: string };
  board: { h: string; p: string; li: string[] };
  wege: { h: string; p: string; app: { titel: string; li: string[] }; konto: { titel: string; li: string[] }; p2: string };
  privat: { h: string; p: string };
  netz: { h: string; p: string };
  hinweis: string;
}

const en: N10 = {
  nav: "One board, every watch",
  back: "← Part 9: Legal stuff",
  h1: "Part 10: One board, every watch",
  subtitle: "Why the network waits — and why everyone can still ride against everyone on pumpfoil.org",
  entwurf: "DRAFT — only linked for admins, not published yet.",
  intro:
    "Parts 7 and 8 described a decentralized network: several pump foiling platforms, one shared leaderboard, every rider deciding what travels. I built it, it runs, the code is open. Part 9 showed where it gets stuck — and since then it has become clear that the stuck part is the important one. This part says honestly what that means, and what you get instead.",
  warum: {
    h: "Why the network waits",
    p: "A shared leaderboard only works if every rider can be in it. That is exactly where the legal hurdles are:",
    li: [
      "Rides that come in through a **linked account** (Garmin Connect, and most likely the same for the other services) may not be passed on to third parties — not even to a fixed, pre-agreed circle of partner platforms.",
      "Rides recorded with **our own watch apps** could travel. But a board where some riders count and others do not, depending only on how their watch talks to us, is not one board.",
      "So the network stays switched off for now. *So far* — if the rules change or a clean way appears, the code is ready.",
    ],
    p2: "No legal advice here, only our reading of the licence texts (details in [Part 9](/nerd-analysen-9)).",
  },
  board: {
    h: "What you get instead: the Performance board",
    p: "Everyone rides against everyone else on pumpfoil.org — every calendar day is its own race, no matter which watch or app recorded it.",
    li: [
      "**Four categories:** flying 100 m, flying minute, longest run and time on foil per day.",
      "**Points per day and category:** places 1–10 score 25, 20, 16, 13, 11, 9, 7, 5, 3, 2 — on days with at least 5 riders. Plus **1 point for every day on the water** (at least one detected run).",
      "**Season 2027 starts January 1.** Everyone starts at zero; the season is the sum of all days.",
      "The running day is provisional and is recomputed about every ten minutes. Besides your place you see how many riders you beat.",
    ],
  },
  wege: {
    h: "Two ways in",
    p: "You do not have to change your watch or your app.",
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
    p: "Your daily places are yours alone: nobody else sees them. The season table names only the top 10 — plus you and your friends. Your data stays on pumpfoil.org.",
  },
  netz: {
    h: "And the network?",
    p: "The federation code stays open source, documented in Parts 7 and 8. It is not deleted, it is waiting. The dream is unchanged: all platforms, one leaderboard — as soon as that is possible without asking anyone to give up a right.",
  },
  hinweis: "Numbers as of December 18, 2026, checked against the code of the board. If a rule changes, this page changes with it.",
};

const de: N10 = {
  nav: "Ein Board, jede Uhr",
  back: "← Teil 9: Legal stuff",
  h1: "Teil 10: Ein Board, jede Uhr",
  subtitle: "Warum das Netz wartet — und warum trotzdem jeder auf pumpfoil.org gegen alle fahren kann",
  entwurf: "ENTWURF — nur für Admins verlinkt, noch nicht veröffentlicht.",
  intro:
    "Teil 7 und 8 beschreiben ein dezentrales Netz: mehrere Pumpfoil-Plattformen, eine gemeinsame Bestenliste, und jeder Fahrer entscheidet, was reist. Ich habe es gebaut, es läuft, der Code ist offen. Teil 9 hat gezeigt, wo es hakt — und inzwischen ist klar, dass genau das der entscheidende Punkt ist. Dieser Teil sagt ehrlich, was das heißt und was du stattdessen bekommst.",
  warum: {
    h: "Warum das Netz wartet",
    p: "Eine gemeinsame Bestenliste funktioniert nur, wenn jeder Fahrer darin vorkommen kann. Genau da liegen die rechtlichen Hürden:",
    li: [
      "Fahrten, die über ein **verknüpftes Konto** kommen (Garmin Connect, und sehr wahrscheinlich genauso bei den anderen Diensten), dürfen nicht an Dritte weitergegeben werden — auch nicht an einen festen, vorab vereinbarten Kreis von Partner-Plattformen.",
      "Fahrten aus **unseren eigenen Uhren-Apps** dürften reisen. Aber eine Bestenliste, in der manche zählen und andere nicht, nur je nachdem, wie ihre Uhr mit uns spricht, ist keine gemeinsame Bestenliste.",
      "Deshalb bleibt das Netz vorerst aus. *Bisher* — ändern sich die Regeln oder findet sich ein sauberer Weg, ist der Code bereit.",
    ],
    p2: "Keine Rechtsberatung, nur unsere Lesart der Lizenztexte (Einzelheiten in [Teil 9](/nerd-analysen-9)).",
  },
  board: {
    h: "Was du stattdessen bekommst: das Performance-Board",
    p: "Jeder fährt gegen alle anderen auf pumpfoil.org — jeder Kalendertag ist ein eigenes Rennen, egal mit welcher Uhr oder App aufgenommen.",
    li: [
      "**Vier Kategorien:** fliegende 100 m, fliegende Minute, längster Lauf und Zeit auf dem Foil am Tag.",
      "**Punkte je Tag und Kategorie:** Platz 1–10 bekommt 25, 20, 16, 13, 11, 9, 7, 5, 3, 2 — an Tagen mit mindestens 5 Fahrern. Dazu **1 Punkt für jeden Tag auf dem Wasser** (mindestens ein erkannter Lauf).",
      "**Die Saison 2027 beginnt am 1. Januar.** Alle starten bei null, die Saison ist die Summe aller Tage.",
      "Der laufende Tag ist vorläufig und wird etwa alle zehn Minuten neu gerechnet. Neben deinem Platz siehst du, wie viele Fahrer du hinter dir lässt.",
    ],
  },
  wege: {
    h: "Zwei Wege hinein",
    p: "Du musst weder Uhr noch App wechseln.",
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
    p: "Deine Tagesplätze siehst nur du. Die Saisontabelle nennt nur die Top 10 mit Namen — dazu dich selbst und deine Freunde. Deine Daten bleiben auf pumpfoil.org.",
  },
  netz: {
    h: "Und das Netz?",
    p: "Der Federation-Code bleibt Open Source, beschrieben in Teil 7 und 8. Er ist nicht gelöscht, er wartet. Der Traum bleibt derselbe: alle Plattformen, eine Bestenliste — sobald das geht, ohne dass jemand auf ein Recht verzichten muss.",
  },
  hinweis: "Zahlen Stand 18. Dezember 2026, gegen den Code des Boards geprüft. Ändert sich eine Regel, ändert sich diese Seite mit.",
};

export const NERD10: Partial<Record<Lang, N10>> = { en, de };
