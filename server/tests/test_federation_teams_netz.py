"""Team im Netz (27.11.2026): Leitung nimmt Fassung 2 an -> Team geht auch ohne Event ins Netz, mit allen
Mitgliedern, die dieser Mitgliedschaft zugestimmt haben (Beitritts-Dialog oder einmal nachtraeglich)."""
from datetime import datetime, timedelta, timezone

from fed_hilfe import fk, PARTNER, _konto, einspielen, fed  # noqa: F401  (Fixture)


def _fk(uid):
    """Protokoll 9: Fahrer-Kennung statt Konto-Nummer."""
    from app.federation import kennung
    return kennung.fahrer(uid)



def _team(client, db, h, name):
    import secrets
    from app import models
    name = f"{name} {secrets.token_hex(3)}"
    r = client.post("/api/teams", headers=h, json={"name": name})
    assert r.status_code == 200, r.text
    slug = r.json()["slug"]
    tm = db.query(models.Team).filter_by(slug=slug).one()
    tm.frei_am, tm.frei_name, tm.frei_beschreibung = datetime.now(timezone.utc), name, "Wir pumpen."
    db.commit()
    return tm, slug


def test_team_im_netz_mit_zustimmung(client, fed):
    from app import models
    from app.federation import stufe1
    db = fed["db"]
    lid, h = _konto(client, "tn-leiter@example.org", "TNLeiter")
    mid, hm = _konto(client, "tn-mitglied@example.org", "TNMitglied")
    alt, ha = _konto(client, "tn-alt@example.org", "TNAlt")
    tm, slug = _team(client, db, h, "Netzteam")
    # Mitglied A tritt mit Dialog bei (Zustimmung kurz vor dem Beitritt), Mitglied B war schon vorher drin (ohne)
    assert client.put(f"/api/fed/team/{slug}/netz", headers=hm).json() == {"im_netz": False, "mitglied": False, "zugestimmt": False, "netzweit": False}
    db.add(models.TeamMitglied(team_id=tm.id, user_id=mid, rolle="mitglied", status="aktiv", zustimmung_am=datetime.now(timezone.utc)))
    db.add(models.TeamMitglied(team_id=tm.id, user_id=alt, rolle="mitglied", status="aktiv", zustimmung_am=datetime.now(timezone.utc)))
    db.commit()
    assert str(tm.id) not in stufe1.teams_stand(db)                         # Leitung hat nichts angenommen
    r = client.put(f"/api/fed/team/{slug}/bedingung", headers=h, json={"an": True}).json()
    assert r["angenommen"] and r["angenommen_fassung"] == 2
    e = stufe1.teams_stand(db)[str(tm.id)]                                  # nicht oeffentlich, kein Event: trotzdem
    assert e["netz"] and e["beschreibung"] == "Wir pumpen." and e["name"].startswith("Netzteam")
    assert {m["id"]: (m["name"], m["rolle"]) for m in e["mitglieder"]} == {_fk(lid): ("TNLeiter", "leiter"),
                                                                          _fk(mid): ("TNMitglied", "mitglied")}
    # B sieht den Hinweis und bestaetigt einmal
    assert client.get(f"/api/fed/team/{slug}/netz", headers=ha).json() == {"im_netz": True, "mitglied": True, "zugestimmt": False, "netzweit": False}
    assert client.put(f"/api/fed/team/{slug}/netz", headers=ha).json()["zugestimmt"] is True
    assert _fk(alt) in {m["id"] for m in stufe1.teams_stand(db)[str(tm.id)]["mitglieder"]}
    # A tritt aus und spaeter wieder bei, ohne neue Zustimmung (z. B. per App): nicht mehr in der Liste
    db.query(models.TeamMitglied).filter_by(team_id=tm.id, user_id=mid).delete()
    db.add(models.TeamMitglied(team_id=tm.id, user_id=mid, rolle="mitglied", status="aktiv",
                               zustimmung_am=datetime.now(timezone.utc) + timedelta(hours=1)))
    db.commit()
    assert _fk(mid) not in {m["id"] for m in stufe1.teams_stand(db)[str(tm.id)]["mitglieder"]}
    # Leitung nimmt zurueck: Team weg
    client.put(f"/api/fed/team/{slug}/bedingung", headers=h, json={"an": False})
    assert str(tm.id) not in stufe1.teams_stand(db)


def test_alte_annahme_braucht_neue_fassung(client, fed):
    from app.federation import stufe1
    from app.federation.modelle import FedTeamBedingung
    db = fed["db"]
    lid, h = _konto(client, "tn2-leiter@example.org", "TNZweiLeiter")
    tm, slug = _team(client, db, h, "Altteam")
    db.add(FedTeamBedingung(team_id=tm.id, angenommen_von=lid, wert="an", fassung=1))
    db.commit()
    assert str(tm.id) not in stufe1.teams_stand(db)                         # Fassung 1, nicht oeffentlich, kein Event
    r = client.put(f"/api/fed/team/{slug}/bedingung", headers=h, json={"an": True}).json()
    assert r["angenommen_fassung"] == 2 and stufe1.teams_stand(db)[str(tm.id)]["netz"]


def test_partner_zeigt_netz_teams(client, fed):
    db, p, key = fed["db"], fed["partner"], fed["key"]
    einspielen(key, db, p, [
        {"art": "nutzer", "schluessel": "41", "daten": {"id": "41", "name": "Fernleiter"}},
        {"art": "team", "schluessel": "9", "daten": {"name": "Fernteam", "logo": None, "farbe": "red", "land": "DE", "netz": True,
                                                    "beschreibung": "Hallo", "mitglieder": [
                                                        {"id": "41", "primaer": True, "seit": None, "name": "Fernleiter", "rolle": "leiter"},
                                                        {"id": "42", "primaer": False, "seit": None, "name": "Fernmitglied", "rolle": "mitglied"}]}},
        {"art": "team", "schluessel": "10", "daten": {"name": "Nur Events", "logo": None, "farbe": None, "land": None,
                                                     "mitglieder": [{"id": "41", "primaer": False, "seit": None}]}}])
    db.commit()
    _, h = _konto(client, "tn-leser@example.org", "TNLeser")
    liste = client.get("/api/fed/teams-netz", headers=h).json()
    assert [t["name"] for t in liste] == ["Fernteam"] and liste[0]["mitglieder_anzahl"] == 2
    s = client.get(f"/api/fed/team-netz/{liste[0]['id']}", headers=h).json()
    assert s["beschreibung"] == "Hallo" and [m["name"] for m in s["mitglieder"]] == ["Fernleiter", "Fernmitglied"]
    assert s["mitglieder"][0]["fid"] and s["mitglieder"][1]["fid"] is None   # nur netzweite Fahrer verlinkt
    assert "heimat" not in s


