import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Důvěra bez centra";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Důvěra bez centra: klíče, podepsaný seznam serverů a potvrzení";
const t: N8 = {
  back: "← Část 7: Federation",
  h1: "Část 8: Důvěra bez centra",
  subtitle: "Klíče, podepsaný seznam serverů a potvrzení — jak uzel ví, komu může věřit",
  intro:
    "Část 7 ukázala myšlenku: mnoho nezávislých serverů, jedno společné vyhodnocení. Z toho plyne otázka, kterou musí zodpovědět každá síť: **Komu uzel věří, když neexistuje žádné centrum?** Kdo se smí zapojit, čí čísla se počítají a jak uzel ví, že session opravdu pochází z domovského uzlu jezdce? Odpověď má tři části: každý uzel má **klíč**, **podepsaný seznam serverů** říká, které klíče patří do sítě, a každý záznam nese **potvrzení** svého domovského uzlu.",
  schluessel: {
    h: "Každý uzel má klíč",
    p: "Při zřízení si každý uzel vytvoří vlastní pár klíčů (**Ed25519**). Soukromý klíč nikdy neopustí server; veřejný klíč je jeho identitou v síti.",
    li: [
      "**Každý požadavek mezi servery je podepsaný** — s časem (±5 minut) a vázaný na příjemce; zapisující požadavky nelze zopakovat.",
      "I odmítnutí přicházejí podepsaná (zablokováno, není partner, na seznamu blokovaných). Poté se odesílatel ptá už jen jednou za 30 minut.",
      "Každý uzel zveřejňuje podepsaný **manifest**: provozovatel, kontakt pro ochranu osobních údajů, jurisdikce, země hostingu, nabízené úrovně a přijatá verze síťové dohody.",
    ],
  },
  liste: {
    h: "Seznam serverů a kořenové klíče",
    p: "Které klíče patří do sítě, stojí v **seznamu serverů**. Platí jen s podpisy **2 ze 3 kořenových klíčů**. Jejich soukromé části jsou uloženy offline u oddělených správců, veřejné části jsou pevně v kódu — každý uzel tak seznam ověřuje sám a nikdo nemusí věřit žádnému serveru pro stahování.",
    li: [
      "Seznam je **adresář** (server, klíč, provozovatel, země, hash manifestu) a **seznam blokovaných**.",
      "Aktuální seznam nahradí jen **vyšší verze** — starý seznam nelze znovu nasadit.",
      "Uvedený server je přijat jen se **svým** uvedeným klíčem.",
      "Zablokovaný server už nic nedostává ani nedodává, ani přes jiné uzly, a jeho data se všude smažou.",
    ],
    p2: "Proč 2 ze 3? Jediný ztracený nebo ukradený klíč nic nezpůsobí: sám nemůže podepsat žádný seznam ani zabránit síti podepsat nový.",
  },
  arbeit: {
    h: "Pracovní klíč pro rutinu",
    p: "Kořenové klíče se používají co nejméně. Každodenní dokumenty — **verze vyhodnocení** z části 7 a uvolněné verze kódu — podepisuje **pracovní klíč**. Dosazují ho kořenové klíče v seznamu serverů, jen pro tento účel, a jen ony ho mohou vyměnit nebo odebrat. Když je odebrán nebo vyprší, jeho dokumenty okamžitě přestávají platit.",
  },
  relay: {
    h: "Předávání dál — bez nutnosti věřit poslovi",
    p: "Ne každý uzel je přímým partnerem každého jiného. Data proto cestují i **přes uzly mezi nimi** (relay). Fígl: poslovi není třeba věřit.",
    li: [
      "**Domovský uzel podepíše každý záznam** (potvrzení). Uzly mezi nimi ho předávají beze změny — nemohou nic změnit ani podstrčit nic, co domovský uzel nepodepsal.",
      "Příjemce ověří podpis klíčem domovského uzlu **ze seznamu serverů**. Uloží záznam jen tehdy, když je potvrzení platné a říká, že jezdec sdílí v celé síti.",
      "Potvrzení znovu nasazené později nemá žádný účinek a dál se nepředává.",
      "Podrobnosti (úroveň 2) cestují jen přes spojení, kde obě strany povolují úroveň 2. Data akce pořádané v celé federaci jsou pro pořádající uzel **zapečetěná** (X25519, AES-GCM) — uzly mezi nimi je nemohou přečíst.",
      "Každých 6 hodin podepíše každý domovský uzel seznam toho, co má v síti. Co na něm není, příjemci smažou; bez platného seznamu po dobu 7 dní data tohoto domovského uzlu zmizí.",
    ],
    p2: "Každý provozovatel rozhoduje za svůj uzel, zda data ostatních vůbec předává dál, a může nějaký uzel zcela zablokovat.",
  },
  loeschen: {
    h: "Mazání cestuje také",
    p: "Co bylo předáno dál, musí jít vzít zpět. Proto mazání putuje stejnými cestami jako data:",
    li: [
      "Když jezdec smaže session, odvolá souhlas nebo smaže svůj účet, pošle domovský uzel **podepsané značky smazání**.",
      "Cestují stejnou cestou jako data — kopie obvykle během několika minut všude zmizí.",
      "Značky smazání se přijímají jen s potvrzením domovského uzlu, a to přesně pro tento druh smazání.",
    ],
  },
  next: {
    h: "Co bude dál",
    p: "V části 9: co se stane, když uzel vypadne — jak náhradní server téhož provozovatele drží běžící kopii a zaskočí a jak ho hodinky a aplikace samy najdou.",
  },
  bild: {
    wurzeln: "Kořenové klíče", zweiVonDrei: "podepisují 2 ze 3 · uloženy offline", liste: "Seznam serverů", listeInhalt: "uzly · klíče · provozovatelé · blokace",
    arbeit: "Pracovní klíč", arbeitInhalt: "verze vyhodnocení · vydání", heimat: "Domovský uzel", weiter: "Uzel mezi nimi",
    empfaenger: "Přijímající uzel", signiert: "podepíše záznam", unveraendert: "předá dál beze změny", prueft: "ověří podpis",
    schluesselVon: "klíč domovského uzlu", links: "Kdo patří do sítě", rechts: "Jak data cestují", cap:
      "Vlevo: kořenové klíče podepisují seznam serverů, který uvádí každý uzel s jeho klíčem; pro rutinní dokumenty dosazují pracovní klíč. Vpravo: domovský uzel podepíše každý záznam, uzly mezi nimi ho předají beze změny a příjemce ověří podpis klíčem domovského uzlu ze seznamu serverů.",
  },
  g: {
    knoten: "Uzel {x}", anfrage: "Požadavek", zeit: "čas ±5 min", an: "pro: uzel B",
    signatur: "podpis A", privat: "soukromý klíč zůstává zde", prueft: "ověří veřejným klíčem A", wiederholt: "stejný požadavek znovu → odmítnut",
    version: "Verze", server: "Server", schluessel: "Klíč", betreiber: "Provozovatel",
    land: "Země", gesperrt: "zablokován", signaturen: "podpisy", alt: "starší",
    neu: "novější", nurHoeher: "aktuální nahradí jen vyšší verze", selten: "zřídka · offline", setztEin: "dosazuje · účel · platnost do",
    routine: "podepisuje rutinu", fassung: "Verze vyhodnocení", freigabe: "Uvolněná verze kódu", entzogen: "odebrán → dokumenty neplatné",
    gastgeber: "Pořadatel", versiegelt: "zapečetěno pro pořadatele", kannNicht: "nemůže číst", oeffnet: "otevře a vyhodnotí",
    loescht: "Jezdec maže", marke: "podepsaná značka smazání", weg: "kopie smazána", minuten: "obvykle během minut",
    cap1: "Každý požadavek nese čas, příjemce a podpis odesílatele. Příjemce ho ověří veřejným klíčem odesílatele; požadavek přehraný podruhé je odmítnut.",
    cap2: "Seznam serverů uvádí každý uzel s jeho klíčem, provozovatelem a zemí, a navíc ty zablokované. Potřebuje 2 ze 3 kořenových podpisů a aktuální seznam nahradí jen vyšší verze.",
    cap3: "Kořenové klíče jednou dosadí pracovní klíč, pro určitý účel a na určitou dobu. Ten podepisuje rutinu; když je odebrán nebo vyprší, jeho dokumenty okamžitě přestávají platit.",
    cap4: "Data akce jsou zapečetěná pro pořádající uzel. Uzly mezi nimi zapečetěný balíček předávají dál, ale nemohou ho otevřít.",
    cap5: "Smazání cestuje jako podepsaná značka stejnými cestami jako data — kopie všude zmizí.",
  },
};
export default t;
