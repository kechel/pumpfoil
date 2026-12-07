import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Zaufanie bez centrali";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Zaufanie bez centrali: klucze, podpisana lista serwerów i potwierdzenia";
const t: N8 = {
  back: "← Część 7: Federation",
  h1: "Część 8: Zaufanie bez centrali",
  subtitle: "Klucze, podpisana lista serwerów i potwierdzenia — skąd węzeł wie, komu może wierzyć",
  intro:
    "Część 7 pokazała ideę: wiele niezależnych serwerów, jedna wspólna analiza. Wynika z tego pytanie, na które musi odpowiedzieć każda sieć: **Komu wierzy węzeł, jeśli nie ma centrali?** Kto może dołączyć, czyje liczby się liczą i skąd węzeł wie, że sesja naprawdę pochodzi z węzła macierzystego ridera? Odpowiedź ma trzy części: każdy węzeł ma **klucz**, **podpisana lista serwerów** mówi, które klucze należą do sieci, a każdy wpis niesie **potwierdzenie** swojego węzła macierzystego.",
  schluessel: {
    h: "Każdy węzeł ma klucz",
    p: "Przy konfiguracji każdy węzeł tworzy własną parę kluczy (**Ed25519**). Klucz prywatny nigdy nie opuszcza serwera; klucz publiczny jest jego tożsamością w sieci.",
    li: [
      "**Każde żądanie między serwerami jest podpisane** — z czasem (±5 minut) i powiązane z odbiorcą; żądań zapisujących nie da się powtórzyć.",
      "Odmowy też wracają podpisane (zablokowany, brak partnerstwa, na liście blokad). Potem nadawca pyta już tylko co 30 minut.",
      "Każdy węzeł publikuje podpisany **manifest**: operator, kontakt w sprawie ochrony danych, jurysdykcja, kraj hostingu, oferowane poziomy i przyjęta wersja umowy sieciowej.",
    ],
  },
  liste: {
    h: "Lista serwerów i klucze główne",
    p: "Które klucze należą do sieci, zapisano na **liście serwerów**. Jest ważna tylko z podpisami **2 z 3 kluczy głównych**. Ich części prywatne są przechowywane offline przez oddzielnych powierników, części publiczne są wpisane na stałe w kod — dzięki temu każdy węzeł sam sprawdza listę i nikt nie musi ufać serwerowi pobierania.",
    li: [
      "Lista to **katalog** (serwer, klucz, operator, kraj, hash manifestu) i **lista blokad**.",
      "Aktualną listę zastępuje tylko **wyższa wersja** — starej listy nie da się ponownie wgrać.",
      "Serwer z listy jest akceptowany tylko ze **swoim** wpisanym kluczem.",
      "Zablokowany serwer niczego już nie dostaje ani nie dostarcza, także przez inne węzły, a jego dane są wszędzie usuwane.",
    ],
    p2: "Dlaczego 2 z 3? Pojedynczy zgubiony lub skradziony klucz niczego nie psuje: sam nie podpisze żadnej listy ani nie przeszkodzi sieci w podpisaniu nowej.",
  },
  arbeit: {
    h: "Klucz roboczy do rutyny",
    p: "Klucze główne są używane tak rzadko, jak to możliwe. Codzienne dokumenty — **wersje analizy** z części 7 i zatwierdzone wersje kodu — podpisuje **klucz roboczy**. Ustanawiają go klucze główne na liście serwerów, tylko do tego celu, i tylko one mogą go wymienić lub odebrać. Gdy zostanie odebrany albo wygaśnie, jego dokumenty natychmiast przestają obowiązywać.",
  },
  relay: {
    h: "Przekazywanie dalej — bez konieczności ufania posłańcowi",
    p: "Nie każdy węzeł jest bezpośrednim partnerem każdego innego. Dlatego dane podróżują też **przez węzły pośrednie** (relay). Sztuczka: posłańcowi nie trzeba ufać.",
    li: [
      "**Węzeł macierzysty podpisuje każdy wpis** (potwierdzenie). Węzły pośrednie przekazują go bez zmian — nie mogą niczego zmienić ani przemycić niczego, czego węzeł macierzysty nie podpisał.",
      "Odbiorca sprawdza podpis kluczem węzła macierzystego **z listy serwerów**. Zapisuje wpis tylko wtedy, gdy potwierdzenie jest ważne i mówi, że rider udostępnia w całej sieci.",
      "Potwierdzenie wgrane ponownie później nie ma żadnego skutku i nie jest przekazywane dalej.",
      "Szczegóły (poziom 2) podróżują tylko połączeniami, na których obie strony zezwalają na poziom 2. Dane wydarzenia ogólnofederacyjnego są **zapieczętowane** dla węzła gospodarza (X25519, AES-GCM) — węzły pośrednie nie mogą ich odczytać.",
      "Co 6 godzin każdy węzeł macierzysty podpisuje listę tego, co ma w sieci. Czego na niej nie ma, odbiorcy usuwają; bez ważnej listy przez 7 dni dane tego węzła macierzystego znikają.",
    ],
    p2: "Każdy operator decyduje dla swojego węzła, czy w ogóle przekazuje dane innych, i może całkowicie zablokować dany węzeł.",
  },
  loeschen: {
    h: "Usuwanie też podróżuje",
    p: "To, co zostało przekazane, musi dać się odwołać. Dlatego usuwanie idzie tymi samymi drogami co dane:",
    li: [
      "Gdy rider usuwa sesję, wycofuje zgodę lub usuwa konto, węzeł macierzysty wysyła **podpisane znaczniki usunięcia**.",
      "Podróżują tą samą drogą co dane — zwykle kopie znikają wszędzie w ciągu kilku minut.",
      "Znaczniki usunięcia są akceptowane tylko z potwierdzeniem węzła macierzystego, dokładnie dla tego rodzaju usunięcia.",
    ],
  },
  next: {
    h: "Co dalej",
    p: "W części 9: co się dzieje, gdy węzeł padnie — jak serwer zapasowy tego samego operatora utrzymuje działającą kopię i go zastępuje oraz jak zegarki i aplikacje same go znajdują.",
  },
  bild: {
    wurzeln: "Klucze główne", zweiVonDrei: "podpisują 2 z 3 · przechowywane offline", liste: "Lista serwerów", listeInhalt: "węzły · klucze · operatorzy · blokady",
    arbeit: "Klucz roboczy", arbeitInhalt: "wersje analizy · wydania", heimat: "Węzeł macierzysty", weiter: "Węzeł pośredni",
    empfaenger: "Węzeł odbiorcy", signiert: "podpisuje wpis", unveraendert: "przekazuje bez zmian", prueft: "sprawdza podpis",
    schluesselVon: "klucz węzła macierzystego", links: "Kto należy do sieci", rechts: "Jak podróżują dane", cap:
      "Po lewej: klucze główne podpisują listę serwerów, która wymienia każdy węzeł z jego kluczem; do rutynowych dokumentów ustanawiają klucz roboczy. Po prawej: węzeł macierzysty podpisuje każdy wpis, węzły pośrednie przekazują go bez zmian, a odbiorca sprawdza podpis kluczem węzła macierzystego z listy serwerów.",
  },
  g: {
    knoten: "Węzeł {x}", anfrage: "Żądanie", zeit: "czas ±5 min", an: "do: węzeł B",
    signatur: "podpis A", privat: "klucz prywatny zostaje tu", prueft: "sprawdza kluczem publicznym A", wiederholt: "to samo żądanie ponownie → odrzucone",
    version: "Wersja", server: "Serwer", schluessel: "Klucz", betreiber: "Operator",
    land: "Kraj", gesperrt: "zablokowany", signaturen: "podpisy", alt: "starsza",
    neu: "nowsza", nurHoeher: "aktualną zastępuje tylko wyższa wersja", selten: "rzadko · offline", setztEin: "ustanawia · cel · ważny do",
    routine: "podpisuje rutynę", fassung: "Wersja analizy", freigabe: "Zatwierdzona wersja kodu", entzogen: "odebrany → dokumenty nieważne",
    gastgeber: "Gospodarz", versiegelt: "pieczęć dla gospodarza", kannNicht: "nie może odczytać", oeffnet: "otwiera i ocenia",
    loescht: "Rider usuwa", marke: "podpisany znacznik usunięcia", weg: "kopia usunięta", minuten: "zwykle w ciągu minut",
    cap1: "Każde żądanie niesie czas, odbiorcę i podpis nadawcy. Odbiorca sprawdza je kluczem publicznym nadawcy; żądanie odtworzone po raz drugi zostaje odrzucone.",
    cap2: "Lista serwerów wymienia każdy węzeł z jego kluczem, operatorem i krajem, a także węzły zablokowane. Potrzebuje 2 z 3 podpisów kluczy głównych, a aktualną listę zastępuje tylko wyższa wersja.",
    cap3: "Klucze główne raz ustanawiają klucz roboczy — do określonego celu i na określony czas. Podpisuje on rutynę; gdy zostanie odebrany albo wygaśnie, jego dokumenty natychmiast przestają obowiązywać.",
    cap4: "Dane wydarzenia są zapieczętowane dla węzła gospodarza. Węzły pośrednie przekazują zapieczętowaną paczkę dalej, ale nie mogą jej otworzyć.",
    cap5: "Usunięcie podróżuje jako podpisany znacznik tymi samymi drogami co dane — kopie znikają wszędzie.",
  },
};
export default t;
