import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: dvě licence Garmin, co jde do sítě a co nikdy";

const t: N9 = {
  back: "← Část 8: Důvěra bez centra",
  h1: "Část 9: Legal stuff",
  subtitle: "Dvě licence Garmin, dvě sady pravidel — co smí do sítě, co nikdy a proč existuje přepínač",
  intro:
    "Hodinky Garmin se na pumpfoil.org dostanou dvěma cestami. Naše vlastní **aplikace Connect IQ** nahrává na hodinkách a přes telefon odesílá data přímo k nám. Nebo jezdec propojí **Garmin Connect** a Garmin nám pošle soubor aktivity ze stejné jízdy. Technicky jde o stejnou jízdu — právně jsou to dvě různé cesty, každá pod vlastní licencí Garmin. Od části 7 mohou výsledky jízdy putovat na další servery sítě. Tato část vysvětluje, co to znamená pro data z Garminu.",
  wege: {
    h: "Dvě cesty, dvě licence",
    p: "Obě licence vyžadují zásady ochrany osobních údajů, souhlas a smazání na požádání. Rozdíl je v tom, co říkají o předávání dat dál.",
    ciq: {
      titel: "Nahráno naší aplikací Connect IQ", tag: "zapojeno", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Zásady ochrany osobních údajů, které uvádějí, co sbíráme, uchováváme a **předáváme dál** (oddíl I.a).",
        "Poloha jen po opt-inu (I.c); data jen s **výslovným předchozím souhlasem** jezdce a jen k tomuto účelu (I.d).",
        "Po odvolání souhlasu nebo žádosti o smazání nic neuchovávat (I.d ii).",
      ],
    },
    gc: {
      titel: "Doručeno z Garmin Connect", tag: "pozastaveno", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Data z API jen k formátování, zobrazení a použití **v naší vlastní aplikaci** (4.1).",
        "Žádné rozhraní, které předává data **platformám třetích stran** bez písemného souhlasu Garminu (5.2 o) — servery jiných provozovatelů jsou takové platformy.",
        "Kdekoli se data zobrazují nebo předávají, zdroj zůstává viditelný: **Garmin [model zařízení]** (6.4).",
      ],
    },
    frage:
      "Jedna věta licence Connect IQ připouští výklad: zakazuje prodávat, pronajímat nebo převádět data o aktivitách uživatele, která **obdržíme od Garminu** (I.d iii). Chápeme to jako data, která dodává Garmin — ne to, co naše vlastní aplikace nahraje na hodinkách; stejná licence to sama nazývá daty předanými nám, a ne Garminu. Žádáme Garmin o potvrzení.",
  },
  daten: {
    h: "Co jde do sítě — a co nikdy",
    p: "Za každou session a jen s opt-inem jezdce (část 7). Data zrychlení a surové záznamy na úrovni 1 ani 2 nikdy neopustí domovský server.",
    zeilen: [
      { stufe: "Úroveň 1", wer: "všechny partnerské servery", was: "Zobrazované jméno, země, profilový obrázek · čas startu (nebo jen celá hodina) · sport, vybavení, název místa, je-li povolen, zařízení · čísla z naší vlastní analýzy: jízdy, vzdálenost a čas na foilu, nejvyšší rychlost, nejlepší jízda, pumpy, letmé sprinty · obrázek tvaru jízdy bez mapy, souřadnic a časů" },
      { stufe: "Úroveň 2", wer: "servery, které jezdec vybere", was: "Jednotlivé jízdy · stopa prořídlá na nejvýše 600 pozic (každá jízda nejvýše 400, s rychlostí), daleko posunutá, je-li místo skryté · tep po bodech jen se zvláštním svolením" },
      { stufe: "Nikdy", wer: "", was: "Zrychlení a další surová data senzorů · původní soubor FIT · záznam GPS v plném rozlišení · cokoli pro reklamu, prodej dat nebo trénink AI" },
    ],
    p2: "Přesný seznam polí i s kódem, který ho vynucuje, je veřejný: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Dokud Garmin nerozhodne",
    li: [
      "Aktivity z **Garmin Connect** zůstávají na pumpfoil.org (a na našem vlastním záložním serveru, stejný provozovatel). Nejdou na servery jiných provozovatelů.",
      "Pokud stejnou jízdu nahrála i **naše vlastní aplikace**, dostane síť místo toho výsledky tohoto záznamu — spočítané a průběžně aktualizované vedle verze z Garminu.",
      "**Místní žebříčky a rekordy** na pumpfoil.org používají jako dosud lepší záznam.",
      "**Celosíťový Performance Board** a **globální eventy** používají jen verzi, kterou lze sdílet — aby každý server ukazoval stejná čísla.",
      "**Soubory FIT, které nahraješ sám**, jsou tvoje vlastní soubory: zapojují se jako kterýkoli jiný záznam.",
    ],
  },
  umschalter: {
    h: "Přepínač v detailech session",
    p: "Existuje-li jízda v obou verzích a liší se, ukáže stránka session **Zdroj dat: Garmin Connect / aplikace Pumpfoil**. Tady se počítá lepší záznam; síť počítá záznam aplikace. Přepínač ukazuje obojí, aby se nikdo nedivil, proč jsou čísla jinde trochu jiná.",
    beispiel: "Příklad z prosince 2026: soubor z Garminu 14 jízd, záznam aplikace 13 jízd — stejná jízda, stejný jezdec.",
  },
  garmin: {
    h: "Na co se ptáme Garminu",
    p: "Žádáme Garmin písemně o dvě věci: souhlas zahrnout aktivity z Garmin Connect do výměny, se souhlasem jezdce, uvedením zdroje a smazáním v celé síti — a potvrzení, že záznamy naší vlastní aplikace smíme se souhlasem sdílet. Až odpověď přijde, změní pravidla jediný přepínač na serveru; aktualizace aplikace není potřeba.",
  },
  hinweis: "Nejde o právní radu — takto smlouvy čteme my. Každé ustanovení je citováno s číslem oddílu v [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Hodinky Garmin", app: "Aplikace Pumpfoil", appUnter: "Connect IQ · nahrává přímo", gc: "Garmin Connect",
    gcUnter: "soubor aktivity od Garminu", server: "pumpfoil.org", netz: "Síť", teilt: "sdíleno se souhlasem",
    bleibt: "zůstává, dokud Garmin nerozhodne", eigene: "nahrála-li to i aplikace: tato verze",
    cap: "Stejná jízda se může na pumpfoil.org dostat dvěma cestami. Záznamy naší aplikace Connect IQ se se souhlasem jezdce zapojují do sítě. Aktivity z Garmin Connect zůstávají na pumpfoil.org, dokud Garmin nerozhodne — pokud stejnou jízdu nahrála naše aplikace, dostane síť místo toho tuto verzi.",
  },
};
export default t;
