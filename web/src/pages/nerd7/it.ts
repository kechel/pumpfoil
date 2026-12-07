import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (like nav.nerd6 "Pumps and glides"; EN "The Federation", DE "Die Federation") */
export const nav = "La Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "La Federation: tanti server, un’unica analisi — come una piattaforma diventa una rete";
const t: N7 = {
  back: "← Parte 6: Pump e planate",
  h1: "Parte 7: La Federation",
  subtitle: "Tanti server, un’unica analisi — come una piattaforma diventa una rete",
  intro:
    "Finora tutto passava da un solo server: pumpfoil.org. È comodo, ma c’è un problema: server, chiavi e dati dipendono da un unico punto. Se cade, si ferma tutto. E un club o un’altra app che vuole partecipare deve mandare i propri rider da noi. La **Pumpfoil Federation** ribalta la situazione: pumpfoil.org non è più *la* piattaforma, ma il **primo nodo** di una rete fatta di tanti.",
  why: {
    h: "Di cosa si tratta",
    p: "Un obiettivo viene prima di tutto: **una classifica comune i cui numeri siano davvero confrontabili** — indipendentemente dal server su cui si va, dall’orologio che si usa o dall’app con cui si registra. In più:",
    li: [
      "**Nessun singolo punto di guasto.** Se un server va giù, la community perde un nodo, non la rete.",
      "**Sovranità dei dati.** I dati di un club o di un fornitore stanno sul suo server, non da noi.",
      "**Codice aperto.** Tutto è su GitHub con licenza AGPL. Ogni nodo esegue esattamente questo codice e le modifiche devono essere pubblicate — la base di codice resta una sola.",
    ],
  },
  algo: {
    h: "La stessa analisi per tutti",
    p: "Una classifica è equa solo se ogni run viene riconosciuto e misurato allo stesso modo. Per questo **ogni nodo calcola con esattamente lo stesso algoritmo** — riconoscimento dei run, dei pump e delle planate e gli sprint delle parti dalla 2 alla 6.",
    li: [
      "Sul codice sorgente, i modelli e le tabelle dell’analisi viene calcolata un’**impronta digitale**. Ogni nodo comunica la propria e ogni voce della rete la porta con sé.",
      "Quale versione vale è scritto in un **elenco firmato**. Una nuova versione viene annunciata con **7 giorni di anticipo**; in quel periodo tutti i nodi pre-calcolano in background e passano alla nuova lo stesso giorno. Durante un evento in corso non cambia nulla.",
      "Una voce calcolata con un’analisi diversa non conta più nelle classifiche comuni una volta finito il periodo di transizione.",
    ],
    p2: "Così nessuno può fare record con un riconoscimento più *generoso* — nemmeno per sbaglio.",
  },
  nodes: {
    h: "Nodi gestiti da operatori diversi",
    p: "Un **nodo** è un server pumpfoil completo: database, analisi, account, classifiche. Ogni operatore — una federazione sportiva, un club, un fornitore di app — gestisce il proprio.",
    li: [
      "Ogni rider ha **esattamente un nodo di casa**. Lì arrivano le sue registrazioni, lì vengono analizzate e lì restano i dati grezzi. **I dati GPS grezzi e i valori di accelerazione non lasciano mai il nodo di casa.**",
      "Quali server fanno parte della rete è scritto in un **elenco dei server firmato**. È valido solo con le firme di 2 delle 3 chiavi radice, custodite offline da custodi separati. Un server che fornisce dati senza senso viene escluso tramite la lista di blocco — per intero.",
      "Ogni operatore è responsabile dei propri rider, anche ai sensi del GDPR. Non c’è un database centrale né un back end comune per gli account.",
    ],
  },
  rest: {
    h: "Collegamento via REST: l’app resta, il nodo calcola",
    p: "Non tutti i fornitori vogliono un proprio front end web. Un’app di allenamento ha i suoi rider, il suo design, la sua integrazione con gli orologi — e deve comunque poter partecipare. A questo serve l’**interfaccia REST** del nodo:",
    li: [
      "L’app invia la registrazione (FIT, GPX o TCX) al **proprio nodo**.",
      "Il nodo **la analizza** — con lo stesso riconoscimento di ogni altro nodo — e restituisce run, distanze, pump e sprint.",
      "Se il rider ha dato il consenso, il nodo **trasmette** i risultati alla rete: firmati, secondo le sue impostazioni di privacy, e con marcatori di cancellazione quando elimina qualcosa.",
    ],
    p2: "L’app quindi non deve né ricostruire l’analisi né parlare il protocollo della rete. Resta quello che è; analisi e rete sono compito del nodo. Un nodo può anche girare **headless** — senza alcun sito web pubblico, solo con l’interfaccia.",
  },
  consent: {
    h: "Niente senza consenso",
    p: "Nella rete va solo ciò che il rider autorizza esplicitamente. L’impostazione predefinita è: **non partecipare**.",
    li: [
      "**Livello 1:** dati chiave per sessione per le classifiche mondiali e il Performance Board.",
      "**Livello 2:** in più run, traccia e foto, visibili sui server partner.",
      "Luogo, ora di partenza esatta e frequenza cardiaca si possono disattivare singolarmente (la frequenza cardiaca è disattivata fin dall’inizio). Per i rider sotto i 16 anni non esce nulla.",
      "Una revoca ha effetto immediato: marcatori di cancellazione firmati ritirano i dati da tutti i server.",
    ],
  },
  next: {
    h: "Cosa viene dopo",
    p: "Nelle prossime parti: come i server si fidano l’uno dell’altro (firme, elenco dei server, chiavi radice), come i dati vengono inoltrati attraverso nodi che non sono partner diretti e come un server di riserva subentra quando un nodo cade.",
  },
  bild: {
    betreiber: "Operatore {x}", weitere: "altri operatori", app: "App {x}", rest: "API REST", knoten: "Nodo {x}",
    direkt: "Web · app · orologi", auswertung: "Analisi pumpfoil.org",
    legende: ["I dati grezzi restano all’operatore — si condividono solo i risultati.", "Ogni nodo calcola con la stessa analisi.", "Gli aggiornamenti sono versionati e distribuiti in anticipo a date fisse."],
    cap: "Ogni operatore gestisce il proprio nodo e ogni nodo calcola con la stessa analisi pumpfoil.org. Le app si collegano tramite l’API REST; il nodo fa l’analisi e comunica con la rete. Da pumpfoil.org non c’è nessuna app in mezzo: web, app e orologi parlano direttamente con il nodo.",
  },
  alt: {
    dream: "Il nostro sogno: tutte le piattaforme, una sola classifica. Il pump foil diventa decentralizzato.",
    email: "In una frase: come l’e-mail, ma per il pump foil. Fornitori diversi, una sola rete.",
    anyApp: "Classifiche comuni: usa qualsiasi app, entra in classifica insieme agli altri. Rider di piattaforme diverse in un’unica classifica.",
    nothingChanges: "Non cambia nulla finché non dici sì. Il tuo account, le tue app, le tue sessioni restano dove sono.",
    oneTick: "La tua scelta, livello 1: una spunta e sei in classifica — la finestra del consenso con livello 1 e livello 2.",
    gdpr: "I tuoi dati: il GDPR è complicato, noi te lo rendiamo facile. Niente viene condiviso senza il tuo sì.",
  },
};
export default t;
