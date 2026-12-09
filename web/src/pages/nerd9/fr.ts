import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff : deux licences Garmin, ce qui part dans le réseau et ce qui n’y part jamais";
const t: N9 = {
  back: "← Partie 8 : La confiance sans centre",
  h1: "Partie 9 : Legal stuff",
  subtitle: "Deux licences Garmin, deux règlements — ce qui peut partir dans le réseau, ce qui n’y part jamais, et pourquoi il y a un sélecteur",
  intro:
    "Les montres Garmin arrivent sur pumpfoil.org par deux chemins. Notre propre **app Connect IQ** enregistre sur la montre et envoie directement chez nous via le téléphone. Ou bien un rider relie **Garmin Connect**, et Garmin nous envoie le fichier d’activité de la même sortie. Techniquement, c’est la même sortie — juridiquement, ce sont deux chemins, chacun sous sa propre licence Garmin. Depuis la partie 7, les résultats d’une sortie peuvent voyager vers d’autres serveurs du réseau. Cette partie explique ce que cela signifie pour les données Garmin.",
  wege: {
    h: "Deux chemins, deux licences",
    p: "Les deux licences exigent une politique de confidentialité, un consentement et la suppression sur demande. La différence tient à ce qu’elles disent de la transmission des données.",
    ciq: {
      titel: "Enregistré par notre app Connect IQ", tag: "participe", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Une politique de confidentialité qui indique ce que nous collectons, conservons et **transmettons** (section I.a).",
        "La position seulement après opt-in (I.c) ; les données seulement avec le **consentement exprès et préalable** du rider, et uniquement dans ce but (I.d).",
        "Rien n’est conservé après un retrait ou une demande de suppression (I.d ii).",
      ],
    },
    gc: {
      titel: "Livré par Garmin Connect", tag: "en attente", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Les données de l’API uniquement pour les mettre en forme, les afficher et les utiliser **dans notre propre application** (4.1).",
        "Aucune interface qui transmet les données à des **plateformes tierces** sans l’accord écrit de Garmin (5.2 o) — les serveurs d’autres opérateurs sont de telles plateformes.",
        "Partout où les données sont affichées ou transmises, la source reste visible : **Garmin [modèle de l’appareil]** (6.4).",
      ],
    },
    frage:
      "Une phrase de la licence Connect IQ laisse place à l’interprétation : elle interdit de vendre, louer ou transférer des données sur les activités d’un utilisateur que nous **recevons de Garmin** (I.d iii). Nous la lisons comme visant les données que Garmin livre — pas ce que notre propre app enregistre sur la montre, que la même licence appelle des données transmises à nous et non à Garmin. Nous demandons à Garmin de le confirmer.",
  },
  daten: {
    h: "Ce qui part dans le réseau — et ce qui n’y part jamais",
    p: "Par session, et seulement avec l’opt-in du rider (partie 7). L’accélération et les enregistrements bruts ne quittent jamais le nœud d’origine aux niveaux 1 et 2.",
    zeilen: [
      { stufe: "Niveau 1", wer: "tous les serveurs partenaires", was: "Nom affiché, pays, photo de profil · heure de départ (ou seulement l’heure pleine) · sport, matériel, nom du lieu si autorisé, appareil · chiffres issus de notre propre analyse : runs, distance et temps sur le foil, vitesse max, meilleur run, pumps, sprints lancés · une image de la forme de la sortie sans carte, coordonnées ni heures" },
      { stufe: "Niveau 2", wer: "serveurs choisis par le rider", was: "Les runs un par un · la trace réduite à 600 positions au plus (400 au plus par run, avec la vitesse), fortement décalée si le lieu est masqué · fréquence cardiaque par point seulement avec une autorisation distincte" },
      { stufe: "Jamais", wer: "", was: "Accélération et autres données brutes des capteurs · le fichier FIT d’origine · l’enregistrement GPS en pleine résolution · quoi que ce soit pour la publicité, la vente de données ou l’entraînement d’IA" },
    ],
    p2: "La liste exacte des champs, avec le code qui l’applique, est publique : [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "En attendant la décision de Garmin",
    li: [
      "Les activités de **Garmin Connect** restent sur pumpfoil.org (et sur notre propre serveur de secours, même opérateur). Elles ne vont pas aux serveurs d’autres opérateurs.",
      "Si **notre propre app** a aussi enregistré la même sortie, le réseau reçoit à la place les résultats de cet enregistrement — calculés et tenus à jour à côté de la version Garmin.",
      "Les **classements et records locaux** sur pumpfoil.org utilisent le meilleur enregistrement, comme avant.",
      "Le **Performance Board du réseau** et les **événements mondiaux** n’utilisent que la version qui peut être partagée — ainsi chaque serveur affiche les mêmes chiffres.",
      "Les **fichiers FIT que tu importes toi-même** sont tes propres fichiers : ils participent comme n’importe quel autre enregistrement.",
    ],
  },
  umschalter: {
    h: "Le sélecteur dans les détails de la session",
    p: "Si une sortie existe dans les deux versions et qu’elles diffèrent, la page de la session affiche **Source des données : Garmin Connect / app Pumpfoil**. Ici, c’est le meilleur enregistrement qui compte ; dans le réseau, c’est celui de l’app. Le sélecteur montre les deux, pour que personne ne se demande pourquoi les chiffres sont un peu différents ailleurs.",
    beispiel: "Exemple de décembre 2026 : fichier Garmin 14 runs, enregistrement de l’app 13 runs — même sortie, même rider.",
  },
  garmin: {
    h: "Ce que nous demandons à Garmin",
    p: "Nous demandons par écrit deux choses à Garmin : l’accord pour inclure les activités Garmin Connect dans l’échange, avec le consentement du rider, la mention de la source et la suppression dans tout le réseau — et la confirmation que les enregistrements de notre propre app peuvent être partagés avec consentement. Quand la réponse arrivera, un seul interrupteur sur le serveur changera les règles ; aucune mise à jour de l’app n’est nécessaire.",
  },
  hinweis: "Ceci n’est pas un conseil juridique — c’est notre lecture des contrats. Chaque clause est citée avec son numéro de section dans [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Montre Garmin", app: "App Pumpfoil", appUnter: "Connect IQ · envoi direct", gc: "Garmin Connect",
    gcUnter: "fichier d’activité de Garmin", server: "pumpfoil.org", netz: "Réseau", teilt: "partagé avec consentement",
    bleibt: "reste jusqu’à la décision de Garmin", eigene: "si l’app l’a aussi enregistré : cette version",
    cap: "La même sortie peut arriver sur pumpfoil.org par deux chemins. Les enregistrements de notre app Connect IQ participent au réseau avec le consentement du rider. Les activités de Garmin Connect restent sur pumpfoil.org jusqu’à la décision de Garmin — si notre app a enregistré la même sortie, le réseau reçoit cette version à la place.",
  },
};
export default t;
