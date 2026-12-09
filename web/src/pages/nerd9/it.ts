import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: due licenze Garmin, cosa entra nella rete e cosa mai";
const t: N9 = {
  back: "← Parte 8: Fiducia senza centro",
  h1: "Parte 9: Legal stuff",
  subtitle: "Due licenze Garmin, due regolamenti — cosa può entrare nella rete, cosa mai, e perché c’è un selettore",
  intro:
    "Gli orologi Garmin arrivano su pumpfoil.org per due strade. La nostra **app Connect IQ** registra sull’orologio e carica direttamente da noi tramite il telefono. Oppure un rider collega **Garmin Connect**, e Garmin ci invia il file attività della stessa uscita. Tecnicamente è la stessa uscita — giuridicamente sono due strade, ognuna con la propria licenza Garmin. Dalla parte 7 i risultati di un’uscita possono viaggiare verso altri server della rete. Questa parte spiega cosa significa per i dati Garmin.",
  wege: {
    h: "Due strade, due licenze",
    p: "Entrambe le licenze richiedono un’informativa sulla privacy, il consenso e la cancellazione su richiesta. La differenza sta in cosa dicono sulla trasmissione dei dati.",
    ciq: {
      titel: "Registrato dalla nostra app Connect IQ", tag: "partecipa", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Un’informativa sulla privacy che indica cosa raccogliamo, conserviamo e **trasmettiamo** (sezione I.a).",
        "La posizione solo dopo opt-in (I.c); i dati solo con il **consenso espresso e preventivo** del rider e solo per quello scopo (I.d).",
        "Nulla viene conservato dopo una revoca o una richiesta di cancellazione (I.d ii).",
      ],
    },
    gc: {
      titel: "Fornito da Garmin Connect", tag: "in sospeso", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "I dati dell’API solo per formattarli, mostrarli e usarli **nella nostra applicazione** (4.1).",
        "Nessuna interfaccia che passi i dati a **piattaforme di terzi** senza l’approvazione scritta di Garmin (5.2 o) — i server di altri gestori sono piattaforme di questo tipo.",
        "Ovunque i dati vengano mostrati o trasmessi, la fonte resta visibile: **Garmin [modello del dispositivo]** (6.4).",
      ],
    },
    frage:
      "Una frase della licenza Connect IQ lascia spazio all’interpretazione: vieta di vendere, affittare o trasferire dati sulle attività di un utente che **riceviamo da Garmin** (I.d iii). La leggiamo come riferita ai dati che Garmin fornisce — non a ciò che la nostra app registra sull’orologio, che la stessa licenza chiama dati inviati a noi e non a Garmin. Chiediamo a Garmin di confermarlo.",
  },
  daten: {
    h: "Cosa entra nella rete — e cosa mai",
    p: "Per sessione, e solo con l’opt-in del rider (parte 7). Accelerazione e registrazioni grezze non lasciano mai il nodo di casa ai livelli 1 e 2.",
    zeilen: [
      { stufe: "Livello 1", wer: "tutti i server partner", was: "Nome visualizzato, paese, foto profilo · ora di inizio (o solo l’ora piena) · sport, attrezzatura, nome del luogo se consentito, dispositivo · numeri dalla nostra analisi: run, distanza e tempo sul foil, velocità massima, run migliore, pump, sprint lanciati · un’immagine della forma dell’uscita senza mappa, coordinate né orari" },
      { stufe: "Livello 2", wer: "server scelti dal rider", was: "I run uno per uno · la traccia ridotta a 600 posizioni al massimo (al massimo 400 per run, con velocità), spostata lontano se il luogo è nascosto · frequenza cardiaca per punto solo con un permesso separato" },
      { stufe: "Mai", wer: "", was: "Accelerazione e altri dati grezzi dei sensori · il file FIT originale · la registrazione GPS a piena risoluzione · qualsiasi cosa per pubblicità, vendita di dati o addestramento di IA" },
    ],
    p2: "L’elenco esatto dei campi, con il codice che lo applica, è pubblico: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Finché Garmin non avrà deciso",
    li: [
      "Le attività da **Garmin Connect** restano su pumpfoil.org (e sul nostro server di riserva, stesso gestore). Non vanno ai server di altri gestori.",
      "Se **la nostra app** ha registrato anche la stessa uscita, la rete riceve invece i risultati di quella registrazione — calcolati e tenuti aggiornati accanto alla versione Garmin.",
      "Le **classifiche e i record locali** su pumpfoil.org usano la registrazione migliore, come prima.",
      "Il **Performance Board della rete** e gli **eventi globali** usano solo la versione che può essere condivisa — così ogni server mostra gli stessi numeri.",
      "I **file FIT che carichi tu** sono file tuoi: partecipano come qualsiasi altra registrazione.",
    ],
  },
  umschalter: {
    h: "Il selettore nei dettagli della sessione",
    p: "Se un’uscita esiste in entrambe le versioni e queste differiscono, la pagina della sessione mostra **Fonte dei dati: Garmin Connect / app Pumpfoil**. Qui conta la registrazione migliore; nella rete conta quella dell’app. Il selettore mostra entrambe, così nessuno si chiede perché altrove i numeri siano un po’ diversi.",
    beispiel: "Esempio di dicembre 2026: file Garmin 14 run, registrazione dell’app 13 run — stessa uscita, stesso rider.",
  },
  garmin: {
    h: "Cosa chiediamo a Garmin",
    p: "Chiediamo per iscritto due cose a Garmin: l’approvazione a includere le attività di Garmin Connect nello scambio, con il consenso del rider, l’indicazione della fonte e la cancellazione in tutta la rete — e la conferma che le registrazioni della nostra app possono essere condivise con consenso. Quando arriverà la risposta, un solo interruttore sul server cambierà le regole; non serve alcun aggiornamento dell’app.",
  },
  hinweis: "Non è una consulenza legale — è la nostra lettura dei contratti. Ogni clausola è citata con il numero di sezione in [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Orologio Garmin", app: "App Pumpfoil", appUnter: "Connect IQ · carica direttamente", gc: "Garmin Connect",
    gcUnter: "file attività da Garmin", server: "pumpfoil.org", netz: "Rete", teilt: "condiviso con consenso",
    bleibt: "resta finché Garmin decide", eigene: "se l’ha registrata anche l’app: quella versione",
    cap: "La stessa uscita può arrivare su pumpfoil.org per due strade. Le registrazioni della nostra app Connect IQ partecipano alla rete con il consenso del rider. Le attività da Garmin Connect restano su pumpfoil.org finché Garmin non avrà deciso — se la nostra app ha registrato la stessa uscita, la rete riceve invece quella versione.",
  },
};
export default t;
