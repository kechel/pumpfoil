import Foundation

// Texte der lesenden Kopie (docs/ERSATZ-SERVER.md, „Lesende Kopie", 01.12.2026). Loc.t fragt diese Tabelle fuer
// alle Schluessel `nurlesen.*`. Platzhalter: {host} = Name des Hauptservers, {min} = Minuten seit dem Datenstand.
// Je Schluessel ein eigenes Literal (Swift-Type-Checker, s. LocTeams.swift). Alle Sprachen aus Loc.langs, Mundarten mit.
enum LocLesekopie {
    /// nil = Schluessel unbekannt (dann sucht Loc.t weiter).
    static func t(_ key: String, _ lang: String) -> String? {
        let zeile: [String: String]
        switch key {
        case "nurlesen.leiste": zeile = leiste
        case "nurlesen.gesperrt": zeile = gesperrt
        case "nurlesen.anmelden": zeile = anmelden
        default: return nil
        }
        if let v = zeile[lang] { return v }
        if lang == "pt-PT", let v = zeile["pt"] { return v }
        if lang == "gsw" || lang == "de-AT", let v = zeile["de"] { return v }
        return zeile["en"]
    }

    private static let leiste: [String: String] = [
        "de": "{host} ist gerade nicht erreichbar. Du siehst eine Kopie (Stand vor {min} Min.). Aufnahmen werden weiter hochgeladen; Liken, Kommentieren und Einstellungen gehen wieder, sobald {host} zurück ist.",
        "gsw": "{host} isch grad nöd erreichbar. Du gsehsch e Kopie (Stand vor {min} Min.). Ufnahme wärded wiiter uufeglade; Liike, Kommentiere und Iistellige gönd wieder, sobald {host} zrugg isch.",
        "de-AT": "{host} ist grad ned erreichbar. Du siehst a Kopie (Stand vor {min} Min.). Aufnahmen werden weiter hochg'laden; Liken, Kommentieren und Einstellungen gehen wieder, sobald {host} zruck is.",
        "en": "{host} can't be reached right now. You're seeing a copy (as of {min} min ago). Recordings keep uploading; liking, commenting and settings work again as soon as {host} is back.",
        "fr": "{host} est injoignable pour le moment. Tu vois une copie (état d'il y a {min} min). Les enregistrements continuent d'être envoyés ; liker, commenter et les réglages refonctionnent dès que {host} est de retour.",
        "it": "{host} al momento non è raggiungibile. Stai vedendo una copia (aggiornata a {min} min fa). Le registrazioni continuano a essere caricate; like, commenti e impostazioni tornano a funzionare appena {host} è di nuovo online.",
        "es": "{host} no está disponible ahora mismo. Estás viendo una copia (de hace {min} min). Las grabaciones se siguen subiendo; dar like, comentar y los ajustes vuelven a funcionar en cuanto {host} esté de vuelta.",
        "fi": "{host} ei ole juuri nyt tavoitettavissa. Näet kopion (tilanne {min} min sitten). Tallenteet latautuvat edelleen; tykkäykset, kommentit ja asetukset toimivat taas heti, kun {host} on palannut.",
        "nl": "{host} is op dit moment niet bereikbaar. Je ziet een kopie (stand van {min} min geleden). Opnames worden gewoon verder geüpload; liken, reageren en instellingen werken weer zodra {host} terug is.",
        "cs": "{host} je teď nedostupný. Vidíš kopii (stav před {min} min). Záznamy se dál nahrávají; lajky, komentáře a nastavení zase půjdou, jakmile bude {host} zpátky.",
        "pl": "{host} jest teraz niedostępny. Widzisz kopię (stan sprzed {min} min). Nagrania nadal się wysyłają; lajki, komentarze i ustawienia znów zadziałają, gdy tylko {host} wróci.",
        "pt": "{host} está fora do ar no momento. Você está vendo uma cópia (de {min} min atrás). As gravações continuam sendo enviadas; curtir, comentar e as configurações voltam a funcionar assim que {host} voltar.",
        "pt-PT": "{host} está inacessível neste momento. Estás a ver uma cópia (de há {min} min). As gravações continuam a ser enviadas; gostar, comentar e as definições voltam a funcionar assim que {host} regressar.",
        "ja": "{host} に現在接続できません。表示中はコピーです（{min} 分前の状態）。記録のアップロードは続きます。いいね・コメント・設定は {host} が復旧しだい再び使えます。",
        "zh": "{host} 暂时无法访问。你看到的是一份副本（{min} 分钟前的数据）。记录仍会继续上传；点赞、评论和设置将在 {host} 恢复后重新可用。",
        "ru": "{host} сейчас недоступен. Ты видишь копию (данные {min} мин. назад). Записи продолжают загружаться; лайки, комментарии и настройки снова заработают, как только {host} вернётся.",
        "id": "{host} sedang tidak bisa dijangkau. Kamu melihat salinan (data {min} menit lalu). Rekaman tetap diunggah; menyukai, berkomentar, dan pengaturan bisa dipakai lagi begitu {host} kembali.",
        "nb": "{host} kan ikke nås akkurat nå. Du ser en kopi (status for {min} min siden). Opptak lastes fortsatt opp; liker, kommentarer og innstillinger virker igjen så snart {host} er tilbake.",
        "hr": "{host} trenutačno nije dostupan. Vidiš kopiju (stanje od prije {min} min). Snimke se i dalje učitavaju; lajkovi, komentari i postavke opet rade čim se {host} vrati.",
        "da": "{host} kan ikke nås lige nu. Du ser en kopi (status for {min} min. siden). Optagelser bliver stadig uploadet; likes, kommentarer og indstillinger virker igen, så snart {host} er tilbage.",
        "sv": "{host} går inte att nå just nu. Du ser en kopia (läge för {min} min sedan). Inspelningar laddas fortfarande upp; gilla, kommentera och inställningar fungerar igen så snart {host} är tillbaka.",
        "hu": "A(z) {host} most nem érhető el. Egy másolatot látsz ({min} perccel ezelőtti állapot). A felvételek feltöltése folytatódik; a lájkolás, a hozzászólás és a beállítások újra működnek, amint a(z) {host} visszatér.",
    ]

