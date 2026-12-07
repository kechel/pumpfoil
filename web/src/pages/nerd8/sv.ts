import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Tillit utan centrum";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Tillit utan centrum: nycklar, en signerad serverlista och kvitton";
const t: N8 = {
  back: "← Del 7: Federationen",
  h1: "Del 8: Tillit utan centrum",
  subtitle: "Nycklar, en signerad serverlista och kvitton — hur en nod vet vem den kan tro på",
  intro:
    "Del 7 visade idén: många oberoende servrar, en gemensam analys. Det väcker en fråga som varje nätverk måste besvara: **Vem tror en nod på när det inte finns någon central server?** Vem får vara med, vems siffror räknas, och hur kan en nod vara säker på att ett pass verkligen kommer från åkarens hemnod? Svaret har tre delar: varje nod har en **nyckel**, en **signerad serverlista** anger vilka nycklar som hör till nätverket, och varje post bär ett **kvitto** från sin hemnod.",
  schluessel: {
    h: "Varje nod har en nyckel",
    p: "När en nod sätts upp skapar den sitt eget nyckelpar (**Ed25519**). Den privata nyckeln lämnar aldrig servern; den publika är nodens identitet i nätverket.",
    li: [
      "**Varje förfrågan mellan servrar är signerad** — med klockslag (±5 minuter) och bunden till den mottagande servern; skrivande förfrågningar kan inte spelas upp igen.",
      "Även avslag kommer tillbaka signerade (blockerad, inte partner, på blockeringslistan). Därefter frågar avsändaren bara igen var 30:e minut.",
      "Varje nod publicerar ett signerat **manifest**: operatör, dataskyddskontakt, jurisdiktion, hostingland, de nivåer den erbjuder och den version av nätverksavtalet den har godkänt.",
    ],
  },
  liste: {
    h: "Serverlistan och rotnycklarna",
    p: "Vilka nycklar som hör till nätverket står i **serverlistan**. Den gäller bara med signaturer från **2 av 3 rotnycklar**. Deras privata delar förvaras offline hos åtskilda förvaltare; de publika delarna är inbyggda i koden — så varje nod kontrollerar listan själv, och ingen behöver lita på en nedladdningsserver.",
    li: [
      "Listan är en **katalog** (server, nyckel, operatör, land, hash av manifestet) och en **blockeringslista**.",
      "Bara en **högre version** ersätter den aktuella — en gammal lista kan inte spelas in igen.",
      "En listad server accepteras bara med **sin egen** listade nyckel.",
      "En blockerad server får ingenting och levererar ingenting, inte heller via andra noder, och dess data raderas överallt.",
    ],
    p2: "Varför 2 av 3? En enskild förlorad eller stulen nyckel förstör ingenting: den kan varken signera en lista ensam eller hindra nätverket från att signera en ny.",
  },
  arbeit: {
    h: "En arbetsnyckel för rutinen",
    p: "Rotnycklarna används så sällan som möjligt. Vardagens dokument — **versionerna av analysen** från del 7 och de släppta kodversionerna — signeras av en **arbetsnyckel**. Rötterna utser den i serverlistan, bara för detta syfte, och bara de kan byta ut eller återkalla den. Återkallas den eller går den ut, slutar dess dokument genast att gälla.",
  },
  relay: {
    h: "Vidarebefordran — utan att behöva lita på budbäraren",
    p: "Inte varje nod är direkt partner med alla andra. Data reser därför också **genom noder emellan** (relay). Knepet: budbäraren behöver man inte lita på.",
    li: [
      "**Hemnoden signerar varje post** (kvitto). Noder emellan skickar den vidare oförändrad — de kan varken ändra den eller smuggla in något som hemnoden inte har signerat.",
      "Mottagaren kontrollerar signaturen med hemnodens nyckel **från serverlistan**. En post sparas bara om kvittot är giltigt och anger att åkaren delar den i hela nätverket.",
      "Ett kvitto som spelas in igen senare har ingen verkan och skickas inte vidare.",
      "Detaljer (nivå 2) reser bara över förbindelser där båda sidor tillåter nivå 2. Eventdata för ett federationsövergripande event är **förseglade** för värdnoden (X25519, AES-GCM) — noder emellan kan inte läsa dem.",
      "Var 6:e timme signerar varje hemnod en lista över vad den har i nätverket. Det som inte står på listan raderar mottagarna; utan giltig lista på 7 dagar försvinner den hemnodens data.",
    ],
    p2: "Varje operatör bestämmer för sin egen nod om den alls vidarebefordrar andras data, och kan blockera en nod helt.",
  },
  loeschen: {
    h: "Även raderingen reser med",
    p: "Det som har lämnats vidare måste gå att hämta tillbaka. Därför tar raderingen samma vägar som datan:",
    li: [
      "Raderar en åkare ett pass, återkallar sitt samtycke eller raderar sitt konto, skickar hemnoden **signerade raderingsmarkörer**.",
      "De reser samma väg som datan — oftast är kopiorna borta överallt inom några minuter.",
      "Raderingsmarkörer accepteras bara med ett kvitto från hemnoden, just för den här typen av radering.",
    ],
  },
  next: {
    h: "Vad som kommer härnäst",
    p: "I del 9: vad som händer när en nod faller bort — hur en reservserver hos samma operatör håller en löpande kopia och kliver in, och hur klockor och appar hittar den av sig själva.",
  },
  bild: {
    wurzeln: "Rotnycklar", zweiVonDrei: "2 av 3 signerar · förvaras offline", liste: "Serverlista", listeInhalt: "noder · nycklar · operatörer · blockering",
    arbeit: "Arbetsnyckel", arbeitInhalt: "analysversioner · släpp", heimat: "Hemnod", weiter: "Nod emellan",
    empfaenger: "Mottagande nod", signiert: "signerar posten", unveraendert: "skickar vidare oförändrad", prueft: "kontrollerar signaturen",
    schluesselVon: "hemnodens nyckel", links: "Vem hör till nätverket", rechts: "Hur data reser", cap:
      "Till vänster: rotnycklarna signerar serverlistan, som anger varje nod med dess nyckel; för rutindokument utser de en arbetsnyckel. Till höger: hemnoden signerar varje post, noder emellan skickar den vidare oförändrad, och mottagaren kontrollerar signaturen med hemnodens nyckel från serverlistan.",
  },
  g: {
    knoten: "Nod {x}", anfrage: "Förfrågan", zeit: "tid ±5 min", an: "till: nod B",
    signatur: "A:s signatur", privat: "privat nyckel stannar här", prueft: "kollar med A:s publika nyckel", wiederholt: "samma förfrågan igen → avvisad",
    version: "Version", server: "Server", schluessel: "Nyckel", betreiber: "Operatör",
    land: "Land", gesperrt: "blockerad", signaturen: "signaturer", alt: "äldre",
    neu: "nyare", nurHoeher: "bara en högre version ersätter den aktuella", selten: "sällan · offline", setztEin: "utser · syfte · giltig till",
    routine: "signerar rutinen", fassung: "Analysversion", freigabe: "Släppt kodversion", entzogen: "återkallad → dokument ogiltiga",
    gastgeber: "Värdnod", versiegelt: "förseglat för värden", kannNicht: "kan inte läsa det", oeffnet: "öppnar och beräknar",
    loescht: "Åkare raderar", marke: "signerad raderingsmarkör", weg: "kopia raderad", minuten: "oftast inom några minuter",
    cap1: "Varje förfrågan bär tiden, mottagaren och avsändarens signatur. Mottagaren kontrollerar den med avsändarens publika nyckel; en förfrågan som spelas upp en andra gång avvisas.",
    cap2: "Serverlistan nämner varje nod med dess nyckel, operatör och land, plus de blockerade. Den kräver 2 av de 3 rotsignaturerna, och bara en högre version ersätter den aktuella.",
    cap3: "Rotnycklarna utser arbetsnyckeln en gång, för ett syfte och en period. Den signerar rutinen; återkallas den eller går den ut, slutar dess dokument genast att gälla.",
    cap4: "Eventdata förseglas för värdnoden. Noder emellan skickar det förseglade paketet vidare men kan inte öppna det.",
    cap5: "En radering reser som en signerad markör samma vägar som datan — kopiorna försvinner överallt.",
  },
};
export default t;
