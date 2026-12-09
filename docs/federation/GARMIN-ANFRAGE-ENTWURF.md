# Entwurf: Anfrage an Garmin (Federation / plattformuebergreifende Bestenlisten)

Stand 09.12.2026, **Entwurf — nicht verschickt**. Empfaenger: connect-support@developer.garmin.com (GCDP Rev H 6.6 nennt
diese Adresse). Absender: die Adresse des Garmin-Connect-Zugangs. Grundlage: `GARMIN-REGELN.md` (Abschnitt C0 = Datenliste).

**Erledigt 09.12.2026:** Schalter `FED_GARMIN_NUR_EIGENE=1` ist auf pumpfoil.org an (Commit 8b30ab10f) — die Zusage im dritten Absatz stimmt.

---

**Subject:** Approval request (Agreement Rev H, 5.2(o)) and notice (5.1(n), 6.6): cross-platform pump foil leaderboards — plus one Connect IQ question

Hello Garmin Connect Developer Program team,

I run Pumpfoil (pumpfoil.org), a free and open-source (AGPL) tracker for pump foiling, a small water sport. Riders
record sessions with watches and phones of many brands — including our own Connect IQ app "Pumpfoil" — and we detect runs,
pumps and speeds with one shared, public algorithm. Our Garmin Connect integration (Activity API, Starter Access, approved
5 November 2026) imports activities of riders who link their account.

**What we are building.** The sport is spread over a handful of small apps and platforms, each with its own leaderboard
and none of them complete. To give riders one fair ranking, we built an open network ("federation"): each platform
operator runs its own server with the same open-source analysis, and the servers exchange each rider's results — only if
that rider explicitly agrees, and only at the level the rider chooses. The goal is the best for the sport: one set of
records and events across all devices and apps, with no lock-in and no advertising, data sales or AI training.

**Where Garmin data stands today.** Until we have your decision, activities that reach us through Garmin Connect are
**not** shared with servers of other operators. Riders who use Garmin Connect can still take part in the network with
sessions that our own Connect IQ app recorded and uploaded directly to our server — not with activities delivered by the
Garmin Connect API. Servers that we operate ourselves (a standby server with the same host, Hetzner in Germany) receive a
full copy for failover; they are not third parties.

**1. Request for written approval under section 5.2(o).** We would like to include activities received through the API
in this exchange. Exactly this would leave our server, per activity, for riders who opt in:

- *Level 1* (all partner servers): display name, country, profile picture; start time (or only the full hour), sport,
  equipment, place name (optional), device model; numbers computed by our own analysis — number of runs, distance and time
  on the foil, total distance, top speed, best run, pump count, flying sprints (100/200/300 m, 1 min); a picture of the
  ride's shape without map, coordinates or timestamps.
- *Level 2* (only servers the rider picks individually): the runs one by one (start, duration, distance, speeds, pumps);
  the track thinned to at most 600 positions (each run at most 400 positions with speed), shifted far away if the rider
  hides the location; heart rate per point only if the rider separately allows it.
- **Never**: raw sensor data (accelerometer, gyroscope), the original FIT file, or the full-resolution GPS recording.

Safeguards: explicit opt-in per rider with easy withdrawal; withdrawal or deletion removes the data from every server in
the network; the network agreement binds all operators to the same rules, including that device and source stay visible and are passed on, following the manufacturer’s attribution rules (section 4.4); the data is never used for AI training or
evaluation; receiving servers must show the source as "Garmin [device model]".

**2. Notice under 5.1(n) and 6.6.** Please treat this as our notice of the change in infrastructure (partner servers
that could receive Garmin Device Sourced Data) and of the new display. Partner servers show the activity like we do: the
session page names the device ("Garmin [device model]"); leaderboards and feeds list rider, numbers and date without the
device. Please tell us if lists also need the attribution — we would add it per entry or as a header line. Screenshots
are attached. We will not share API data with other operators before your answer.

**3. A question on the Connect IQ License Agreement, Exhibit A, I.d(iii).** Our Connect IQ app records GPS, speed,
heart rate and accelerometer data itself and uploads it directly to our server through the phone. Does this data count as
"data concerning a user or the user's activities you receive from Garmin" in the sense of I.d(iii)? If not, we would
continue to share it under the rider's explicit consent as described above. If yes, we would ask for the same approval as
in point 1. We could not find another channel for Connect IQ licensing questions — please forward this if another team is
responsible.

A six-page overview of the network is attached ("Pumpfoil Federation — an overview for Garmin"). The software and the full
list of exchanged fields are public: https://github.com/kechel/pumpfoil (folder
docs/federation). I am happy to provide anything else you need.

Best regards,
[Name]
Pumpfoil — https://pumpfoil.org
[E-Mail des Garmin-Zugangs]

---

**Anhang 1 (fertig):** Flyer `PRIVAT/pitch/2026-12-09-garmin/flyer.pdf` im privaten Repo (6 Seiten, englisch, ohne
Preise, Partnernamen und Wasserzeichen; Seite „Garmin data" mit der Datenliste). Bauen: `python3 PRIVAT/pitch/bauen.py garmin`.

**Anhang 2 (fertig, 09.12.2026):** Screenshots aus dem Testnetz (node1 zeigt Sessions anderer Knoten) in
`PRIVAT/pitch/2026-12-09-garmin/screenshots/`: 1 Session-Seite beim Partner mit „Tracked with … on Garmin [Geraet]“ unter dem
Titel, 2 Bestenliste/Rekorde (ohne Geraet je Zeile), 3 Feed mit Partner-Sessions, 4 Performance-Board. Zeilen vom Testknoten
eines Partners sind herausgeschnitten bzw. unkenntlich.

**Frueher geplant:** Screenshots Session-Seite beim Partner (mit „Garmin [Geraet]"), Bestenliste, Feed-Kachel,
Formbild. Vor dem Senden pruefen: Link zum Repo-Ordner, Datum der GCDP-Freigabe, Satz „no advertising" (stimmt fuer
pumpfoil.org; die Netzvereinbarung erlaubt Partnern ein Schaufenster — ggf. umformulieren).
