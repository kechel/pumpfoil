import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: dvije Garmin licence, što ide u mrežu, a što nikada";
const t: N9 = {
  back: "← 8. dio: Povjerenje bez središta",
  h1: "9. dio: Legal stuff",
  subtitle: "Dvije Garmin licence, dva skupa pravila — što smije u mrežu, što nikada i zašto postoji preklopnik",
  intro:
    "Garmin satovi stižu na pumpfoil.org na dva načina. Naša vlastita **Connect IQ aplikacija** snima na satu i preko mobitela šalje podatke izravno nama. Ili vozač poveže **Garmin Connect**, a Garmin nam pošalje datoteku aktivnosti iste vožnje. Tehnički je to ista vožnja — pravno su to dva različita puta, svaki pod vlastitom Garmin licencom. Od 7. dijela rezultati vožnje mogu putovati na druge poslužitelje mreže. Ovdje piše što to znači za Garmin podatke.",
  wege: {
    h: "Dva puta, dvije licence",
    p: "Obje licence traže pravila privatnosti, pristanak i brisanje na zahtjev. Razlika je u tome što kažu o prosljeđivanju podataka.",
    ciq: {
      titel: "Snimljeno našom Connect IQ aplikacijom", tag: "sudjeluje", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Pravila privatnosti koja navode što prikupljamo, čuvamo i **prosljeđujemo** (odjeljak I.a).",
        "Lokacija tek nakon izričitog uključivanja (I.c); podaci samo uz **izričiti prethodni pristanak** vozača i samo u tu svrhu (I.d).",
        "Nakon povlačenja pristanka ili zahtjeva za brisanje ništa se ne čuva (I.d ii).",
      ],
    },
    gc: {
      titel: "Dostavljeno putem Garmin Connecta", tag: "na čekanju", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Podaci iz API-ja samo za oblikovanje, prikaz i korištenje **u našoj vlastitoj aplikaciji** (4.1).",
        "Nikakvo sučelje koje podatke prosljeđuje **platformama trećih strana** bez Garminova pisanog odobrenja (5.2 o) — poslužitelji drugih operatera takve su platforme.",
        "Gdje god se podaci prikazuju ili prosljeđuju, izvor ostaje vidljiv: **Garmin [model uređaja]** (6.4).",
      ],
    },
    frage:
      "Jedna rečenica Connect IQ licence otvorena je tumačenju: zabranjuje prodaju, iznajmljivanje ili prijenos podataka o aktivnostima korisnika koje **primamo od Garmina** (I.d iii). Mi to čitamo kao podatke koje dostavlja Garmin — ne ono što naša vlastita aplikacija snima na satu, a što ista licenca naziva podacima poslanima nama, a ne Garminu. Molimo Garmin da to potvrdi.",
  },
  daten: {
    h: "Što ide u mrežu — a što nikada",
    p: "Po sesiji i samo uz vozačev pristanak (7. dio). Akcelerometar i izvorne snimke nikada ne napuštaju matični poslužitelj na razini 1 ili 2.",
    zeilen: [
      { stufe: "Razina 1", wer: "svi partnerski poslužitelji", was: "Prikazno ime, zemlja, profilna slika · vrijeme početka (ili samo puni sat) · sport, oprema, naziv mjesta ako je dopušteno, uređaj · brojke iz naše vlastite analize: vožnje, udaljenost i vrijeme na foilu, najveća brzina, najbolja vožnja, pumpanja, leteći sprintovi · slika oblika vožnje bez karte, koordinata i vremena" },
      { stufe: "Razina 2", wer: "poslužitelji koje vozač odabere", was: "Vožnje pojedinačno · trag prorijeđen na najviše 600 položaja (svaka vožnja najviše 400, s brzinom), daleko pomaknut ako je mjesto skriveno · puls po točki samo uz zasebno dopuštenje" },
      { stufe: "Nikada", wer: "", was: "Akcelerometar i drugi sirovi podaci senzora · izvorna FIT datoteka · GPS snimka u punoj rezoluciji · bilo što za oglašavanje, prodaju podataka ili treniranje umjetne inteligencije" },
    ],
    p2: "Točan popis polja, s kodom koji ga provodi, javan je: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Dok Garmin ne odluči",
    li: [
      "Aktivnosti iz **Garmin Connecta** ostaju na pumpfoil.org (i na našem vlastitom rezervnom poslužitelju, isti operater). Ne idu na poslužitelje drugih operatera.",
      "Ako je istu vožnju snimila i **naša vlastita aplikacija**, mreža umjesto toga dobiva rezultate te snimke — izračunate i ažurirane uz Garmin verziju.",
      "**Lokalne ljestvice i rekordi** na pumpfoil.org koriste bolju snimku, kao i dosad.",
      "**Performance Board cijele mreže** i **globalni događaji** koriste samo verziju koja se smije dijeliti — tako svaki poslužitelj prikazuje iste brojke.",
      "**FIT datoteke koje sam učitaš** tvoje su vlastite datoteke: sudjeluju kao i svaka druga snimka.",
    ],
  },
  umschalter: {
    h: "Preklopnik u detaljima sesije",
    p: "Ako vožnja postoji u obje verzije i one se razlikuju, stranica sesije prikazuje **Izvor podataka: Garmin Connect / Pumpfoil aplikacija**. Ovdje se računa bolja snimka; mreža računa snimku aplikacije. Preklopnik prikazuje obje, da se nitko ne pita zašto su brojke drugdje malo drukčije.",
    beispiel: "Primjer iz prosinca 2026.: Garmin datoteka 14 vožnji, snimka aplikacije 13 vožnji — ista vožnja, isti vozač.",
  },
  garmin: {
    h: "Što tražimo od Garmina",
    p: "Pisanim putem tražimo od Garmina dvije stvari: odobrenje da aktivnosti iz Garmin Connecta uključimo u razmjenu, uz vozačev pristanak, navođenje izvora i brisanje u cijeloj mreži — i potvrdu da snimke naše vlastite aplikacije smijemo dijeliti uz pristanak. Kad stigne odgovor, jedan jedini preklopnik na poslužitelju mijenja pravila; ažuriranje aplikacije nije potrebno.",
  },
  hinweis: "Nije pravni savjet — ovako mi čitamo ugovore. Svaka je odredba citirana s brojem odjeljka u [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin sat", app: "Pumpfoil aplikacija", appUnter: "Connect IQ · šalje izravno", gc: "Garmin Connect",
    gcUnter: "datoteka aktivnosti od Garmina", server: "pumpfoil.org", netz: "Mreža", teilt: "dijeli se uz pristanak",
    bleibt: "ostaje dok Garmin ne odluči", eigene: "ako ju je snimila i aplikacija: ta verzija",
    cap: "Ista vožnja može stići na pumpfoil.org na dva načina. Snimke naše Connect IQ aplikacije sudjeluju u mreži uz vozačev pristanak. Aktivnosti iz Garmin Connecta ostaju na pumpfoil.org dok Garmin ne odluči — ako je naša aplikacija snimila istu vožnju, mreža umjesto toga dobiva tu verziju.",
  },
};
export default t;
