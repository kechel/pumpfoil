import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Vertrouwen zonder centrum";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Vertrouwen zonder centrum: sleutels, een ondertekende serverlijst en bewijzen";

const t: N8 = {
  back: "← Deel 7: De Federation",
  h1: "Deel 8: Vertrouwen zonder centrum",
  subtitle: "Sleutels, een ondertekende serverlijst en bewijzen — hoe een node weet wie hij kan geloven",
  intro:
    "Deel 7 liet het idee zien: veel onafhankelijke servers, één gedeelde analyse. Daaruit volgt een vraag die elk netwerk moet beantwoorden: **wie gelooft een node als er geen centrale server is?** Wie mag meedoen, wiens cijfers tellen, en hoe weet een node zeker dat een sessie echt van de thuisnode van de rider komt? Het antwoord heeft drie delen: elke node heeft een **sleutel**, een **ondertekende serverlijst** zegt welke sleutels bij het netwerk horen, en elke vermelding draagt een **bewijs** van zijn thuisnode.",
  schluessel: {
    h: "Elke node heeft een sleutel",
    p: "Bij het inrichten maakt elke node zijn eigen sleutelpaar aan (**Ed25519**). De privésleutel verlaat de server nooit; de publieke sleutel is zijn identiteit in het netwerk.",
    li: [
      "**Elk verzoek tussen servers is ondertekend** — met de tijd (±5 minuten), gebonden aan de ontvangende server; schrijvende verzoeken kunnen niet opnieuw worden afgespeeld.",
      "Ook weigeringen komen ondertekend terug (geblokkeerd, geen partner, op de blokkeerlijst). Daarna vraagt de afzender nog maar eens per 30 minuten.",
      "Elke node publiceert een ondertekend **manifest**: beheerder, privacycontact, rechtsgebied, hostingland, de niveaus die hij aanbiedt en de versie van de netwerkovereenkomst die hij heeft aanvaard.",
    ],
  },
  liste: {
    h: "De serverlijst en de rootsleutels",
    p: "Welke sleutels bij het netwerk horen, staat in de **serverlijst**. Die is alleen geldig met handtekeningen van **2 van de 3 rootsleutels**. Hun privé-delen liggen offline bij aparte bewaarders; de publieke delen zitten vast in de code — zo controleert elke node de lijst zelf en hoeft niemand een downloadserver te vertrouwen.",
    li: [
      "De lijst is een **register** (server, sleutel, beheerder, land, hash van het manifest) en een **blokkeerlijst**.",
      "Alleen een **hogere versie** vervangt de huidige — een oude lijst kan niet opnieuw worden ingespeeld.",
      "Een vermelde server wordt alleen geaccepteerd met **zijn** vermelde sleutel.",
      "Een geblokkeerde server krijgt en levert niets meer, ook niet via andere nodes, en zijn data wordt overal verwijderd.",
    ],
    p2: "Waarom 2 van 3? Eén verloren of gestolen sleutel richt niets aan: hij kan in zijn eentje geen lijst ondertekenen en het netwerk ook niet beletten een nieuwe te ondertekenen.",
  },
  arbeit: {
    h: "Een werksleutel voor de routine",
    p: "De rootsleutels worden zo weinig mogelijk gebruikt. De dagelijkse documenten — de **versies van de analyse** uit deel 7 en de vrijgegeven codeversies — worden ondertekend door een **werksleutel**. De roots stellen die aan in de serverlijst, alleen voor dit doel, en alleen zij kunnen hem vervangen of intrekken. Wordt hij ingetrokken of verloopt hij, dan tellen zijn documenten meteen niet meer.",
  },
  relay: {
    h: "Doorgeven — zonder de boodschapper te hoeven vertrouwen",
    p: "Niet elke node is directe partner van elke andere. Data reist daarom ook **via tussenliggende nodes** (relay). De truc: de boodschapper hoeft niet te worden vertrouwd.",
    li: [
      "De **thuisnode ondertekent elke vermelding** (een bewijs). Tussenliggende nodes geven hem ongewijzigd door — ze kunnen niets veranderen en niets binnensmokkelen wat de thuisnode niet heeft ondertekend.",
      "De ontvanger controleert de handtekening met de sleutel van de thuisnode **uit de serverlijst**. Hij slaat een vermelding alleen op als het bewijs geldig is en zegt dat de rider netwerkbreed deelt.",
      "Een bewijs dat later opnieuw wordt ingespeeld, heeft geen effect en wordt niet doorgegeven.",
      "Details (niveau 2) reizen alleen over verbindingen waarbij beide kanten niveau 2 toestaan. Eventdata van een federatiebreed event is **verzegeld** voor de organiserende node (X25519, AES-GCM) — tussenliggende nodes kunnen ze niet lezen.",
      "Elke 6 uur ondertekent elke thuisnode een lijst van wat hij in het netwerk heeft. Wat er niet op staat, verwijderen de ontvangers; zonder geldige lijst sinds 7 dagen verdwijnt de data van die thuisnode.",
    ],
    p2: "Elke beheerder beslist voor zijn eigen node of hij data van anderen überhaupt doorgeeft, en kan een node volledig blokkeren.",
  },
  loeschen: {
    h: "Ook verwijderen reist mee",
    p: "Wat is doorgegeven, moet terug te halen zijn. Daarom neemt verwijderen dezelfde wegen als de data:",
    li: [
      "Verwijdert een rider een sessie, trekt hij zijn toestemming in of verwijdert hij zijn account, dan stuurt de thuisnode **ondertekende verwijdermarkeringen**.",
      "Die reizen langs dezelfde weg als de data — meestal zijn de kopieën binnen enkele minuten overal weg.",
      "Verwijdermarkeringen worden alleen geaccepteerd met een bewijs van de thuisnode, precies voor dit soort verwijdering.",
    ],
  },
  next: {
    h: "Hoe het verdergaat",
    p: "In deel 9: wat er gebeurt als een node uitvalt — hoe een reserveserver van dezelfde beheerder een draaiende kopie bijhoudt en inspringt, en hoe horloges en apps hem vanzelf vinden.",
  },
  bild: {
    wurzeln: "Rootsleutels", zweiVonDrei: "2 van 3 tekenen · offline bewaard", liste: "Serverlijst", listeInhalt: "nodes · sleutels · beheerders · blokkades",
    arbeit: "Werksleutel", arbeitInhalt: "analyseversies · releases", heimat: "Thuisnode", weiter: "Tussenliggende node",
    empfaenger: "Ontvangende node", signiert: "ondertekent de vermelding", unveraendert: "geeft ongewijzigd door", prueft: "controleert de handtekening",
    schluesselVon: "sleutel van de thuisnode", links: "Wie bij het netwerk hoort", rechts: "Hoe data reist", cap:
      "Links: de rootsleutels ondertekenen de serverlijst, die elke node met zijn sleutel noemt; voor routinedocumenten stellen ze een werksleutel aan. Rechts: de thuisnode ondertekent elke vermelding, tussenliggende nodes geven hem ongewijzigd door, de ontvanger controleert de handtekening met de sleutel van de thuisnode uit de serverlijst.",
  },
  g: {
    knoten: "Node {x}", anfrage: "Verzoek", zeit: "tijd ±5 min", an: "aan: node B", signatur: "handtekening van A",
    privat: "privésleutel blijft hier", prueft: "controleert met A’s publieke sleutel", wiederholt: "zelfde verzoek opnieuw → geweigerd",
    version: "Versie", server: "Server", schluessel: "Sleutel", betreiber: "Beheerder", land: "Land", gesperrt: "geblokkeerd",
    signaturen: "handtekeningen", alt: "ouder", neu: "nieuwer", nurHoeher: "alleen een hogere versie vervangt de huidige",
    selten: "zelden · offline", setztEin: "stelt aan · doel · geldig tot", routine: "ondertekent de routine",
    fassung: "Analyseversie", freigabe: "Vrijgegeven codeversie", entzogen: "ingetrokken → documenten ongeldig",
    gastgeber: "Organiserende node", versiegelt: "verzegeld voor organisator", kannNicht: "kan het niet lezen", oeffnet: "opent en analyseert",
    loescht: "Rider verwijdert", marke: "ondertekende verwijdermarkering", weg: "kopie verwijderd", minuten: "meestal binnen minuten",
    cap1: "Elk verzoek draagt de tijd, de ontvanger en de handtekening van de afzender. De ontvanger controleert die met de publieke sleutel van de afzender; een verzoek dat een tweede keer wordt afgespeeld, wordt geweigerd.",
    cap2: "De serverlijst noemt elke node met zijn sleutel, beheerder en land, plus de geblokkeerde. Ze heeft 2 van de 3 roothandtekeningen nodig, en alleen een hogere versie vervangt de huidige.",
    cap3: "De rootsleutels stellen de werksleutel één keer aan, voor een doel en een periode. Hij ondertekent de routine; ingetrokken of verlopen tellen zijn documenten meteen niet meer.",
    cap4: "Eventdata is verzegeld voor de organiserende node. Tussenliggende nodes geven het verzegelde pakket door, maar kunnen het niet openen.",
    cap5: "Een verwijdering reist als ondertekende markering langs dezelfde wegen als de data — de kopieën verdwijnen overal.",
  },
};
export default t;
