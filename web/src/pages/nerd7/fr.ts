import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (like nav.nerd6 "Pumps and glides"; EN "The Federation", DE "Die Federation") */
export const nav = "La Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "La Federation : plusieurs serveurs, une seule analyse — comment une plateforme devient un réseau";
const t: N7 = {
  back: "← Partie 6 : Pumps et glisse",
  h1: "Partie 7 : La Federation",
  subtitle: "Plusieurs serveurs, une seule analyse — comment une plateforme devient un réseau",
  intro:
    "Jusqu’ici, tout passait par un seul serveur : pumpfoil.org. C’est pratique, mais il y a un hic : serveur, clés et données dépendent d’un seul endroit. S’il tombe, tout s’arrête. Et un club ou une autre app qui veut participer doit nous envoyer ses riders. La **Pumpfoil Federation** inverse la logique : pumpfoil.org n’est plus *la* plateforme, mais le **premier nœud** d’un réseau qui en compte beaucoup.",
  why: {
    h: "De quoi il s’agit",
    p: "Un objectif passe avant tout : **un classement commun dont les chiffres sont vraiment comparables** — quel que soit le serveur sur lequel on roule, la montre qu’on porte ou l’app avec laquelle on enregistre. En plus :",
    li: [
      "**Aucun point de défaillance unique.** Si un serveur tombe, la communauté perd un nœud, pas le réseau.",
      "**Souveraineté des données.** Les données d’un club ou d’un fournisseur restent sur son propre serveur, pas chez nous.",
      "**Code ouvert.** Tout est sur GitHub sous licence AGPL. Chaque nœud fait tourner exactement ce code, et les modifications doivent être publiées — la base de code reste unique.",
    ],
  },
  algo: {
    h: "La même analyse pour tous",
    p: "Un classement n’est équitable que si chaque run est détecté et mesuré de la même façon. C’est pourquoi **chaque nœud calcule avec exactement le même algorithme** — détection des runs, des pumps et de la glisse, et les sprints des parties 2 à 6.",
    li: [
      "Une **empreinte** est calculée sur le code source, les modèles et les tables de l’analyse. Chaque nœud annonce son empreinte, et chaque entrée du réseau la porte.",
      "La version en vigueur est inscrite dans une **liste signée**. Une nouvelle version est annoncée **7 jours à l’avance** ; pendant ce temps, tous les nœuds pré-calculent en arrière-plan et basculent le même jour. Rien ne change pendant un événement en cours.",
      "Une entrée calculée avec une autre analyse ne compte plus dans les classements communs une fois la période de transition terminée.",
    ],
    p2: "Ainsi, personne ne peut établir de records avec une détection plus *généreuse* — pas même par accident.",
  },
  nodes: {
    h: "Des nœuds chez différents opérateurs",
    p: "Un **nœud** est un serveur pumpfoil complet : base de données, analyse, comptes, classements. Chaque opérateur — une fédération, un club, un éditeur d’app — gère le sien.",
    li: [
      "Chaque rider a **exactement un nœud d’origine**. C’est là qu’arrivent ses enregistrements, là qu’ils sont analysés et là que restent les données brutes. **Les données GPS brutes et les valeurs d’accélération ne quittent jamais le nœud d’origine.**",
      "Les serveurs qui font partie du réseau sont inscrits dans une **liste de serveurs signée**. Elle n’est valable qu’avec les signatures de 2 des 3 clés racines, conservées hors ligne par des dépositaires distincts. Un serveur qui livre n’importe quoi est retiré via la liste de blocage — en bloc.",
      "Chaque opérateur est responsable de ses propres riders, y compris au regard du RGPD. Il n’y a ni base de données centrale ni back end de comptes commun.",
    ],
  },
  rest: {
    h: "Connexion via REST : l’app reste, le nœud calcule",
    p: "Tous les fournisseurs ne veulent pas leur propre interface web. Une app d’entraînement a ses riders, son design, son intégration montre — et doit quand même pouvoir participer. C’est à cela que sert l’**interface REST** du nœud :",
    li: [
      "L’app envoie l’enregistrement (FIT, GPX ou TCX) à **son propre nœud**.",
      "Le nœud **l’analyse** — avec la même détection que tous les autres nœuds — et renvoie runs, distances, pumps et sprints.",
      "Si le rider a donné son accord, le nœud **transmet** les résultats au réseau : signés, selon ses paramètres de confidentialité, et avec des marqueurs de suppression quand il supprime quelque chose.",
    ],
    p2: "L’app n’a donc ni à reconstruire l’analyse, ni à parler le protocole du réseau. Elle reste ce qu’elle est ; l’analyse et le réseau sont l’affaire du nœud. Un nœud peut même tourner **sans interface** (headless) — sans site web public, juste l’interface REST.",
  },
  consent: {
    h: "Rien sans consentement",
    p: "Seul ce que le rider autorise explicitement part sur le réseau. Par défaut : **pas de participation**.",
    li: [
      "**Niveau 1 :** chiffres clés par session pour les classements mondiaux et le Performance Board.",
      "**Niveau 2 :** en plus, runs, trace et photos, visibles sur les serveurs partenaires.",
      "Le lieu, l’heure exacte de départ et la fréquence cardiaque peuvent être désactivés séparément (la fréquence cardiaque l’est d’emblée). Rien ne sort pour les riders de moins de 16 ans.",
      "Un retrait prend effet immédiatement : des marqueurs de suppression signés retirent les données de tous les serveurs.",
    ],
  },
  next: {
    h: "La suite",
    p: "Dans les prochaines parties : comment les serveurs se font confiance (signatures, liste de serveurs, clés racines), comment les données transitent par des nœuds qui ne sont pas partenaires directs, et comment un serveur de secours prend le relais quand un nœud tombe.",
  },
  bild: {
    betreiber: "Opérateur {x}", weitere: "autres opérateurs", app: "App {x}", rest: "API REST", knoten: "Nœud {x}",
    direkt: "Web · apps · montres", auswertung: "Analyse pumpfoil.org",
    legende: ["Les données brutes restent chez l’opérateur — seuls les résultats sont partagés.", "Chaque nœud calcule avec la même analyse.", "Les mises à jour sont versionnées et déployées à l’avance à dates fixes."],
    cap: "Chaque opérateur gère son propre nœud, et chaque nœud calcule avec la même analyse pumpfoil.org. Les apps se connectent via l’API REST ; le nœud fait l’analyse et parle au réseau. Chez pumpfoil.org, pas d’app intermédiaire : web, apps et montres parlent directement au nœud.",
  },
  alt: {
    dream: "Notre rêve : toutes les plateformes, un seul classement. Le pump foil se décentralise.",
    email: "En une phrase : comme l’e-mail, mais pour le pump foil. Différents fournisseurs, un seul réseau.",
    anyApp: "Classements communs : roule avec n’importe quelle app, classe-toi avec tout le monde. Des riders de plateformes différentes dans un même classement.",
    nothingChanges: "Rien ne change tant que tu ne dis pas oui. Ton compte, tes apps, tes sessions restent où ils sont.",
    oneTick: "Ton choix, niveau 1 : une case cochée et tu es au classement — la fenêtre de consentement avec les niveaux 1 et 2.",
    gdpr: "Tes données : le RGPD, c’est compliqué, on te le rend simple. Rien n’est partagé sans ton oui.",
  },
};
export default t;
