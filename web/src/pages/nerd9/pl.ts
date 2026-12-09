import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: dwie licencje Garmin, co trafia do sieci, a co nigdy";

const t: N9 = {
  back: "← Część 8: Zaufanie bez centrali",
  h1: "Część 9: Legal stuff",
  subtitle: "Dwie licencje Garmin, dwa zestawy zasad — co może trafić do sieci, co nigdy i dlaczego jest przełącznik",
  intro:
    "Zegarki Garmin docierają do pumpfoil.org dwiema drogami. Nasza własna **aplikacja Connect IQ** nagrywa na zegarku i przez telefon wysyła dane bezpośrednio do nas. Albo rider łączy **Garmin Connect**, a Garmin przesyła nam plik aktywności z tej samej jazdy. Technicznie to ta sama jazda — prawnie to dwie różne drogi, każda na podstawie własnej licencji Garmin. Od części 7 wyniki jazdy mogą trafiać na inne serwery sieci. Ta część wyjaśnia, co to oznacza dla danych z Garmina.",
  wege: {
    h: "Dwie drogi, dwie licencje",
    p: "Obie licencje wymagają polityki prywatności, zgody i usunięcia na żądanie. Różnica tkwi w tym, co mówią o przekazywaniu danych dalej.",
    ciq: {
      titel: "Nagrane naszą aplikacją Connect IQ", tag: "uczestniczy", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Polityka prywatności, która podaje, co zbieramy, przechowujemy i **przekazujemy dalej** (sekcja I.a).",
        "Lokalizacja tylko po opt-in (I.c); dane tylko za **wyraźną uprzednią zgodą** ridera i tylko w tym celu (I.d).",
        "Po wycofaniu zgody lub żądaniu usunięcia nic nie jest przechowywane (I.d ii).",
      ],
    },
    gc: {
      titel: "Dostarczone przez Garmin Connect", tag: "wstrzymane", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Dane z API tylko do formatowania, wyświetlania i używania **w naszej własnej aplikacji** (4.1).",
        "Żadnego interfejsu, który przekazuje dane **platformom stron trzecich** bez pisemnej zgody Garmina (5.2 o) — serwery innych operatorów są takimi platformami.",
        "Gdziekolwiek dane są pokazywane lub przekazywane, źródło pozostaje widoczne: **Garmin [model urządzenia]** (6.4).",
      ],
    },
    frage:
      "Jedno zdanie licencji Connect IQ pozostawia pole do interpretacji: zabrania sprzedawania, wynajmowania lub przekazywania danych o aktywnościach użytkownika, które **otrzymujemy od Garmina** (I.d iii). Rozumiemy to jako dane dostarczane przez Garmina — nie to, co nasza własna aplikacja nagrywa na zegarku; ta sama licencja nazywa to danymi przekazanymi nam, a nie Garminowi. Prosimy Garmina o potwierdzenie.",
  },
  daten: {
    h: "Co trafia do sieci — a co nigdy",
    p: "Dla każdej sesji i tylko za opt-in ridera (część 7). Dane akcelerometru i surowe nagrania na poziomie 1 i 2 nigdy nie opuszczają serwera macierzystego.",
    zeilen: [
      { stufe: "Poziom 1", wer: "wszystkie serwery partnerskie", was: "Nazwa wyświetlana, kraj, zdjęcie profilowe · czas startu (lub tylko pełna godzina) · sport, sprzęt, nazwa miejsca, jeśli dozwolona, urządzenie · liczby z naszej własnej analizy: przejazdy, dystans i czas na foilu, prędkość maksymalna, najlepszy przejazd, pompy, lotne sprinty · obraz kształtu jazdy bez mapy, współrzędnych i czasów" },
      { stufe: "Poziom 2", wer: "serwery wybrane przez ridera", was: "Przejazdy pojedynczo · ślad przerzedzony do najwyżej 600 pozycji (każdy przejazd najwyżej 400, z prędkością), daleko przesunięty, jeśli miejsce jest ukryte · tętno w każdym punkcie tylko za osobną zgodą" },
      { stufe: "Nigdy", wer: "", was: "Akcelerometr i inne surowe dane z czujników · oryginalny plik FIT · nagranie GPS w pełnej rozdzielczości · cokolwiek do reklamy, sprzedaży danych lub trenowania AI" },
    ],
    p2: "Dokładna lista pól wraz z kodem, który jej pilnuje, jest publiczna: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Dopóki Garmin nie zdecyduje",
    li: [
      "Aktywności z **Garmin Connect** zostają na pumpfoil.org (i na naszym własnym serwerze zapasowym, ten sam operator). Nie trafiają na serwery innych operatorów.",
      "Jeśli **nasza własna aplikacja** też nagrała tę samą jazdę, sieć dostaje zamiast tego wyniki tego nagrania — liczone i aktualizowane obok wersji z Garmina.",
      "**Lokalne rankingi i rekordy** na pumpfoil.org korzystają jak dotąd z lepszego nagrania.",
      "**Ogólnosieciowy Performance Board** i **globalne eventy** korzystają tylko z wersji, którą wolno udostępniać — żeby każdy serwer pokazywał te same liczby.",
      "**Pliki FIT przesłane przez ciebie** są twoimi własnymi plikami: uczestniczą jak każde inne nagranie.",
    ],
  },
  umschalter: {
    h: "Przełącznik w szczegółach sesji",
    p: "Jeśli jazda istnieje w obu wersjach i się różnią, strona sesji pokazuje **Źródło danych: Garmin Connect / aplikacja Pumpfoil**. Tutaj liczy się lepsze nagranie; sieć liczy nagranie aplikacji. Przełącznik pokazuje oba, żeby nikt się nie zastanawiał, dlaczego liczby gdzie indziej są trochę inne.",
    beispiel: "Przykład z grudnia 2026: plik z Garmina 14 przejazdów, nagranie aplikacji 13 przejazdów — ta sama jazda, ten sam rider.",
  },
  garmin: {
    h: "O co pytamy Garmina",
    p: "Prosimy Garmina na piśmie o dwie rzeczy: zgodę na włączenie aktywności z Garmin Connect do wymiany, za zgodą ridera, z podaniem źródła i usuwaniem w całej sieci — oraz potwierdzenie, że nagrania naszej własnej aplikacji możemy udostępniać za zgodą. Gdy przyjdzie odpowiedź, jeden przełącznik na serwerze zmieni zasady; aktualizacja aplikacji nie jest potrzebna.",
  },
  hinweis: "To nie jest porada prawna — tak my czytamy umowy. Każda klauzula jest zacytowana z numerem sekcji w [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Zegarek Garmin", app: "Aplikacja Pumpfoil", appUnter: "Connect IQ · wysyła bezpośrednio", gc: "Garmin Connect",
    gcUnter: "plik aktywności od Garmina", server: "pumpfoil.org", netz: "Sieć", teilt: "udostępniane za zgodą",
    bleibt: "zostaje, dopóki Garmin nie zdecyduje", eigene: "jeśli aplikacja też nagrała: ta wersja",
    cap: "Ta sama jazda może dotrzeć do pumpfoil.org dwiema drogami. Nagrania naszej aplikacji Connect IQ uczestniczą w sieci za zgodą ridera. Aktywności z Garmin Connect zostają na pumpfoil.org, dopóki Garmin nie zdecyduje — jeśli nasza aplikacja nagrała tę samą jazdę, sieć dostaje zamiast tego tę wersję.",
  },
};
export default t;
