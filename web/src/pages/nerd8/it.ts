import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Fiducia senza centro";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Fiducia senza centro: chiavi, un elenco dei server firmato e ricevute";
const t: N8 = {
  back: "← Parte 7: La Federation",
  h1: "Parte 8: Fiducia senza centro",
  subtitle: "Chiavi, un elenco dei server firmato e ricevute — come un nodo sa a chi credere",
  intro:
    "La parte 7 ha mostrato l’idea: tanti server indipendenti, un’unica analisi comune. Ne nasce una domanda a cui ogni rete deve rispondere: **senza un server centrale, a chi crede un nodo?** Chi può entrare, quali numeri contano, e come fa un nodo a essere sicuro che una sessione arrivi davvero dal nodo di casa del rider? La risposta ha tre parti: ogni nodo ha una **chiave**, un **elenco dei server firmato** dice quali chiavi appartengono alla rete, e ogni voce porta una **ricevuta** del suo nodo di casa.",
  schluessel: {
    h: "Ogni nodo ha una chiave",
    p: "Quando viene configurato, ogni nodo genera la propria coppia di chiavi (**Ed25519**). La chiave privata non lascia mai il server; quella pubblica è la sua identità nella rete.",
    li: [
      "**Ogni richiesta tra server è firmata** — con l’ora (±5 minuti), legata al server destinatario; le richieste di scrittura non possono essere ripetute.",
      "Anche i rifiuti tornano firmati (bloccato, non partner, nella lista di blocco). Dopo, il mittente richiede solo ogni 30 minuti.",
      "Ogni nodo pubblica un **manifesto** firmato: operatore, contatto per la privacy, giurisdizione, paese di hosting, livelli offerti e la versione dell’accordo di rete che ha accettato.",
    ],
  },
  liste: {
    h: "L’elenco dei server e le chiavi radice",
    p: "Quali chiavi appartengono alla rete è scritto nell’**elenco dei server**. È valido solo con le firme di **2 delle 3 chiavi radice**. Le loro parti private sono custodite offline da custodi separati, le parti pubbliche sono integrate nel codice — così ogni nodo verifica l’elenco da sé, nessuno deve fidarsi di un server di download.",
    li: [
      "L’elenco è una **directory** (server, chiave, operatore, paese, hash del manifesto) e una **lista di blocco**.",
      "Solo una **versione più alta** sostituisce quella attuale — un elenco vecchio non può essere reintrodotto.",
      "Un server elencato viene accettato solo con la **sua** chiave elencata.",
      "Un server bloccato non riceve e non fornisce più nulla, nemmeno tramite altri nodi, e i suoi dati vengono cancellati ovunque.",
    ],
    p2: "Perché 2 su 3? Una singola chiave persa o rubata non rompe nulla: da sola non può firmare un elenco né impedire alla rete di firmarne uno nuovo.",
  },
  arbeit: {
    h: "Una chiave operativa per la routine",
    p: "Le chiavi radice si usano il meno possibile. I documenti di tutti i giorni — le **versioni dell’analisi** della parte 7 e le versioni del codice rilasciate — li firma una **chiave operativa**. Le radici la nominano nell’elenco dei server, solo per questo scopo, e solo loro possono sostituirla o revocarla. Se viene revocata o scade, i suoi documenti smettono subito di valere.",
  },
  relay: {
    h: "Inoltrare i dati — senza doversi fidare del messaggero",
    p: "Non tutti i nodi sono partner diretti di tutti gli altri. Per questo i dati viaggiano anche **attraverso nodi intermedi** (relay). Il trucco: del messaggero non serve fidarsi.",
    li: [
      "Il **nodo di casa firma ogni voce** (una ricevuta). I nodi intermedi la inoltrano invariata — non possono modificarla né infilare nulla che il nodo di casa non abbia firmato.",
      "Il destinatario verifica la firma con la chiave del nodo di casa **presa dall’elenco dei server**. Salva una voce solo se la ricevuta è valida e dice che il rider la condivide in tutta la rete.",
      "Una ricevuta reintrodotta più tardi resta senza effetto e non viene inoltrata.",
      "I dettagli (livello 2) viaggiano solo su collegamenti in cui entrambe le parti permettono il livello 2. I dati di un evento a livello di tutta la Federation sono **sigillati** per il nodo che lo ospita (X25519, AES-GCM) — i nodi intermedi non possono leggerli.",
      "Ogni 6 ore ogni nodo di casa firma un elenco di ciò che ha nella rete. Ciò che non c’è, i destinatari lo cancellano; senza un elenco valido da 7 giorni, i dati di quel nodo di casa spariscono.",
    ],
    p2: "Ogni operatore decide per il proprio nodo se inoltrare o meno i dati degli altri, e può bloccare del tutto un nodo.",
  },
  loeschen: {
    h: "Anche la cancellazione viaggia",
    p: "Ciò che è stato inoltrato deve poter essere ritirato. Per questo la cancellazione segue le stesse strade dei dati:",
    li: [
      "Se un rider cancella una sessione, revoca il consenso o elimina l’account, il nodo di casa invia **marcatori di cancellazione firmati**.",
      "Viaggiano sulla stessa strada dei dati — di solito le copie spariscono ovunque nel giro di pochi minuti.",
      "I marcatori di cancellazione vengono accettati solo con una ricevuta del nodo di casa, proprio per quel tipo di cancellazione.",
    ],
  },
  next: {
    h: "Cosa viene dopo",
    p: "Nella parte 9: cosa succede quando un nodo cade — come un server di riserva dello stesso operatore tiene una copia aggiornata e subentra, e come orologi e app lo trovano da soli.",
  },
  bild: {
    wurzeln: "Chiavi radice", zweiVonDrei: "2 su 3 firmano · custodite offline", liste: "Elenco dei server", listeInhalt: "nodi · chiavi · operatori · blocchi",
    arbeit: "Chiave operativa", arbeitInhalt: "versioni dell’analisi · rilasci", heimat: "Nodo di casa", weiter: "Nodo intermedio",
    empfaenger: "Nodo destinatario", signiert: "firma la voce", unveraendert: "la inoltra invariata", prueft: "verifica la firma",
    schluesselVon: "chiave del nodo di casa", links: "Chi fa parte della rete", rechts: "Come viaggiano i dati", cap:
      "A sinistra: le chiavi radice firmano l’elenco dei server, che nomina ogni nodo con la sua chiave; per i documenti di routine nominano una chiave operativa. A destra: il nodo di casa firma ogni voce, i nodi intermedi la inoltrano invariata, il destinatario verifica la firma con la chiave del nodo di casa presa dall’elenco dei server.",
  },
  g: {
    knoten: "Nodo {x}", anfrage: "Richiesta", zeit: "ora ±5 min", an: "a: nodo B", signatur: "firma di A",
    privat: "la chiave privata resta qui", prueft: "verifica con chiave pubblica di A", wiederholt: "richiesta ripetuta → rifiutata",
    version: "Versione", server: "Server", schluessel: "Chiave", betreiber: "Operatore", land: "Paese", gesperrt: "bloccato",
    signaturen: "firme", alt: "più vecchia", neu: "più recente", nurHoeher: "solo una versione più alta sostituisce l’attuale",
    selten: "di rado · offline", setztEin: "nomina · scopo · valida fino al", routine: "firma la routine",
    fassung: "Versione dell’analisi", freigabe: "Versione di codice rilasciata", entzogen: "revocata → documenti non validi",
    gastgeber: "Nodo ospitante", versiegelt: "sigillato per l’ospitante", kannNicht: "non può leggerlo", oeffnet: "apre e analizza",
    loescht: "Il rider cancella", marke: "marcatore firmato", weg: "copia cancellata", minuten: "di solito in pochi minuti",
    cap1: "Ogni richiesta porta l’ora, il destinatario e la firma del mittente. Il destinatario la verifica con la chiave pubblica del mittente; una richiesta rimandata una seconda volta viene rifiutata.",
    cap2: "L’elenco dei server nomina ogni nodo con la sua chiave, l’operatore e il paese, più quelli bloccati. Servono 2 delle 3 firme radice, e solo una versione più alta sostituisce l’attuale.",
    cap3: "Le chiavi radice nominano la chiave operativa una volta, per uno scopo e un periodo. Firma la routine; se viene revocata o scade, i suoi documenti smettono subito di valere.",
    cap4: "I dati dell’evento sono sigillati per il nodo che lo ospita. I nodi intermedi inoltrano il pacchetto sigillato, ma non possono aprirlo.",
    cap5: "Una cancellazione viaggia come marcatore firmato sulle stesse strade dei dati — le copie spariscono ovunque.",
  },
};
export default t;
