import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Povjerenje bez središta";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Povjerenje bez središta: ključevi, potpisani popis poslužitelja i potvrde";
const t: N8 = {
  back: "← 7. dio: Federation",
  h1: "8. dio: Povjerenje bez središta",
  subtitle: "Ključevi, potpisani popis poslužitelja i potvrde — kako čvor zna kome može vjerovati",
  intro:
    "7. dio pokazao je ideju: mnogo neovisnih poslužitelja, jedna zajednička analiza. Iz toga slijedi pitanje na koje mora odgovoriti svaka mreža: **Kome čvor vjeruje ako nema središta?** Tko smije sudjelovati, čiji se brojevi računaju i kako čvor zna da sesija zaista dolazi s matičnog čvora vozača? Odgovor ima tri dijela: svaki čvor ima **ključ**, **potpisani popis poslužitelja** kaže koji ključevi pripadaju mreži, a svaki unos nosi **potvrdu** svog matičnog čvora.",
  schluessel: {
    h: "Svaki čvor ima ključ",
    p: "Pri postavljanju svaki čvor stvara vlastiti par ključeva (**Ed25519**). Privatni ključ nikad ne napušta poslužitelj; javni ključ njegov je identitet u mreži.",
    li: [
      "**Svaki zahtjev između poslužitelja je potpisan** — s vremenom (±5 minuta) i vezan uz primatelja; zahtjevi koji upisuju ne mogu se ponoviti.",
      "I odbijanja stižu potpisana (blokirano, nije partner, na popisu blokiranih). Nakon toga pošiljatelj pita samo još svakih 30 minuta.",
      "Svaki čvor objavljuje potpisani **manifest**: operator, kontakt za zaštitu podataka, jurisdikcija, zemlja hostinga, ponuđene razine i prihvaćena verzija mrežnog sporazuma.",
    ],
  },
  liste: {
    h: "Popis poslužitelja i korijenski ključevi",
    p: "Koji ključevi pripadaju mreži, piše na **popisu poslužitelja**. Vrijedi samo s potpisima **2 od 3 korijenska ključa**. Njihove privatne dijelove offline čuvaju odvojeni čuvari, javni dijelovi čvrsto su ugrađeni u kod — tako svaki čvor sam provjerava popis i nitko ne mora vjerovati poslužitelju za preuzimanje.",
    li: [
      "Popis je **imenik** (poslužitelj, ključ, operator, zemlja, hash manifesta) i **popis blokiranih**.",
      "Trenutačni popis zamjenjuje samo **viša verzija** — stari popis ne može se ponovno uvesti.",
      "Poslužitelj s popisa prihvaća se samo sa **svojim** navedenim ključem.",
      "Blokirani poslužitelj više ništa ne dobiva i ne isporučuje, ni preko drugih čvorova, a njegovi se podaci posvuda brišu.",
    ],
    p2: "Zašto 2 od 3? Jedan izgubljeni ili ukradeni ključ ne može ništa pokvariti: sam ne može potpisati popis niti spriječiti mrežu da potpiše novi.",
  },
  arbeit: {
    h: "Radni ključ za rutinu",
    p: "Korijenski ključevi koriste se što je rjeđe moguće. Svakodnevne dokumente — **verzije analize** iz 7. dijela i odobrene verzije koda — potpisuje **radni ključ**. Postavljaju ga korijenski ključevi na popisu poslužitelja, samo za tu svrhu, i samo ga oni mogu zamijeniti ili opozvati. Ako je opozvan ili istekne, njegovi dokumenti odmah prestaju vrijediti.",
  },
  relay: {
    h: "Prosljeđivanje — bez potrebe da se vjeruje glasniku",
    p: "Nije svaki čvor izravni partner svakog drugog. Zato podaci putuju i **preko čvorova između** (relay). Trik: glasniku ne treba vjerovati.",
    li: [
      "**Matični čvor potpisuje svaki unos** (potvrda). Čvorovi između prosljeđuju ga nepromijenjenog — ne mogu ništa promijeniti ni ubaciti ništa što matični čvor nije potpisao.",
      "Primatelj provjerava potpis ključem matičnog čvora **s popisa poslužitelja**. Unos sprema samo ako je potvrda valjana i kaže da vozač dijeli u cijeloj mreži.",
      "Potvrda ponovno uvedena kasnije nema učinka i ne prosljeđuje se dalje.",
      "Detalji (razina 2) putuju samo vezama na kojima obje strane dopuštaju razinu 2. Podaci natjecanja na razini cijele federacije **zapečaćeni** su za čvor domaćina (X25519, AES-GCM) — čvorovi između ih ne mogu pročitati.",
      "Svakih 6 sati svaki matični čvor potpisuje popis onoga što ima u mreži. Što nije na njemu, primatelji brišu; bez valjanog popisa 7 dana podaci tog matičnog čvora nestaju.",
    ],
    p2: "Svaki operator za svoj čvor odlučuje hoće li uopće prosljeđivati podatke drugih i može neki čvor potpuno blokirati.",
  },
  loeschen: {
    h: "I brisanje putuje",
    p: "Ono što je proslijeđeno mora se moći povući. Zato brisanje ide istim putovima kao podaci:",
    li: [
      "Ako vozač izbriše sesiju, opozove pristanak ili izbriše račun, matični čvor šalje **potpisane oznake brisanja**.",
      "One putuju istim putem kao podaci — kopije obično posvuda nestanu u roku od nekoliko minuta.",
      "Oznake brisanja prihvaćaju se samo s potvrdom matičnog čvora, i to točno za tu vrstu brisanja.",
    ],
  },
  next: {
    h: "Što slijedi",
    p: "U 9. dijelu: što se događa kad čvor padne — kako zamjenski poslužitelj istog operatora drži aktivnu kopiju i uskače te kako ga satovi i aplikacije sami pronalaze.",
  },
  bild: {
    wurzeln: "Korijenski ključevi", zweiVonDrei: "potpisuju 2 od 3 · čuvaju se offline", liste: "Popis poslužitelja", listeInhalt: "čvorovi · ključevi · operatori · blokade",
    arbeit: "Radni ključ", arbeitInhalt: "verzije analize · izdanja", heimat: "Matični čvor", weiter: "Čvor između",
    empfaenger: "Čvor primatelja", signiert: "potpisuje unos", unveraendert: "prosljeđuje nepromijenjeno", prueft: "provjerava potpis",
    schluesselVon: "ključ matičnog čvora", links: "Tko pripada mreži", rechts: "Kako podaci putuju", cap:
      "Lijevo: korijenski ključevi potpisuju popis poslužitelja koji navodi svaki čvor s njegovim ključem; za rutinske dokumente postavljaju radni ključ. Desno: matični čvor potpisuje svaki unos, čvorovi između prosljeđuju ga nepromijenjenog, a primatelj provjerava potpis ključem matičnog čvora s popisa poslužitelja.",
  },
  g: {
    knoten: "Čvor {x}", anfrage: "Zahtjev", zeit: "vrijeme ±5 min", an: "za: čvor B",
    signatur: "potpis A", privat: "privatni ključ ostaje ovdje", prueft: "provjerava javnim ključem A", wiederholt: "isti zahtjev ponovno → odbijen",
    version: "Verzija", server: "Poslužitelj", schluessel: "Ključ", betreiber: "Operator",
    land: "Zemlja", gesperrt: "blokiran", signaturen: "potpisi", alt: "starija",
    neu: "novija", nurHoeher: "trenutačnu zamjenjuje samo viša verzija", selten: "rijetko · offline", setztEin: "postavlja · svrha · vrijedi do",
    routine: "potpisuje rutinu", fassung: "Verzija analize", freigabe: "Odobrena verzija koda", entzogen: "opozvan → dokumenti nevažeći",
    gastgeber: "Čvor domaćin", versiegelt: "zapečaćeno za domaćina", kannNicht: "ne može pročitati", oeffnet: "otvara i ocjenjuje",
    loescht: "Vozač briše", marke: "potpisana oznaka brisanja", weg: "kopija izbrisana", minuten: "obično u roku od minuta",
    cap1: "Svaki zahtjev nosi vrijeme, primatelja i potpis pošiljatelja. Primatelj ga provjerava javnim ključem pošiljatelja; zahtjev ponovljen drugi put se odbija.",
    cap2: "Popis poslužitelja navodi svaki čvor s njegovim ključem, operatorom i zemljom, kao i blokirane. Potrebna su mu 2 od 3 korijenska potpisa, a trenutačni popis zamjenjuje samo viša verzija.",
    cap3: "Korijenski ključevi jednom postavljaju radni ključ, za određenu svrhu i razdoblje. On potpisuje rutinu; ako je opozvan ili istekne, njegovi dokumenti odmah prestaju vrijediti.",
    cap4: "Podaci natjecanja zapečaćeni su za čvor domaćina. Čvorovi između prosljeđuju zapečaćeni paket dalje, ali ga ne mogu otvoriti.",
    cap5: "Brisanje putuje kao potpisana oznaka istim putovima kao podaci — kopije posvuda nestaju.",
  },
};
export default t;