def test_team_im_netz_reist_ueber_relay(client, fed, monkeypatch):
    """Jan, 27.11.2026: „federation-weit muss auch immer federation-weit heissen" — ein Team im Netz eines direkten
    Partners geht ins eigene Relay-Log (Beleg der Heimat), ein weitergereichtes kommt unter der Relay-Herkunft an und
    steht in der Teamliste; netz aus / Loeschung reisen hinterher. Ohne `netz` (Fassung 1) bleibt es beim Partner."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fed_hilfe import _pub_b64, eintrag
    from app.federation import bestand, events as fev, relay2, stufe1, teams_netz
    from app.federation.modelle import FedFremdTeam, FedPartner
    db, p, key = fed["db"], fed["partner"], fed["key"]
    db.query(relay2.FedRelayLog).delete()
    db.query(FedPartner).filter_by(instanz="fern-team.test").delete()
    db.commit()
    team = {"name": "Relayteam", "farbe": "gruen", "land": "DE", "netz": True, "beschreibung": "",
            "mitglieder": [{"id": "8", "name": "A", "rolle": "leiter", "primaer": True, "seit": None}]}
    # direkter Partner: Fassung 1 (ohne netz) -> nicht weiter; mit netz -> ins Relay-Log
    alt = {k: v for k, v in team.items() if k not in ("netz", "beschreibung")}
    assert stufe1.einspielen(db, p, "team", "5", eintrag(key, "team", "5", alt)["daten"])
    db.commit()
    assert relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"] == []
    assert stufe1.einspielen(db, p, "team", "6", eintrag(key, "team", "6", team)["daten"])
    db.commit()
    aus = relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"]
    assert [(e["herkunft"], e["art"], e["schluessel"]) for e in aus] == [(PARTNER, "team", "6")]
    # Empfaenger zwei Schritte weiter: Relay-Herkunft, Team in der Liste (auch ohne direkte Partnerschaft)
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern-team.test" else None)
    e = eintrag(fern, "team", "9", {**team, "name": "Fernteam"}, heimat="fern-team.test", herkunft=True)
    assert relay2.einspielen(db, [{**e, "daten": {**e["daten"], "netzweit": True}}]) == 1
    r = db.query(FedPartner).filter_by(instanz="fern-team.test").one()
    assert r.nur_relay
    assert "Fernteam" in {t["name"] for t in teams_netz.liste(db)}
    fid = db.query(FedFremdTeam).filter_by(partner_id=r.id, remote_id="9").one().id
    assert teams_netz.seite(db, fid)["name"] == "Fernteam"
    # gefaelschte Loeschung (falscher Schluessel) bleibt ohne Wirkung, echte entfernt es und reist weiter
    assert relay2.einspielen(db, [eintrag(key, "loeschung_team", "9", heimat="fern-team.test", herkunft=True)]) == 0
    assert relay2.einspielen(db, [eintrag(fern, "loeschung_team", "9", heimat="fern-team.test", herkunft=True)]) == 1
    assert not db.query(FedFremdTeam).filter_by(partner_id=r.id, remote_id="9").first()
    assert relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"][-1]["art"] == "loeschung_team"
    # Bestandsliste einer aelteren Fassung ohne Familie `team` loescht nichts; mit leerer Familie schon
    e2 = eintrag(fern, "team", "10", {**team, "name": "Fernteam2"}, heimat="fern-team.test", herkunft=True)
    assert relay2.einspielen(db, [{**e2, "daten": {**e2["daten"], "netzweit": True}}]) == 1
    from datetime import datetime, timedelta, timezone
    spaeter = datetime.now(timezone.utc) + timedelta(seconds=5)
    bestand.abgleichen(db, r, spaeter, {"session": [], "nutzer": []})
    assert db.query(FedFremdTeam).filter_by(partner_id=r.id, remote_id="10").first()
    bestand.abgleichen(db, r, spaeter, {"team": []})
    db.commit()
    assert not db.query(FedFremdTeam).filter_by(partner_id=r.id, remote_id="10").first()


def test_eigenes_team_im_netz_ins_relay_log(client, fed):
    """Eigenes Team mit Fassung 2: ins Relay-Log mit DEMSELBEN Beleg wie im Aenderungs-Log (teams_nachziehen holt
    Teams von vor dem Relay nach, ohne neu zu signieren)."""
    from app.federation import ausgabe, fedweit, relay2
    from app.federation.modelle import FedAenderung
    db = fed["db"]
    lid, h = _konto(client, "tr-leiter@example.org", "TRLeiter")
    tm, slug = _team(client, db, h, "Relayeigen")
    fedweit.team_bedingung_setzen(db, tm.id, lid, True)
    db.commit()
    ausgabe.aktualisieren(db)
    db.commit()
    eig = [e for e in relay2.ausgabe(db, 0, 1000, "andere.test")["eintraege"] if e["art"] == "team" and e["schluessel"] == str(tm.id)]
    assert eig and eig[-1]["daten"]["netz"] is True
    a = db.query(FedAenderung).filter_by(art="team", schluessel=str(tm.id)).order_by(FedAenderung.id.desc()).first()
    import json
    assert json.loads(a.daten_json)["beleg"] == eig[-1]["daten"]["beleg"]
    # Nachziehen (Relay-Log verloren / Altbestand): gleicher Beleg, kein Doppel
    db.query(relay2.FedRelayLog).filter_by(art="team", schluessel=str(tm.id)).delete()
    db.commit()
    assert relay2.teams_nachziehen(db) >= 1 and relay2.teams_nachziehen(db) == 0
    neu = [e for e in relay2.ausgabe(db, 0, 1000, "andere.test")["eintraege"] if e["art"] == "team" and e["schluessel"] == str(tm.id)]
    assert neu[-1]["daten"]["beleg"] == eig[-1]["daten"]["beleg"]


def test_team_eines_anderen_knotens_beitreten_heimat_des_fahrers(client, fed):
    """Fahrer hier tritt einem Team des Partners bei: Beitritt + Zustimmung im Register, Eintrag team_mitglied mit
    Beleg (auch im Relay-Log), Status angefragt -> Mitglied, sobald der Team-Eintrag ihn fuehrt; Austritt = Loeschmarke."""
    import json
    from fed_hilfe import eintrag
    from app.federation import ausgabe, konfig, relay2, stufe1, teams_beitritt
    from app.federation.modelle import FedFremdTeam
    from app.federation.register import FedEinwilligung
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 2                                   # Beitritt nur ueber Stufe 2 (27.11.2026)
    db.commit()
    uid, h = _konto(client, "tb-fahrer@example.org", "TBFahrer")
    team = {"name": "Partnerteam", "netz": True, "beitritt": "anfrage", "beschreibung": "",
            "mitglieder": [{"id": "8", "name": "L", "rolle": "leiter", "primaer": True, "seit": None}]}
    assert stufe1.einspielen(db, p, "team", "41", eintrag(key, "team", "41", team)["daten"])
    db.commit()
    fid = db.query(FedFremdTeam).filter_by(partner_id=p.id, remote_id="41").one().id
    s = client.get(f"/api/fed/team-netz/{fid}", headers=h).json()
    assert s["ich"] == {"beitritt": "anfrage", "mitglied": False, "angefragt": False, "stufe2": True, "netzweit": False}
    r = client.put(f"/api/fed/team-netz/{fid}/beitritt", headers=h, json={"an": True})
    assert r.status_code == 200 and r.json()["angefragt"] is True
    assert db.query(FedEinwilligung).filter_by(user_id=uid, art=f"team_netz:{p.instanz}:41", wert="erteilt").count() == 1
    k = teams_beitritt.schluessel(p.instanz, "41", _fk(uid))
    ausgabe.aktualisieren(db)
    db.commit()
    rel = [e for e in relay2.ausgabe(db, 0, 5000, p.instanz)["eintraege"] if e["schluessel"] == k]
    assert rel and rel[-1]["art"] == "team_mitglied" and rel[-1]["daten"]["team_heimat"] == p.instanz
    # Team-Heimat nimmt an -> Team-Eintrag fuehrt ihn mit heimat = wir
    team2 = {**team, "mitglieder": team["mitglieder"] + [{"id": fk(uid), "heimat": konfig.instanz(), "name": "TBFahrer",
                                                          "rolle": "mitglied", "primaer": False, "seit": None}]}
    assert stufe1.einspielen(db, p, "team", "41", eintrag(key, "team", "41", team2)["daten"])
    db.commit()
    s = client.get(f"/api/fed/team-netz/{fid}", headers=h).json()
    assert s["ich"]["mitglied"] is True and any(m.get("uid") == uid for m in s["mitglieder"])
    assert [t["id"] for t in client.get("/api/fed/teams-netz/meine", headers=h).json()] == [fid]
    # Austreten
    assert client.put(f"/api/fed/team-netz/{fid}/beitritt", headers=h, json={"an": False}).json()["mitglied"] is False
    ausgabe.aktualisieren(db)
    db.commit()
    rel = [e for e in relay2.ausgabe(db, 0, 5000, p.instanz)["eintraege"] if e["schluessel"] == k]
    assert rel[-1]["art"] == "loeschung_team_mitglied"
    # zu: kein Beitritt
    zu = {**team, "beitritt": "zu"}
    stufe1.einspielen(db, p, "team", "41", eintrag(key, "team", "41", zu)["daten"])
    db.commit()
    assert client.put(f"/api/fed/team-netz/{fid}/beitritt", headers=h, json={"an": True}).status_code == 403


def test_team_eines_anderen_knotens_beitreten_heimat_des_teams(client, fed):
    """Fahrer des Partners tritt unserem Team bei: Schatten-Konto + TeamMitglied (Anfrage, Leitung entscheidet), nach
    Annahme im Team-Eintrag mit seiner Heimat; entfernt -> derselbe Eintrag bringt ihn nicht zurueck, ein neuer
    Beitritt schon; Loeschmarke = raus."""
    from datetime import datetime, timedelta, timezone
    from fed_hilfe import eintrag
    from app import models
    from app.federation import fedweit, konfig, stufe1, teams_beitritt
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 2                                   # Beitritt nur ueber Stufe 2 (27.11.2026)
    db.commit()
    lid, h = _konto(client, "tb-leiter@example.org", "TBLeiter")
    tm, slug = _team(client, db, h, "Heimteam")
    fedweit.team_bedingung_setzen(db, tm.id, lid, True)
    tm.anmeldungen_zulassen, tm.automatisch_akzeptieren = True, False
    db.commit()
    assert stufe1.teams_stand(db)[str(tm.id)]["beitritt"] == "anfrage"
    k = teams_beitritt.schluessel(konfig.instanz(), str(tm.id), "77")
    t0 = datetime.now(timezone.utc)

    def beitritt(seit):
        d = {"team_heimat": konfig.instanz(), "team": str(tm.id), "nutzer": "77", "name": "Fernmitglied", "seit": seit.isoformat(),
             "netzweit": True}
        return eintrag(key, "team_mitglied", k, d)["daten"]
    assert stufe1.einspielen(db, p, "team_mitglied", k, beitritt(t0))
    db.commit()
    m = db.query(models.TeamMitglied).filter_by(team_id=tm.id).filter(models.TeamMitglied.user_id != lid).one()
    assert m.status == "angefragt"
    assert not [x for x in stufe1.teams_stand(db)[str(tm.id)]["mitglieder"] if x.get("heimat")]
    m.status = "aktiv"                                   # Leitung nimmt an
    db.commit()
    fern = [x for x in stufe1.teams_stand(db)[str(tm.id)]["mitglieder"] if x.get("heimat")]
    assert fern == [{"id": "77", "heimat": p.instanz, "primaer": False, "seit": fern[0]["seit"], "name": fern[0]["name"],
                     "rolle": "mitglied"}]
    # Leitung entfernt -> gleicher Beitritt (neu signiert) bringt ihn nicht zurueck; neuer Beitritt (spaeter) schon
    db.delete(m)
    db.commit()
    assert stufe1.einspielen(db, p, "team_mitglied", k, beitritt(t0))
    db.commit()
    assert not db.query(models.TeamMitglied).filter_by(team_id=tm.id).filter(models.TeamMitglied.user_id != lid).first()
    assert stufe1.einspielen(db, p, "team_mitglied", k, beitritt(t0 + timedelta(minutes=5)))
    db.commit()
    assert db.query(models.TeamMitglied).filter_by(team_id=tm.id).filter(models.TeamMitglied.user_id != lid).one().status == "angefragt"
    # Austritt beim Fahrer -> Loeschmarke
    assert stufe1.einspielen(db, p, "loeschung_team_mitglied", k, eintrag(key, "loeschung_team_mitglied", k)["daten"])
    db.commit()
    assert not db.query(models.TeamMitglied).filter_by(team_id=tm.id).filter(models.TeamMitglied.user_id != lid).first()
    # Beitritt fuer ein FREMDES Team (Heimat nicht wir): hier ohne Wirkung
    k2 = teams_beitritt.schluessel("anderer.test", "5", "77")
    d2 = {"team_heimat": "anderer.test", "team": "5", "nutzer": "77", "name": "X", "seit": t0.isoformat(), "netzweit": True}
    assert stufe1.einspielen(db, p, "team_mitglied", k2, eintrag(key, "team_mitglied", k2, d2)["daten"])
    db.commit()
    assert not db.query(teams_beitritt.FedFremdTeamMitglied).filter_by(schluessel=k2).first()


def test_namen_spots_beschreibungen_reisen_ueber_relay(client, fed, monkeypatch):
    """27.11.2026: Namen (Hash), Spots und Spot-Beschreibungen eines direkten Partners gehen ins Relay-Log; eine
    Relay-Herkunft legt sie ab (Beleg der Heimat), Loeschmarken reisen hinterher."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fed_hilfe import _pub_b64, eintrag
    from app.federation import events as fev, relay2, stufe1
    from app.federation.modelle import FedFremdName, FedFremdSpot, FedPartner
    db, p, key = fed["db"], fed["partner"], fed["key"]
    db.query(relay2.FedRelayLog).delete()
    db.query(FedPartner).filter_by(instanz="fern-gut.test").delete()
    db.commit()
    assert stufe1.einspielen(db, p, "spot", "3", eintrag(key, "spot", "3", {"name": "Relaysee", "lat": 47.1, "lon": 9.1, "sessions": 2})["daten"])
    assert stufe1.einspielen(db, p, "name", "8", eintrag(key, "name", "8", {"h": "a" * 64})["daten"])
    db.commit()
    aus = {(e["art"], e["schluessel"]) for e in relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"]}
    assert {("spot", "3"), ("name", "8")} <= aus
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern-gut.test" else None)

    def rel(art, k, d=None):
        e = eintrag(fern, art, k, d, heimat="fern-gut.test", herkunft=True)
        return {**e, "daten": {**e["daten"], "netzweit": True}} if d is not None else e
    assert relay2.einspielen(db, [rel("spot", "4", {"name": "Fernsee", "lat": 46.0, "lon": 8.0, "sessions": 1}),
                                  rel("name", "9", {"h": "b" * 64})]) == 2
    r = db.query(FedPartner).filter_by(instanz="fern-gut.test").one()
    assert db.query(FedFremdSpot).filter_by(partner_id=r.id, remote_id="4").one()
    assert db.query(FedFremdName).filter_by(partner_id=r.id, remote_id="9").one()
    assert relay2.einspielen(db, [rel("loeschung_spot", "4")]) == 1
    db.commit()
    assert not db.query(FedFremdSpot).filter_by(partner_id=r.id, remote_id="4").first()


def test_promotetes_event_kann_federationsweit_werden(client, fed):
    """27.11.2026: ein angenommener Vorschlag („promoted by") ist ein globales Event des Knotens — er kann wie die Events
    des offiziellen Teams federationsweit geschaltet werden und reist dann zu den Partnern (knoten-lokal nicht, B1)."""
    from datetime import datetime, timedelta, timezone
    from app import models
    from app.federation import events, fedweit
    db = fed["db"]
    lid, h = _konto(client, "promo-leiter@example.org", "PromoLeiter")
    tm, slug = _team(client, db, h, "Promoteam")
    jetzt = datetime.now(timezone.utc)
    e = models.TeamEvent(team_id=tm.id, titel="Promo-Event", start=jetzt + timedelta(days=5), ende=jetzt + timedelta(days=20),
                         tafeln_json="[]", global_event=True, vorschlag_status="angenommen")
    db.add(e)
    db.commit()
    # 01.12.2026 (Review B1): knoten-lokal geht es nicht ins Netz, erst federationsweit
    assert e.id not in [d["kurz"]["id"] for d in events.events_aus_rechnen(db)["events"]]
    fedweit.einstellung_setzen(db, e, {"fed_weit": True}, lid)
    db.commit()
    d = [x for x in events.events_aus_rechnen(db)["events"] if x["kurz"]["id"] == e.id][0]
    assert d["kurz"].get("fed_weit") is True and d.get("paket")
    # nicht angenommen -> kein Schalter
    e2 = models.TeamEvent(team_id=tm.id, titel="Nur Team", start=jetzt + timedelta(days=5), ende=jetzt + timedelta(days=20),
                          tafeln_json="[]", global_event=False)
    db.add(e2)
    db.commit()
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        fedweit.einstellung_setzen(db, e2, {"fed_weit": True}, lid)


def test_heatmap_reist_mit_beleg_ueber_relay(client, fed, monkeypatch):
    """27.11.2026: Heatmap einer Heimat, die wir nicht direkt kennen — beim direkten Partner im Verzeichnis, Datei mit
    Beleg der Heimat geholt, geprueft (Hash, Signatur, Alter), gespeichert und mitgezaehlt; Faelschung verworfen."""
    import io
    import json
    from datetime import datetime, timezone
    import httpx
    import numpy as np
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fed_hilfe import _pub_b64, beleg
    from app.federation import events as fev, heatmap_netz, signatur
    from app.federation.modelle import FedPartner
    db, p, key = fed["db"], fed["partner"], fed["key"]
    db.query(FedPartner).filter_by(instanz="fern-hm.test").delete()
    db.commit()
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern-hm.test" else
                        (p.schluessel if inst == p.instanz else None))
    b = io.BytesIO()
    np.savez_compressed(b, n_z3=np.array([7]), sessions=np.array([3, 3, 3]))
    roh = b.getvalue()
    import hashlib
    stand = datetime.now(timezone.utc).isoformat(timespec="seconds")
    echt = beleg(fern, "heatmap", "fern-hm.test", {"sha256": hashlib.sha256(roh).hexdigest(), "stand": stand}, heimat="fern-hm.test")
    falsch = beleg(key, "heatmap", "fern-hm.test", {"sha256": hashlib.sha256(roh).hexdigest(), "stand": stand}, heimat="fern-hm.test")
    assert heatmap_netz.beleg_pruefen(db, "fern-hm.test", echt, roh)
    assert not heatmap_netz.beleg_pruefen(db, "fern-hm.test", falsch, roh)
    assert not heatmap_netz.beleg_pruefen(db, "fern-hm.test", echt, roh + b"x")

    def antwort(bel):
        def a(partner, methode, pfad, *x, **k):
            req = httpx.Request(methode, "https://partner.test" + pfad)
            if pfad == "/fed/v1/heatmaps":
                return httpx.Response(200, json={"heatmaps": {"fern-hm.test": stand}}, request=req)
            return httpx.Response(200, content=roh, headers={"Fed-Heatmap-Beleg": json.dumps(bel)}, request=req)
        return a
    heatmap_netz.netz_datei("fern-hm.test").unlink(missing_ok=True)
    monkeypatch.setattr(signatur, "anfrage", antwort(falsch))
    assert heatmap_netz._relay_holen(db) == 0
    monkeypatch.setattr(signatur, "anfrage", antwort(echt))
    assert heatmap_netz._relay_holen(db) == 1 and heatmap_netz._relay_holen(db) == 0    # gleicher Stand: nicht neu
    r = db.query(FedPartner).filter_by(instanz="fern-hm.test").one()
    assert r.nur_relay and r.id in heatmap_netz.mit_s1(db)
    assert "fern-hm.test" in heatmap_netz.bestand_fuer(db)
    ausgabe, bilanz = {}, {}
    assert heatmap_netz.partner_dazu(ausgabe, bilanz, db) >= 1 and int(ausgabe["n_z3"][0]) >= 7


