import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: kaksi Garmin-lisenssiä, mitä verkkoon menee ja mitä ei koskaan";

const t: N9 = {
  back: "← Osa 8: Luottamus ilman keskusta",
  h1: "Osa 9: Legal stuff",
  subtitle: "Kaksi Garmin-lisenssiä, kaksi sääntökokoelmaa — mitä verkkoon saa mennä, mitä ei koskaan, ja miksi on olemassa valitsin",
  intro:
    "Garmin-kellot tavoittavat pumpfoil.orgin kahta reittiä. Oma **Connect IQ -sovelluksemme** tallentaa kellossa ja lataa puhelimen kautta suoraan meille. Tai ajaja yhdistää **Garmin Connectin**, ja Garmin lähettää meille saman ajon aktiviteettitiedoston. Teknisesti kyse on samasta ajosta — juridisesti ne ovat kaksi eri reittiä, kumpikin oman Garmin-lisenssinsä alla. Osasta 7 lähtien ajon tulokset voivat kulkea verkon muille palvelimille. Tämä osa kertoo, mitä se tarkoittaa Garmin-datalle.",
  wege: {
    h: "Kaksi reittiä, kaksi lisenssiä",
    p: "Molemmat lisenssit edellyttävät tietosuojaselostetta, suostumusta ja poistamista pyynnöstä. Ero on siinä, mitä ne sanovat datan luovuttamisesta eteenpäin.",
    ciq: {
      titel: "Tallennettu Connect IQ -sovelluksellamme", tag: "mukana", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Tietosuojaseloste, joka kertoo, mitä keräämme, säilytämme ja **luovutamme eteenpäin** (kohta I.a).",
        "Sijainti vain opt-inin jälkeen (I.c); data vain ajajan **nimenomaisella ennakkosuostumuksella** ja vain siihen tarkoitukseen (I.d).",
        "Mitään ei säilytetä suostumuksen perumisen tai poistopyynnön jälkeen (I.d ii).",
      ],
    },
    gc: {
      titel: "Garmin Connectin toimittama", tag: "odottaa", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "API:n dataa vain sen muotoiluun, näyttämiseen ja käyttöön **omassa sovelluksessamme** (4.1).",
        "Ei rajapintaa, joka välittää datan **kolmansien osapuolten alustoille** ilman Garminin kirjallista hyväksyntää (5.2 o) — muiden ylläpitäjien palvelimet ovat tällaisia alustoja.",
        "Missä tahansa dataa näytetään tai välitetään, lähde pysyy näkyvissä: **Garmin [laitemalli]** (6.4).",
      ],
    },
    frage:
      "Yksi Connect IQ -lisenssin lause jättää tulkinnanvaraa: se kieltää myymästä, vuokraamasta tai siirtämästä käyttäjän aktiviteetteja koskevaa dataa, jonka **saamme Garminilta** (I.d iii). Luemme sen tarkoittavan dataa, jonka Garmin toimittaa — ei sitä, mitä oma sovelluksemme tallentaa kellossa; sama lisenssi kutsuu sitä meille eikä Garminille toimitetuksi dataksi. Pyydämme Garminia vahvistamaan tämän.",
  },
  daten: {
    h: "Mitä verkkoon menee — ja mitä ei koskaan",
    p: "Sessiokohtaisesti ja vain ajajan opt-inilla (osa 7). Kiihtyvyysdata ja raakatallenteet eivät tasoilla 1 ja 2 koskaan poistu kotipalvelimelta.",
    zeilen: [
      { stufe: "Taso 1", wer: "kaikki kumppanipalvelimet", was: "Näyttönimi, maa, profiilikuva · aloitusaika (tai vain tasatunti) · laji, varusteet, paikan nimi jos sallittu, laite · luvut omasta analyysistamme: lennot, matka ja aika foililla, huippunopeus, paras lento, pumppaukset, lentävät spurtit · kuva ajon muodosta ilman karttaa, koordinaatteja tai aikoja" },
      { stufe: "Taso 2", wer: "ajajan valitsemat palvelimet", was: "Lennot yksitellen · reitti harvennettuna enintään 600 pisteeseen (kukin lento enintään 400, nopeuden kanssa), siirrettynä kauas, jos paikka on piilotettu · syke pisteittäin vain erillisellä luvalla" },
      { stufe: "Ei koskaan", wer: "", was: "Kiihtyvyysdata ja muu anturien raakadata · alkuperäinen FIT-tiedosto · GPS-tallenne täydellä tarkkuudella · mitään mainontaan, datan myyntiin tai tekoälyn koulutukseen" },
    ],
    p2: "Tarkka kenttäluettelo ja sen toteuttava koodi ovat julkisia: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Kunnes Garmin on päättänyt",
    li: [
      "**Garmin Connectin** aktiviteetit pysyvät pumpfoil.orgissa (ja omalla varapalvelimellamme, sama ylläpitäjä). Ne eivät mene muiden ylläpitäjien palvelimille.",
      "Jos **oma sovelluksemme** tallensi saman ajon myös, verkko saa sen sijaan tämän tallenteen tulokset — laskettuna ja ajan tasalla pidettynä Garmin-version rinnalla.",
      "**Paikalliset tulostaulukot ja ennätykset** pumpfoil.orgissa käyttävät kuten ennenkin parempaa tallennetta.",
      "**Koko verkon Performance Board** ja **globaalit eventit** käyttävät vain versiota, jonka saa jakaa — jotta jokainen palvelin näyttää samat luvut.",
      "**Itse lataamasi FIT-tiedostot** ovat omia tiedostojasi: ne ovat mukana kuten mikä tahansa muu tallenne.",
    ],
  },
  umschalter: {
    h: "Valitsin session tiedoissa",
    p: "Jos ajo on olemassa molempina versioina ja ne eroavat, sessiosivu näyttää **Datalähde: Garmin Connect / Pumpfoil-sovellus**. Täällä lasketaan parempi tallenne; verkossa lasketaan sovelluksen tallenne. Valitsin näyttää molemmat, jottei kukaan ihmettele, miksi luvut muualla ovat hieman erilaiset.",
    beispiel: "Esimerkki joulukuulta 2026: Garmin-tiedosto 14 lentoa, sovelluksen tallenne 13 lentoa — sama ajo, sama ajaja.",
  },
  garmin: {
    h: "Mitä kysymme Garminilta",
    p: "Pyydämme Garminilta kirjallisesti kahta asiaa: hyväksyntää ottaa Garmin Connectin aktiviteetit mukaan vaihtoon ajajan suostumuksella, lähdemerkinnällä ja koko verkon kattavalla poistolla — sekä vahvistusta, että oman sovelluksemme tallenteet ovat meidän jaettavissamme suostumuksella. Kun vastaus tulee, yksi ainoa valitsin palvelimella muuttaa säännöt; sovelluspäivitystä ei tarvita.",
  },
  hinweis: "Ei oikeudellista neuvontaa — näin me luemme sopimukset. Jokainen kohta on lainattu kohtanumeroineen tiedostossa [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin-kello", app: "Pumpfoil-sovellus", appUnter: "Connect IQ · lataa suoraan", gc: "Garmin Connect",
    gcUnter: "aktiviteettitiedosto Garminilta", server: "pumpfoil.org", netz: "Verkko", teilt: "jaettu suostumuksella",
    bleibt: "pysyy, kunnes Garmin päättää", eigene: "jos sovellus tallensi myös: se versio",
    cap: "Sama ajo voi tavoittaa pumpfoil.orgin kahta reittiä. Connect IQ -sovelluksemme tallenteet ovat mukana verkossa ajajan suostumuksella. Garmin Connectin aktiviteetit pysyvät pumpfoil.orgissa, kunnes Garmin on päättänyt — jos sovelluksemme tallensi saman ajon, verkko saa sen sijaan sen version.",
  },
};
export default t;
