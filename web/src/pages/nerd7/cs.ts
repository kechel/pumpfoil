import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "Federation: mnoho serverů, jedno vyhodnocení — jak se z platformy stává síť";
const t: N7 = {
  back: "← Část 6: Pumpy a klouzání",
  h1: "Část 7: Federation",
  subtitle: "Mnoho serverů, jedno vyhodnocení — jak se z platformy stává síť",
  intro:
    "Dosud všechno běželo přes jediný server: pumpfoil.org. Je to pohodlné, ale má to háček: server, klíče i data visí na jednom místě. Když vypadne, stojí všechno. A klub nebo jiná aplikace, která se chce přidat, musí své jezdce posílat k nám. **Pumpfoil Federation** to obrací: pumpfoil.org už není *ta* platforma, ale **první uzel** v síti mnoha uzlů.",
  why: {
    h: "O co jde",
    p: "Jeden cíl stojí nade vším: **společný žebříček, jehož čísla jsou opravdu srovnatelná** — bez ohledu na to, na jakém serveru kdo jezdí, s jakými hodinkami a přes jakou aplikaci. K tomu navíc:",
    li: [
      "**Žádné jediné místo selhání.** Když vypadne server, komunita přijde o jeden uzel, ne o síť.",
      "**Datová suverenita.** Data klubu nebo poskytovatele leží na jeho vlastním serveru, ne u nás.",
      "**Otevřený kód.** Vše je na GitHubu pod licencí AGPL. Každý uzel běží přesně s tímto kódem a změny se musí zveřejnit — kódová základna zůstává jedna.",
    ],
  },
  algo: {
    h: "Stejné vyhodnocení pro všechny",
    p: "Žebříček je férový jen tehdy, když je každá jízda rozpoznána a změřena stejně. Proto **každý uzel počítá s přesně stejným algoritmem** — rozpoznávání jízd, pumpů a klouzání a sprinty z částí 2 až 6.",
    li: [
      "Ze zdrojového kódu, modelů a tabulek vyhodnocení se počítá **otisk**. Každý uzel ho hlásí a každý záznam v síti ho nese s sebou.",
      "Která verze platí, stojí v **podepsaném seznamu**. Nová verze se ohlašuje **7 dní předem**; během té doby všechny uzly přepočítávají na pozadí a přepnou ve stejný den. Během probíhající akce se nikdy nic nemění.",
      "Záznam spočítaný jiným vyhodnocením se po přechodném období ve společných žebříčcích nepočítá.",
    ],
    p2: "Nikdo tak nemůže vytvářet rekordy *velkorysejším* rozpoznáváním — ani omylem.",
  },
  nodes: {
    h: "Uzly u různých provozovatelů",
    p: "**Uzel** je kompletní pumpfoilový server: databáze, vyhodnocení, účty, žebříčky. Každý provozovatel — svaz, klub, poskytovatel aplikace — provozuje svůj vlastní.",
    li: [
      "Každý jezdec má **právě jeden domovský uzel**. Tam přicházejí jeho záznamy, tam se vyhodnocují a tam zůstávají surová data. **Surová data GPS a hodnoty zrychlení domovský uzel nikdy neopouštějí.**",
      "Které servery patří do sítě, stojí v **podepsaném seznamu serverů**. Platí jen s podpisy 2 ze 3 kořenových klíčů, které jsou uloženy offline u oddělených správců. Server, který dodává nesmysly, je vyřazen přes seznam blokovaných — celý.",
      "Každý provozovatel odpovídá za své jezdce sám, i podle GDPR. Neexistuje žádná centrální databáze ani společný backend účtů.",
    ],
  },
  rest: {
    h: "Napojení přes REST: aplikace zůstává, uzel počítá",
    p: "Ne každý poskytovatel chce vlastní webové rozhraní. Tréninková aplikace má své jezdce, svůj design, své napojení na hodinky — a přesto by se měla moct zapojit. K tomu slouží **rozhraní REST** uzlu:",
    li: [
      "Aplikace pošle záznam (FIT, GPX nebo TCX) do **svého vlastního uzlu**.",
      "Uzel ho **vyhodnotí** — stejným rozpoznáváním jako každý jiný uzel — a vrátí jízdy, vzdálenosti, pumpy a sprinty.",
      "Pokud jezdec souhlasil, uzel výsledky **předá** do sítě: podepsané, podle jeho nastavení soukromí a se značkami smazání, když něco smaže.",
    ],
    p2: "Aplikace tedy nemusí ani znovu stavět analýzu, ani mluvit síťovým protokolem. Zůstává tím, čím je; vyhodnocení a síť obstará uzel. Uzel k tomu může běžet i **bez rozhraní** (headless) — úplně bez veřejného webu, jen s rozhraním API.",
  },
  consent: {
    h: "Nic bez souhlasu",
    p: "Do sítě jde jen to, co jezdec výslovně uvolní. Výchozí stav je: **neúčastnit se**.",
    li: [
      "**Úroveň 1:** ukazatele za každou session pro celosvětové žebříčky a Performance Board.",
      "**Úroveň 2:** navíc jízdy, trasa a fotky, viditelné na partnerských serverech.",
      "Místo, přesný čas startu a tep lze vypnout jednotlivě (tep je vypnutý od začátku). U jezdců mladších 16 let neodchází nic.",
      "Odvolání platí okamžitě: podepsané značky smazání stáhnou data zpět ze všech serverů.",
    ],
  },
  next: {
    h: "Co bude dál",
    p: "V dalších částech: jak si servery navzájem důvěřují (podpisy, seznam serverů, kořenové klíče), jak se data předávají přes uzly, které nejsou přímými partnery, a jak zaskočí náhradní server, když uzel vypadne.",
  },
  bild: {
    betreiber: "Provozovatel {x}", weitere: "další provozovatelé", app: "Aplikace {x}", rest: "REST API", knoten: "Uzel {x}",
    direkt: "Web · aplikace · hodinky", auswertung: "Vyhodnocení pumpfoil.org",
    legende: ["Surová data zůstávají u provozovatele — sdílí se jen výsledky.", "Každý uzel počítá se stejným vyhodnocením.", "Aktualizace vyhodnocení mají verze a nasazují se předem k pevným datům."],
    cap: "Každý provozovatel provozuje svůj vlastní uzel a každý uzel počítá se stejným vyhodnocením pumpfoil.org. Aplikace se napojují přes REST API, uzel vyhodnocuje a komunikuje se sítí. U pumpfoil.org není mezi tím žádná zvláštní aplikace: web, aplikace a hodinky mluví přímo s uzlem.",
  },
  alt: {
    dream: "Náš sen: všechny platformy, jeden žebříček. Pumpfoiling se decentralizuje.",
    email: "Jednou větou: jako e-mail, jen pro pumpfoiling. Různí poskytovatelé, jedna síť.",
    anyApp: "Společné žebříčky: jezdi s jakoukoli aplikací, hodnoť se společně. Jezdci z různých platforem v jednom žebříčku.",
    nothingChanges: "Nic se nezmění, dokud neřekneš ano. Tvůj účet, tvoje aplikace, tvoje sessions zůstávají, kde jsou.",
    oneTick: "Tvoje volba, úroveň 1: jedno zaškrtnutí a jsi v žebříčku — dialog souhlasu s úrovní 1 a úrovní 2.",
    gdpr: "Tvoje data: GDPR je složité, my ti to usnadníme. Bez tvého ano se nic nesdílí.",
  },
};
export default t;