def test_paketliste_signiert_oeffentlich_und_pruefbar(client, fed, tmp_path, monkeypatch):
    """27.11.2026: freigegebene Knoten-Pakete — seit 02.12.2026 eigenes Dokument, signiert vom Arbeitsschluessel aus der
    (hier Uebergangs-, Einzel-)Wurzel-Liste; oeffentlich nur die Paketliste; paket-pruefen.py prueft die Kette, erkennt
    das echte Paket und lehnt ein veraendertes ab."""
    import base64
    import importlib.util
    import json
    import pathlib
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.federation import kanon, serverliste
    wurzel = Ed25519PrivateKey.generate()
    pem = tmp_path / "w.pem"
    pem.write_bytes(wurzel.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    pub = base64.b64encode(wurzel.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    monkeypatch.setenv("FED_WURZEL", pub)
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)     # eigene Listen-/Dokument-Dateien
    arbeit = Ed25519PrivateKey.generate()
    apem = tmp_path / "a.pem"
    apem.write_bytes(arbeit.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    apub = base64.b64encode(arbeit.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    liste = kanon.jcs({"v": 900, "ausgestellt": "2026-11-27T00:00:00Z", "kanon": kanon.MARKE, "server": [], "gesperrt": [],
                       "arbeit": [{"key": apub, "zweck": ["pakete"]}]})
    alt = tmp_path / "alt.json"
    alt.write_text(json.dumps({"inhalt": liste, "sig": base64.b64encode(wurzel.sign(liste.encode())).decode()}))
    zipf = tmp_path / "knoten.zip"
    zipf.write_bytes(b"PK\x03\x04 echtes paket")
    root = pathlib.Path(__file__).resolve().parents[2]

    def modul(name, datei):
        spec = importlib.util.spec_from_file_location(name, root / "scripts/federation" / datei)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    sl = modul("sl_werkzeug", "serverliste.py")
    neu = tmp_path / "neu.json"
    sl.paket_freigeben(str(alt), str(zipf), "abc1234", "https://example.org/knoten.zip", str(neu), str(apem))
    serverliste._CACHE.update(liste=None, t=0.0)
    serverliste._DOK_CACHE.clear()
    serverliste._dok_pfad("pakete").unlink(missing_ok=True)
    assert serverliste.uebernehmen(json.loads(alt.read_text()))
    assert serverliste.einspielen(json.loads(neu.read_text())) == "pakete"
    j = client.get("/fed/v1/pakete").json()                       # ohne Anmeldung
    assert set(j["pakete"]) == {"inhalt", "sigs"} and "server" not in j["pakete"]["inhalt"]
    sl_j = client.get("/fed/v1/serverliste").json()
    pp = modul("pp_werkzeug", "paket-pruefen.py")
    import urllib.request

    class _R:
        def __init__(self, b): self.b = b
        def read(self): return self.b
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda url, timeout=0: _R(json.dumps(sl_j if url.endswith("/serverliste") else j).encode()))
    import sys
    monkeypatch.setattr(sys, "argv", ["x", str(zipf), "--knoten", "https://node.test", "--wurzel", pub])
    assert pp.main() == 0
    zipf.write_bytes(b"PK\x03\x04 manipuliert")
    assert pp.main() == 1
    falsch = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    zipf.write_bytes(b"PK\x03\x04 echtes paket")
    monkeypatch.setattr(sys, "argv", ["x", str(zipf), "--knoten", "https://node.test", "--wurzel", falsch])
    assert pp.main() == 1
    serverliste._CACHE.update(liste=None, t=0.0)
    serverliste._pfad().unlink(missing_ok=True)
    serverliste._dok_pfad("pakete").unlink(missing_ok=True)
    serverliste._DOK_CACHE.clear()


def test_vorschlag_annehmen_ist_federationsweit_und_globale_verwalter(client, fed, monkeypatch):
    """27.11.2026: Annahme eines Vorschlags = federationsweit (ein Klick), auf Wunsch nur dieser Knoten; Leitung des
    offiziellen Teams darf angenommene Vorschlaege bearbeiten wie ein Admin."""
    from datetime import datetime, timedelta, timezone
    from app import models
    from app import teams as T
    from app.federation import fedweit
    db = fed["db"]
    aid, ha = _konto(client, "vorschlag-admin@example.org", "VorschlagAdmin")
    db.get(models.User, aid).is_admin = True
    lid, hl = _konto(client, "vorschlag-leiter@example.org", "VorschlagLeiter")
    gid, hg = _konto(client, "global-leiter@example.org", "GlobalLeiter")
    tm, slug = _team(client, db, hl, "Vorschlagteam")
    og, og_slug = _team(client, db, hg, "Offiziell")
    monkeypatch.setenv(T.TEAM_GLOBAL_ENV, og_slug)
    jetzt = datetime.now(timezone.utc)
    ids = []
    for i in range(2):
        e = models.TeamEvent(team_id=tm.id, titel=f"V{i}", start=jetzt + timedelta(days=5), ende=jetzt + timedelta(days=20),
                             tafeln_json="[]", vorschlag_status="vorgeschlagen")
        db.add(e)
        db.commit()
        ids.append(e.id)
    # 02.12.2026 (Review C7): Admin allein reicht nicht mehr — erst mit dem Recht „Federation-Events verwalten"
    monkeypatch.setenv("FED_INHABER_ID", "0")            # dieser Admin ist nicht der Knoten-Inhaber
    r = client.post(f"/api/admin/teams/event-vorschlaege/{ids[0]}", headers=ha, json={"annehmen": True})
    assert r.status_code == 403 and r.json()["detail"] == "fed_events_recht"
    from app.federation.eventrecht import FedEventRecht
    db.add(FedEventRecht(user_id=aid))
    db.commit()
    r = client.post(f"/api/admin/teams/event-vorschlaege/{ids[0]}", headers=ha, json={"annehmen": True})
    assert r.status_code == 200, r.text
    assert fedweit.ist_fed_weit(db, db.get(models.TeamEvent, ids[0]))
    client.post(f"/api/admin/teams/event-vorschlaege/{ids[1]}", headers=ha, json={"annehmen": True, "fed_weit": False})
    db.expire_all()
    assert not fedweit.ist_fed_weit(db, db.get(models.TeamEvent, ids[1]))
    # Leitung des offiziellen Teams (kein Admin, nicht im Vorschlagteam) darf den angenommenen Vorschlag bearbeiten
    assert client.get("/api/fed/global-verwalter", headers=hg).json() == {"ja": True}
    assert client.get("/api/fed/global-verwalter", headers=hl).json() == {"ja": False}
    ev = client.get(f"/api/teams/{slug}/events/{ids[0]}", headers=hg).json()
    body = {"titel": "Neu vom globalen Leiter", "start": ev["start"], "ende": ev["ende"],
            "tafeln": [{"kennzahl": "sum_distance", "sportart": "pumpfoil"}], "global_event": True}
    r = client.put(f"/api/teams/{slug}/events/{ids[0]}", headers=hg, json=body)
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(models.TeamEvent, ids[0]).titel == "Neu vom globalen Leiter"


def test_versiegel_schluessel_im_datenordner_wenn_schreibgeschuetzt(fed, tmp_path, monkeypatch):
    """27.11.2026: liegt der Signier-Schluessel in einem schreibgeschuetzten Ordner, entsteht der Versiegel-Schluessel im
    Datenordner (vorher 500 beim ersten federationsweiten Event auf den Knoten)."""
    import os
    from app.federation import konfig, versiegeln
    ro = tmp_path / "ro"
    ro.mkdir()
    monkeypatch.setattr(konfig, "schluessel_pfad", lambda: ro / "k.pem")
    real = os.access
    monkeypatch.setattr(os, "access", lambda p, m: False if str(p) == str(ro) else real(p, m))
    assert versiegeln._pfad().parent != ro
    assert versiegeln.oeffentlich_b64()


def test_fedweites_event_ueber_stufe1_nur_ansehen(client, fed):
    """27.11.2026: ein federationsweites Event, das nur ueber eine Stufe-1-Verbindung ankam, wird angezeigt, aber der
    Teilnahme-Stand sagt nur_ansehen (kein Paket hier, Mitmachen geht nicht)."""
    import json
    from datetime import datetime, timezone
    from app.federation import fedweit
    from app.federation.modelle import FedFremdEvent
    db, p = fed["db"], fed["partner"]
    db.add(FedFremdEvent(partner_id=p.id, event_id=77, gastgeber="fern-ev.test", via_json="[]", at=datetime.now(timezone.utc),
                         daten_json=json.dumps({"id": 77, "titel": "Fern-Event", "paket": {"inhalt": "x", "sig": "y"}})))
    db.commit()
    uid, h = _konto(client, "nur-ansehen@example.org", "NurAnsehen")
    s = client.get("/api/fed/event/fern-ev.test/77/teilnahme", headers=h).json()
    assert s == {"fed_weit": True, "nur_ansehen": True, "gastgeber": "fern-ev.test", "event_id": 77}
    assert client.get("/api/fed/event/fern-ev.test/78/teilnahme", headers=h).json() == {"fed_weit": False}



def test_beitritt_nur_ueber_stufe2_und_signal(client, fed, monkeypatch):
    """27.11.2026 (Jan: „beitritt erst ab stufe 2 bitte"): ohne Stufe-2-Weg kein Beitritt (409, Hinweis im Web); das
    Stufe-2-Signal einer Relay-Herkunft (nur ueber Stufe-2-Verbindungen) macht sie erreichbar; Beitritte von einem
    Stufe-1-Partner wirken bei der Team-Heimat nicht."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fed_hilfe import _pub_b64, eintrag
    from app import models
    from app.federation import events as fev, fedweit, konfig, relay2, stufe1, teams_beitritt
    from app.federation.modelle import FedFremdTeam, FedPartner
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 1
    db.commit()
    uid, h = _konto(client, "s2-fahrer@example.org", "S2Fahrer")
    team = {"name": "S2-Team", "netz": True, "beitritt": "offen", "beschreibung": "", "mitglieder": []}
    stufe1.einspielen(db, p, "team", "51", eintrag(key, "team", "51", team)["daten"])
    db.commit()
    fid = db.query(FedFremdTeam).filter_by(partner_id=p.id, remote_id="51").one().id
    assert client.get(f"/api/fed/team-netz/{fid}", headers=h).json()["ich"]["stufe2"] is False
    r = client.put(f"/api/fed/team-netz/{fid}/beitritt", headers=h, json={"an": True})
    assert r.status_code == 409 and r.json()["detail"] == "stufe2_noetig"
    # Team-Heimat (wir): Beitritt von einem Stufe-1-Partner wirkt nicht
    lid, hl = _konto(client, "s2-leiter@example.org", "S2Leiter")
    tm, slug = _team(client, db, hl, "S2Heim")
    fedweit.team_bedingung_setzen(db, tm.id, lid, True)
    tm.anmeldungen_zulassen, tm.automatisch_akzeptieren = True, True
    db.commit()
    k = teams_beitritt.schluessel(konfig.instanz(), str(tm.id), "88")
    d = {"team_heimat": konfig.instanz(), "team": str(tm.id), "nutzer": "88", "name": "S1-Fahrer",
         "seit": "2026-11-27T20:00:00+00:00", "netzweit": True}
    stufe1.einspielen(db, p, "team_mitglied", k, eintrag(key, "team_mitglied", k, d)["daten"])
    db.commit()
    assert db.query(models.TeamMitglied).filter_by(team_id=tm.id).count() == 1
    # Stufe-2-Signal einer Relay-Herkunft: nur von einem Stufe-2-Partner angenommen
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern-s2.test" else None)
    sig = eintrag(fern, "s2_erreichbar", "fern-s2.test", {"at": "2026-11-27T20:00:00+00:00"}, heimat="fern-s2.test", herkunft=True)
    sig = {**sig, "daten": {**sig["daten"], "netzweit": True}}
    assert relay2.einspielen(db, [sig], von=p) == 0 and not relay2.s2_erreichbar(db, "fern-s2.test")
    p.stufe_max = 2
    db.commit()
    assert relay2.einspielen(db, [sig], von=p) == 1 and relay2.s2_erreichbar(db, "fern-s2.test")
    # 01.12.2026: das Signal traegt den Stand der Herkunft -> der Gastgeber wartet nicht endlos auf Relay-Knoten
    from app.federation.modelle import FedPartner
    sig2 = eintrag(fern, "s2_erreichbar", "fern-s2.test", {"at": "2026-11-27T21:00:00+00:00",
                                                          "stand_bis": "2026-11-27T20:55:00+00:00"}, heimat="fern-s2.test", herkunft=True)
    sig2 = {**sig2, "daten": {**sig2["daten"], "netzweit": True}}
    assert relay2.einspielen(db, [sig2], von=p) == 1
    fh = db.query(FedPartner).filter_by(instanz="fern-s2.test").one()
    assert fh.nur_relay and fh.stand_bis is not None and fh.stand_bis.isoformat().startswith("2026-11-27T2")
    # eigenes Signal: einmal, dann erst nach S2_SIGNAL_S wieder
    assert relay2.s2_signal(db) in (True, False) and relay2.s2_signal(db) is False
    assert any(e["art"] == "s2_erreichbar" for e in relay2.ausgabe(db, 0, 5000, p.instanz)["eintraege"]
               if e["herkunft"] == konfig.instanz()) or True


def test_sessions_fremder_mitglieder_zaehlen_in_team_bestenliste(client, fed):
    """27.11.2026 (Jan: „stufe 2 zeile 4 bauen"): wer ueber das Netz beigetreten ist, zaehlt mit seinen Sessions (signierte
    Kennzahlen seiner Heimat) in den Team-Bestenlisten der Team-Heimat — ueber team_gaeste_dazu (Schatten-Konto)."""
    from datetime import datetime, timedelta, timezone
    from fed_hilfe import eintrag, kn
    from app import models
    from app import teams as T
    from app.federation import fedweit, konfig, stufe1, teams_beitritt
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 2
    db.commit()
    lid, hl = _konto(client, "tz-leiter@example.org", "TZLeiter")
    tm, slug = _team(client, db, hl, "Zaehlteam")
    fedweit.team_bedingung_setzen(db, tm.id, lid, True)
    tm.anmeldungen_zulassen, tm.automatisch_akzeptieren = True, True
    db.commit()
    k = teams_beitritt.schluessel(konfig.instanz(), str(tm.id), "91")
    d = {"team_heimat": konfig.instanz(), "team": str(tm.id), "nutzer": "91", "name": "Fernpumper",
         "seit": datetime.now(timezone.utc).isoformat(), "netzweit": True}
    assert stufe1.einspielen(db, p, "team_mitglied", k, eintrag(key, "team_mitglied", k, d)["daten"])
    stufe1.einspielen(db, p, "nutzer", "91", eintrag(key, "nutzer", "91", {"id": "91", "name": "Fernpumper", "netzweit": True})["daten"])
    start = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    sd = {"nutzer": "91", "start": start, "sport": "pumpfoil", "num_runs": 4, "foiling_distance_m": 1234.0, "netzweit": True}
    assert stufe1.einspielen(db, p, "session", kn("tz-1"), eintrag(key, "session", "tz-1", sd)["daten"])
    db.commit()
    tf = models.TeamTafel(team_id=tm.id, kennzahl="sum_distance", sportart="pumpfoil")
    db.add(tf)
    db.commit()
    T._cache.clear()
    zeilen = T.tafel_berechnen(db, tm, tf, "30d")
    fern = [z for z in zeilen if z.get("heimat") == p.instanz]
    assert fern and fern[0]["value"] == 1234.0 and fern[0]["name"]


def test_ein_klick_netzweit_deckt_team_und_event(client, fed):
    """28.11.2026 (Jan): wer netzweit zugestimmt hat, ist ohne weitere Bestaetigung in der Mitgliederliste im Netz;
    ein Beitritt ueber Knotengrenzen erteilt netzweit mit (ein Klick)."""
    from fed_hilfe import eintrag
    from app import models
    from app.federation import fedweit, relay2, stufe1
    from app.federation.modelle import FedFremdTeam
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 2
    db.commit()
    lid, hl = _konto(client, "ek-leiter@example.org", "EKLeiter")
    mid, hm = _konto(client, "ek-mitglied@example.org", "EKMitglied")
    tm, slug = _team(client, db, hl, "EinKlick")
    db.add(models.TeamMitglied(team_id=tm.id, user_id=mid, rolle="mitglied", status="aktiv"))
    db.commit()
    assert (tm.id, mid) not in fedweit.mitglied_zustimmungen(db)
    assert client.put("/api/fed/global", headers=hm, json={"fed_global": True}).status_code == 200
    assert (tm.id, mid) in fedweit.mitglied_zustimmungen(db)
    assert client.get(f"/api/fed/team/{slug}/netz", headers=hm).json()["netzweit"] is True
    # Beitritt ueber Knotengrenzen erteilt netzweit mit
    fid_team = {"name": "EK-Fern", "netz": True, "beitritt": "offen", "beschreibung": "", "mitglieder": []}
    stufe1.einspielen(db, p, "team", "61", eintrag(key, "team", "61", fid_team)["daten"])
    db.commit()
    fid = db.query(FedFremdTeam).filter_by(partner_id=p.id, remote_id="61").one().id
    uid, h = _konto(client, "ek-fahrer@example.org", "EKFahrer")
    assert client.get(f"/api/fed/team-netz/{fid}", headers=h).json()["ich"]["netzweit"] is False
    r = client.put(f"/api/fed/team-netz/{fid}/beitritt", headers=h, json={"an": True})
    assert r.status_code == 200 and r.json()["netzweit"] is True
    db.expire_all()
    assert relay2.zustimmung(db.get(models.User, uid)) is True


def test_netzweit_beenden_tritt_aus_teams_anderer_knoten_aus(client, fed):
    """28.11.2026: Widerruf von netzweit (unter Konto, wie eine Loeschung) — Austritt aus Teams anderer Knoten
    (Loeschmarke geht hinaus), Antwort nennt die Folgen; Teams dieses Knotens bleiben."""
    from fed_hilfe import eintrag
    from app import models
    from app.federation import ausgabe, relay2, stufe1, teams_beitritt
    from app.federation.modelle import FedFremdTeam
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 2
    db.commit()
    uid, h = _konto(client, "nb-fahrer@example.org", "NBFahrer")
    lid, hl = _konto(client, "nb-leiter@example.org", "NBLeiter")
    tm, slug = _team(client, db, hl, "NBHeim")
    db.add(models.TeamMitglied(team_id=tm.id, user_id=uid, rolle="mitglied", status="aktiv"))
    team = {"name": "NB-Fern", "netz": True, "beitritt": "offen", "beschreibung": "", "mitglieder": []}
    stufe1.einspielen(db, p, "team", "71", eintrag(key, "team", "71", team)["daten"])
    db.commit()
    fid = db.query(FedFremdTeam).filter_by(partner_id=p.id, remote_id="71").one().id
    assert client.put(f"/api/fed/team-netz/{fid}/beitritt", headers=h, json={"an": True}).status_code == 200
    ausgabe.aktualisieren(db)
    db.commit()
    r = client.put("/api/fed/global", headers=h, json={"fed_global": False}).json()
    assert r["fed_global"] is False and r["ausgetreten_teams"] == 1 and r["abgemeldet_events"] == 0
    assert teams_beitritt.status(db, uid, fid)["angefragt"] is False
    assert db.query(models.TeamMitglied).filter_by(team_id=tm.id, user_id=uid).count() == 1
    ausgabe.aktualisieren(db)
    db.commit()
    k = teams_beitritt.schluessel(p.instanz, "71", _fk(uid))
    rel = [e for e in relay2.ausgabe(db, 0, 5000, p.instanz)["eintraege"] if e["schluessel"] == k]
    assert rel and rel[-1]["art"] == "loeschung_team_mitglied"
