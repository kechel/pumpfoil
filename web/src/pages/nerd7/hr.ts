import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "Federation: mnogo poslužitelja, jedna analiza — kako platforma postaje mreža";
const t: N7 = {
  back: "← 6. dio: Pumpe i klizanje",
  h1: "7. dio: Federation",
  subtitle: "Mnogo poslužitelja, jedna analiza — kako platforma postaje mreža",
  intro:
    "Dosad je sve išlo preko jednog jedinog poslužitelja: pumpfoil.org. To je praktično, ali ima kvaku: poslužitelj, ključevi i podaci vise na jednom mjestu. Ako ono padne, sve stane. A klub ili druga aplikacija koja se želi priključiti mora svoje vozače slati k nama. **Pumpfoil Federation** to okreće: pumpfoil.org više nije *ta* platforma, nego **prvi čvor** u mreži mnogih čvorova.",
  why: {
    h: "O čemu je riječ",
    p: "Jedan cilj stoji iznad svega: **zajednička ljestvica čiji su brojevi zaista usporedivi** — bez obzira na kojem poslužitelju netko vozi, s kojim satom i preko koje aplikacije snima. Uz to:",
    li: [
      "**Nema jedne točke kvara.** Ako poslužitelj padne, zajednica gubi jedan čvor, a ne mrežu.",
      "**Suverenitet podataka.** Podaci kluba ili pružatelja nalaze se na njegovu vlastitom poslužitelju, a ne kod nas.",
      "**Otvoreni kod.** Sve je na GitHubu pod licencom AGPL. Svaki čvor radi točno s tim kodom, a izmjene se moraju objaviti — baza koda ostaje jedna.",
    ],
  },
  algo: {
    h: "Ista analiza za sve",
    p: "Ljestvica je poštena samo ako se svaka vožnja prepoznaje i mjeri na isti način. Zato **svaki čvor računa s potpuno istim algoritmom** — prepoznavanje vožnji, pumpanja i klizanja te sprintovi iz dijelova 2 do 6.",
    li: [
      "Iz izvornog koda, modela i tablica analize izračunava se **otisak**. Svaki čvor ga prijavljuje, a svaki unos u mreži ga nosi sa sobom.",
      "Koja verzija vrijedi, piše na **potpisanom popisu**. Nova verzija najavljuje se **7 dana unaprijed**; za to vrijeme svi čvorovi unaprijed preračunavaju u pozadini i prebacuju se istog dana. Tijekom natjecanja koje je u tijeku ništa se ne mijenja.",
      "Unos izračunat drugom analizom nakon prijelaznog razdoblja više se ne računa u zajedničkim ljestvicama.",
    ],
    p2: "Tako nitko ne može postavljati rekorde *velikodušnijim* prepoznavanjem — čak ni slučajno.",
  },
  nodes: {
    h: "Čvorovi kod različitih operatora",
    p: "**Čvor** je potpuni pumpfoil-poslužitelj: baza podataka, analiza, računi, ljestvice. Svaki operator — savez, klub, pružatelj aplikacije — vodi svoj vlastiti.",
    li: [
      "Svaki vozač ima **točno jedan matični čvor**. Tamo stižu njegove snimke, tamo se analiziraju i tamo ostaju sirovi podaci. **Sirovi GPS podaci i vrijednosti ubrzanja nikad ne napuštaju matični čvor.**",
      "Koji poslužitelji pripadaju mreži, piše na **potpisanom popisu poslužitelja**. Vrijedi samo s potpisima 2 od 3 korijenska ključa, koje offline čuvaju odvojeni čuvari. Poslužitelj koji isporučuje besmislice uklanja se preko popisa blokiranih — u cijelosti.",
      "Svaki operator sam je odgovoran za svoje vozače, i prema GDPR-u (Općoj uredbi o zaštiti podataka). Ne postoji središnja baza podataka ni zajednički backend računa.",
    ],
  },
  rest: {
    h: "Povezivanje preko REST-a: aplikacija ostaje, čvor računa",
    p: "Ne želi svaki pružatelj vlastito web-sučelje. Aplikacija za trening ima svoje vozače, svoj dizajn, svoju vezu sa satovima — i ipak bi trebala moći sudjelovati. Za to služi **REST sučelje** čvora:",
    li: [
      "Aplikacija šalje snimku (FIT, GPX ili TCX) **svom vlastitom čvoru**.",
      "Čvor je **analizira** — istim prepoznavanjem kao svaki drugi čvor — i vraća vožnje, udaljenosti, pumpe i sprintove.",
      "Ako je vozač pristao, čvor **prenosi** rezultate u mrežu: potpisane, prema njegovim postavkama privatnosti i s oznakama brisanja kad nešto izbriše.",
    ],
    p2: "Aplikacija dakle ne mora ni ponovno graditi analizu ni govoriti mrežnim protokolom. Ostaje ono što jest; analizu i mrežu preuzima čvor. Čvor za to može raditi i **bez sučelja** (headless) — potpuno bez javne web-stranice, samo s API-jem.",
  },
  consent: {
    h: "Ništa bez pristanka",
    p: "U mrežu ide samo ono što vozač izričito odobri. Zadano je: **ne sudjelovati**.",
    li: [
      "**Razina 1:** pokazatelji po sesiji za svjetske ljestvice i Performance Board.",
      "**Razina 2:** dodatno vožnje, trag i fotografije, vidljivi na partnerskim poslužiteljima.",
      "Lokacija, točno vrijeme starta i puls mogu se zasebno isključiti (puls je isključen od početka). Za vozače mlađe od 16 godina ništa ne izlazi.",
      "Opoziv djeluje odmah: potpisane oznake brisanja povlače podatke natrag sa svih poslužitelja.",
    ],
  },
  next: {
    h: "Što slijedi",
    p: "U sljedećim dijelovima: kako poslužitelji vjeruju jedni drugima (potpisi, popis poslužitelja, korijenski ključevi), kako se podaci prosljeđuju preko čvorova koji nisu izravni partneri i kako zamjenski poslužitelj uskače kad čvor padne.",
  },
  bild: {
    betreiber: "Operator {x}", weitere: "drugi operatori", app: "Aplikacija {x}", rest: "REST API", knoten: "Čvor {x}",
    direkt: "Web · aplikacije · satovi", auswertung: "Analiza pumpfoil.org",
    legende: ["Sirovi podaci ostaju kod operatora — dijele se samo rezultati.", "Svaki čvor računa istom analizom.", "Ažuriranja analize imaju verzije i uvode se unaprijed na fiksne datume."],
    cap: "Svaki operator vodi svoj vlastiti čvor, a svaki čvor računa istom analizom pumpfoil.org. Aplikacije se povezuju preko REST API-ja, čvor analizira i komunicira s mrežom. Kod pumpfoil.org nema zasebne aplikacije između: web, aplikacije i satovi razgovaraju izravno s čvorom.",
  },
  alt: {
    dream: "Naš san: sve platforme, jedna ljestvica. Pumpfoiling postaje decentraliziran.",
    email: "U jednoj rečenici: kao e-pošta, samo za pumpfoiling. Različiti pružatelji, jedna mreža.",
    anyApp: "Zajedničke ljestvice: vozi s bilo kojom aplikacijom, natječi se zajedno. Vozači s različitih platformi na jednoj ljestvici.",
    nothingChanges: "Ništa se ne mijenja dok ne kažeš da. Tvoj račun, tvoje aplikacije, tvoje sesije ostaju gdje jesu.",
    oneTick: "Tvoj izbor, razina 1: jedna kvačica i na ljestvici si — dijalog pristanka s razinom 1 i razinom 2.",
    gdpr: "Tvoji podaci: GDPR je težak, mi smo ti ga olakšali. Ništa se ne dijeli bez tvog da.",
  },
};
export default t;