    private static let gesperrt: [String: String] = [
        "de": "Gerade nur lesend — das geht wieder, sobald {host} zurück ist.",
        "gsw": "Grad nur läsend — das gaht wieder, sobald {host} zrugg isch.",
        "de-AT": "Grad nur lesend — des geht wieder, sobald {host} zruck is.",
        "en": "Read-only right now — this works again as soon as {host} is back.",
        "fr": "Lecture seule pour le moment — ça refonctionne dès que {host} est de retour.",
        "it": "Al momento solo lettura — tornerà a funzionare appena {host} è di nuovo online.",
        "es": "Ahora mismo solo lectura — vuelve a funcionar en cuanto {host} esté de vuelta.",
        "fi": "Juuri nyt vain luku — tämä toimii taas heti, kun {host} on palannut.",
        "nl": "Op dit moment alleen lezen — dit werkt weer zodra {host} terug is.",
        "cs": "Teď jen pro čtení — zase to půjde, jakmile bude {host} zpátky.",
        "pl": "Teraz tylko odczyt — zadziała znowu, gdy tylko {host} wróci.",
        "pt": "No momento só leitura — volta a funcionar assim que {host} voltar.",
        "pt-PT": "Neste momento só leitura — volta a funcionar assim que {host} regressar.",
        "ja": "現在は閲覧のみです — {host} が復旧しだい再び使えます。",
        "zh": "当前仅可浏览 — {host} 恢复后即可再次使用。",
        "ru": "Сейчас только чтение — это снова заработает, как только {host} вернётся.",
        "id": "Saat ini hanya baca — ini bisa dipakai lagi begitu {host} kembali.",
        "nb": "Bare lesing akkurat nå — dette virker igjen så snart {host} er tilbake.",
        "hr": "Trenutačno samo čitanje — opet radi čim se {host} vrati.",
        "da": "Kun læsning lige nu — det virker igen, så snart {host} er tilbage.",
        "sv": "Bara läsläge just nu — det fungerar igen så snart {host} är tillbaka.",
        "hu": "Most csak olvasható — újra működik, amint a(z) {host} visszatér.",
    ]

    private static let anmelden: [String: String] = [
        "de": "Anmelden mit Google, Facebook oder Apple geht gerade nicht — bitte mit E-Mail und Passwort.",
        "gsw": "Aamälde mit Google, Facebook oder Apple gaht grad nöd — bitte mit E-Mail und Passwort.",
        "de-AT": "Anmelden mit Google, Facebook oder Apple geht grad ned — bitte mit E-Mail und Passwort.",
        "en": "Signing in with Google, Facebook or Apple doesn't work right now — please use email and password.",
        "fr": "La connexion avec Google, Facebook ou Apple ne fonctionne pas pour le moment — utilise ton e-mail et ton mot de passe.",
        "it": "L'accesso con Google, Facebook o Apple al momento non funziona — usa e-mail e password.",
        "es": "Ahora mismo no se puede iniciar sesión con Google, Facebook o Apple — usa tu correo y contraseña.",
        "fi": "Kirjautuminen Googlella, Facebookilla tai Applella ei juuri nyt toimi — käytä sähköpostia ja salasanaa.",
        "nl": "Inloggen met Google, Facebook of Apple werkt op dit moment niet — gebruik je e-mail en wachtwoord.",
        "cs": "Přihlášení přes Google, Facebook nebo Apple teď nefunguje — přihlas se e-mailem a heslem.",
        "pl": "Logowanie przez Google, Facebook lub Apple teraz nie działa — użyj e-maila i hasła.",
        "pt": "Entrar com Google, Facebook ou Apple não funciona no momento — use e-mail e senha.",
        "pt-PT": "Iniciar sessão com Google, Facebook ou Apple não funciona neste momento — usa o e-mail e a palavra-passe.",
        "ja": "現在、Google・Facebook・Apple でのログインはできません — メールアドレスとパスワードでログインしてください。",
        "zh": "暂时无法通过 Google、Facebook 或 Apple 登录 — 请使用邮箱和密码。",
        "ru": "Вход через Google, Facebook или Apple сейчас не работает — войди по почте и паролю.",
        "id": "Masuk dengan Google, Facebook, atau Apple sedang tidak bisa — silakan pakai email dan kata sandi.",
        "nb": "Innlogging med Google, Facebook eller Apple virker ikke akkurat nå — bruk e-post og passord.",
        "hr": "Prijava putem Googlea, Facebooka ili Applea trenutačno ne radi — prijavi se e-poštom i lozinkom.",
        "da": "Log ind med Google, Facebook eller Apple virker ikke lige nu — brug e-mail og adgangskode.",
        "sv": "Inloggning med Google, Facebook eller Apple fungerar inte just nu — använd e-post och lösenord.",
        "hu": "A Google-, Facebook- vagy Apple-bejelentkezés most nem működik — használd az e-mail-címed és a jelszavad.",
    ]
}
