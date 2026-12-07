import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "Federation: wiele serwerów, jedna analiza — jak platforma staje się siecią";
const t: N7 = {
  back: "← Część 6: Pompy i ślizg",
  h1: "Część 7: Federation",
  subtitle: "Wiele serwerów, jedna analiza — jak platforma staje się siecią",
  intro:
    "Do tej pory wszystko przechodziło przez jeden serwer: pumpfoil.org. To wygodne, ale ma haczyk: serwer, klucze i dane wiszą w jednym miejscu. Jeśli ono padnie, staje wszystko. A klub albo inna aplikacja, która chce dołączyć, musi wysyłać swoich riderów do nas. **Pumpfoil Federation** to odwraca: pumpfoil.org nie jest już *tą* platformą, lecz **pierwszym węzłem** w sieci wielu węzłów.",
  why: {
    h: "O co chodzi",
    p: "Jeden cel stoi ponad wszystkim: **wspólny ranking, którego liczby są naprawdę porównywalne** — niezależnie od tego, na jakim serwerze ktoś jeździ, jakiego zegarka używa i przez jaką aplikację nagrywa. Do tego dochodzi:",
    li: [
      "**Brak pojedynczego punktu awarii.** Gdy padnie serwer, społeczność traci jeden węzeł, a nie sieć.",
      "**Suwerenność danych.** Dane klubu lub dostawcy leżą na jego własnym serwerze, nie u nas.",
      "**Otwarty kod.** Wszystko jest na GitHubie na licencji AGPL. Każdy węzeł działa dokładnie na tym kodzie, a zmiany muszą być publikowane — baza kodu pozostaje jedna.",
    ],
  },
  algo: {
    h: "Ta sama analiza dla wszystkich",
    p: "Ranking jest uczciwy tylko wtedy, gdy każdy przejazd jest rozpoznawany i mierzony w ten sam sposób. Dlatego **każdy węzeł liczy dokładnie tym samym algorytmem** — rozpoznawanie przejazdów, pomp i ślizgu oraz sprinty z części 2–6.",
    li: [
      "Z kodu źródłowego, modeli i tabel analizy obliczany jest **odcisk palca**. Każdy węzeł go zgłasza, a każdy wpis w sieci go zawiera.",
      "Która wersja obowiązuje, zapisano na **podpisanej liście**. Nowa wersja jest zapowiadana z **7-dniowym wyprzedzeniem**; w tym czasie wszystkie węzły przeliczają w tle i przełączają się tego samego dnia. W trakcie trwającego wydarzenia nic się nie zmienia.",
      "Wpis obliczony inną analizą po okresie przejściowym nie liczy się już we wspólnych rankingach.",
    ],
    p2: "Nikt więc nie może bić rekordów dzięki *hojniejszemu* rozpoznawaniu — nawet przypadkiem.",
  },
  nodes: {
    h: "Węzły u różnych operatorów",
    p: "**Węzeł** to kompletny serwer pumpfoil: baza danych, analiza, konta, rankingi. Każdy operator — związek, klub, dostawca aplikacji — prowadzi własny.",
    li: [
      "Każdy rider ma **dokładnie jeden węzeł macierzysty**. Tam trafiają jego nagrania, tam są analizowane i tam zostają surowe dane. **Surowe dane GPS i wartości przyspieszenia nigdy nie opuszczają węzła macierzystego.**",
      "Które serwery należą do sieci, zapisano na **podpisanej liście serwerów**. Jest ważna tylko z podpisami 2 z 3 kluczy głównych, przechowywanych offline przez oddzielnych powierników. Serwer, który dostarcza bzdury, zostaje usunięty przez listę blokad — w całości.",
      "Każdy operator sam odpowiada za swoich riderów, także w świetle RODO. Nie ma centralnej bazy danych ani wspólnego backendu kont.",
    ],
  },
  rest: {
    h: "Połączenie przez REST: aplikacja zostaje, węzeł liczy",
    p: "Nie każdy dostawca chce mieć własny interfejs webowy. Aplikacja treningowa ma swoich riderów, swój design, swoją integrację z zegarkami — a mimo to powinna móc wziąć udział. Do tego służy **interfejs REST** węzła:",
    li: [
      "Aplikacja wysyła nagranie (FIT, GPX lub TCX) do **własnego węzła**.",
      "Węzeł **je analizuje** — tym samym rozpoznawaniem co każdy inny węzeł — i zwraca przejazdy, dystanse, pompy i sprinty.",
      "Jeśli rider się zgodził, węzeł **przekazuje** wyniki do sieci: podpisane, zgodnie z jego ustawieniami prywatności i ze znacznikami usunięcia, gdy coś usunie.",
    ],
    p2: "Aplikacja nie musi więc ani odtwarzać analizy, ani mówić protokołem sieci. Pozostaje tym, czym jest; analizą i siecią zajmuje się węzeł. Węzeł może do tego działać nawet **bez interfejsu graficznego** (headless) — bez żadnej publicznej strony, tylko z API.",
  },
  consent: {
    h: "Nic bez zgody",
    p: "Do sieci trafia tylko to, co rider wyraźnie udostępni. Domyślnie: **brak udziału**.",
    li: [
      "**Poziom 1:** wskaźniki każdej sesji dla światowych rankingów i Performance Board.",
      "**Poziom 2:** dodatkowo przejazdy, trasa i zdjęcia, widoczne na serwerach partnerskich.",
      "Miejsce, dokładny czas startu i tętno można wyłączyć osobno (tętno jest wyłączone od początku). Od riderów poniżej 16 lat nic nie wychodzi.",
      "Wycofanie zgody działa natychmiast: podpisane znaczniki usunięcia ściągają dane ze wszystkich serwerów.",
    ],
  },
  next: {
    h: "Co dalej",
    p: "W kolejnych częściach: jak serwery sobie ufają (podpisy, lista serwerów, klucze główne), jak dane są przekazywane przez węzły, które nie są bezpośrednimi partnerami, i jak serwer zapasowy zastępuje węzeł, który padł.",
  },
  bild: {
    betreiber: "Operator {x}", weitere: "kolejni operatorzy", app: "Aplikacja {x}", rest: "REST API", knoten: "Węzeł {x}",
    direkt: "Web · aplikacje · zegarki", auswertung: "Analiza pumpfoil.org",
    legende: ["Surowe dane zostają u operatora — udostępniane są tylko wyniki.", "Każdy węzeł liczy tą samą analizą.", "Aktualizacje analizy mają wersje i są wdrażane z wyprzedzeniem na stałe daty."],
    cap: "Każdy operator prowadzi własny węzeł, a każdy węzeł liczy tą samą analizą pumpfoil.org. Aplikacje łączą się przez REST API, węzeł analizuje i komunikuje się z siecią. W pumpfoil.org nie ma pośredniej aplikacji: web, aplikacje i zegarki rozmawiają bezpośrednio z węzłem.",
  },
  alt: {
    dream: "Nasze marzenie: wszystkie platformy, jeden ranking. Pumpfoiling staje się zdecentralizowany.",
    email: "W jednym zdaniu: jak e-mail, tylko dla pumpfoilingu. Różni dostawcy, jedna sieć.",
    anyApp: "Wspólne rankingi: jeździj z dowolną aplikacją, rywalizuj razem. Riderzy z różnych platform w jednym rankingu.",
    nothingChanges: "Nic się nie zmienia, dopóki nie powiesz tak. Twoje konto, twoje aplikacje, twoje sesje zostają tam, gdzie są.",
    oneTick: "Twój wybór, poziom 1: jedno zaznaczenie i jesteś w rankingu — okno zgody z poziomem 1 i poziomem 2.",
    gdpr: "Twoje dane: RODO jest trudne, my ci to ułatwiamy. Nic nie jest udostępniane bez twojej zgody.",
  },
};
export default t;
