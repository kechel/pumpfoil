import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "La confiance sans centre";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "La confiance sans centre : des clés, une liste de serveurs signée et des justificatifs";
const t: N8 = {
  back: "← Partie 7 : La Federation",
  h1: "Partie 8 : La confiance sans centre",
  subtitle: "Des clés, une liste de serveurs signée et des justificatifs — comment un nœud sait qui croire",
  intro:
    "La partie 7 a présenté l’idée : de nombreux serveurs indépendants, une seule analyse commune. D’où une question à laquelle tout réseau doit répondre : **sans serveur central, qui un nœud doit-il croire ?** Qui peut rejoindre le réseau, quels chiffres comptent, et comment un nœud peut-il être sûr qu’une session vient vraiment du nœud d’origine du rider ? La réponse tient en trois parties : chaque nœud possède une **clé**, une **liste de serveurs signée** indique quelles clés appartiennent au réseau, et chaque entrée porte un **justificatif** de son nœud d’origine.",
  schluessel: {
    h: "Chaque nœud a une clé",
    p: "À sa mise en place, chaque nœud génère sa propre paire de clés (**Ed25519**). La clé privée ne quitte jamais le serveur ; la clé publique est son identité dans le réseau.",
    li: [
      "**Chaque requête entre serveurs est signée** — avec l’heure (±5 minutes), liée au serveur destinataire ; les requêtes d’écriture ne peuvent pas être rejouées.",
      "Les refus sont signés eux aussi (bloqué, pas partenaire, sur la liste de blocage). L’expéditeur ne redemande ensuite que toutes les 30 minutes.",
      "Chaque nœud publie un **manifeste** signé : opérateur, contact protection des données, juridiction, pays d’hébergement, niveaux proposés et version de l’accord de réseau qu’il a acceptée.",
    ],
  },
  liste: {
    h: "La liste de serveurs et les clés racines",
    p: "Les clés qui appartiennent au réseau sont inscrites dans la **liste de serveurs**. Elle n’est valable qu’avec les signatures de **2 des 3 clés racines**. Leurs parties privées sont conservées hors ligne par des dépositaires distincts ; les parties publiques sont intégrées au code — ainsi chaque nœud vérifie la liste lui-même, personne n’a à faire confiance à un serveur de téléchargement.",
    li: [
      "La liste est un **annuaire** (serveur, clé, opérateur, pays, hash du manifeste) et une **liste de blocage**.",
      "Seule une **version supérieure** remplace la version actuelle — une ancienne liste ne peut pas être réinjectée.",
      "Un serveur listé n’est accepté qu’avec **sa** clé listée.",
      "Un serveur bloqué ne reçoit et ne livre plus rien, pas même via d’autres nœuds, et ses données sont supprimées partout.",
    ],
    p2: "Pourquoi 2 sur 3 ? Une seule clé perdue ou volée ne casse rien : elle ne peut ni signer une liste seule, ni empêcher le réseau d’en signer une nouvelle.",
  },
  arbeit: {
    h: "Une clé de travail pour la routine",
    p: "Les clés racines servent aussi rarement que possible. Les documents du quotidien — les **versions de l’analyse** de la partie 7 et les versions de code publiées — sont signés par une **clé de travail**. Les racines la désignent dans la liste de serveurs, uniquement pour cet usage, et elles seules peuvent la remplacer ou la révoquer. Si elle est révoquée ou expirée, ses documents cessent immédiatement de compter.",
  },
  relay: {
    h: "Transmettre les données — sans devoir faire confiance au messager",
    p: "Tous les nœuds ne sont pas partenaires directs de tous les autres. Les données passent donc aussi **par des nœuds intermédiaires** (relay). L’astuce : il n’est pas nécessaire de faire confiance au messager.",
    li: [
      "Le **nœud d’origine signe chaque entrée** (un justificatif). Les nœuds intermédiaires la transmettent telle quelle — ils ne peuvent ni la modifier ni glisser quoi que ce soit que le nœud d’origine n’a pas signé.",
      "Le destinataire vérifie la signature avec la clé du nœud d’origine **issue de la liste de serveurs**. Il n’enregistre une entrée que si le justificatif est valide et indique que le rider la partage sur tout le réseau.",
      "Un justificatif rejoué plus tard reste sans effet et n’est pas transmis.",
      "Les détails (niveau 2) ne passent que par des connexions où les deux côtés autorisent le niveau 2. Les données d’un événement à l’échelle de la Federation sont **scellées** pour le nœud organisateur (X25519, AES-GCM) — les nœuds intermédiaires ne peuvent pas les lire.",
      "Toutes les 6 heures, chaque nœud d’origine signe la liste de ce qu’il a dans le réseau. Ce qui n’y figure pas, les destinataires le suppriment ; sans liste valide depuis 7 jours, les données de ce nœud d’origine disparaissent.",
    ],
    p2: "Chaque opérateur décide pour son propre nœud s’il transmet ou non les données des autres, et peut bloquer complètement un nœud.",
  },
  loeschen: {
    h: "La suppression voyage aussi",
    p: "Ce qui a été transmis doit pouvoir être récupéré. C’est pourquoi la suppression emprunte les mêmes chemins que les données :",
    li: [
      "Si un rider supprime une session, retire son consentement ou supprime son compte, le nœud d’origine envoie des **marqueurs de suppression signés**.",
      "Ils voyagent par le même chemin que les données — en général, les copies ont disparu partout en quelques minutes.",
      "Les marqueurs de suppression ne sont acceptés qu’avec un justificatif du nœud d’origine, précisément pour ce type de suppression.",
    ],
  },
  next: {
    h: "La suite",
    p: "Dans la partie 9 : que se passe-t-il quand un nœud tombe — comment un serveur de secours du même opérateur tient une copie à jour et prend le relais, et comment montres et apps le trouvent d’elles-mêmes.",
  },
  bild: {
    wurzeln: "Clés racines", zweiVonDrei: "2 sur 3 signent · hors ligne", liste: "Liste de serveurs", listeInhalt: "nœuds · clés · opérateurs · blocage",
    arbeit: "Clé de travail", arbeitInhalt: "versions de l’analyse · publications", heimat: "Nœud d’origine", weiter: "Nœud intermédiaire",
    empfaenger: "Nœud destinataire", signiert: "signe l’entrée", unveraendert: "transmet sans modifier", prueft: "vérifie la signature",
    schluesselVon: "clé du nœud d’origine", links: "Qui fait partie du réseau", rechts: "Comment voyagent les données", cap:
      "À gauche : les clés racines signent la liste de serveurs, qui nomme chaque nœud avec sa clé ; pour les documents courants, elles désignent une clé de travail. À droite : le nœud d’origine signe chaque entrée, les nœuds intermédiaires la transmettent sans la modifier, le destinataire vérifie la signature avec la clé du nœud d’origine issue de la liste de serveurs.",
  },
  g: {
    knoten: "Nœud {x}", anfrage: "Requête", zeit: "heure ±5 min", an: "à : nœud B", signatur: "signature de A",
    privat: "la clé privée reste ici", prueft: "vérifie avec la clé publique de A", wiederholt: "même requête rejouée → refusée",
    version: "Version", server: "Serveur", schluessel: "Clé", betreiber: "Opérateur", land: "Pays", gesperrt: "bloqué",
    signaturen: "signatures", alt: "plus ancienne", neu: "plus récente", nurHoeher: "seule une version plus haute remplace l’actuelle",
    selten: "rarement · hors ligne", setztEin: "désigne · usage · valable jusqu’au", routine: "signe la routine",
    fassung: "Version de l’analyse", freigabe: "Version de code publiée", entzogen: "révoquée → documents invalides",
    gastgeber: "Nœud organisateur", versiegelt: "scellé pour l’organisateur", kannNicht: "ne peut pas le lire", oeffnet: "ouvre et analyse",
    loescht: "Le rider supprime", marke: "marqueur de suppression signé", weg: "copie supprimée", minuten: "souvent en quelques minutes",
    cap1: "Chaque requête porte l’heure, le destinataire et la signature de l’expéditeur. Le destinataire la vérifie avec la clé publique de l’expéditeur ; une requête rejouée une seconde fois est refusée.",
    cap2: "La liste de serveurs nomme chaque nœud avec sa clé, son opérateur et son pays, ainsi que les nœuds bloqués. Elle exige 2 des 3 signatures racines, et seule une version plus haute remplace l’actuelle.",
    cap3: "Les clés racines désignent la clé de travail une seule fois, pour un usage et une durée. Elle signe la routine ; révoquée ou expirée, ses documents cessent aussitôt de compter.",
    cap4: "Les données d’un événement sont scellées pour le nœud organisateur. Les nœuds intermédiaires transmettent le paquet scellé, mais ne peuvent pas l’ouvrir.",
    cap5: "Une suppression voyage sous forme de marqueur signé par les mêmes chemins que les données — les copies disparaissent partout.",
  },
};
export default t;
