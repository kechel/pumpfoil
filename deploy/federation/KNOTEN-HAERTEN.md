# Knoten haerten — Anleitung fuer neue und bestehende Knoten

Stand 22.11.2026 (Security-Review 2, R2-N1–N3; angewandt auf die Testknoten). Neue Knoten: `node-setup.sh` erledigt die Schritte
1–3 aus den Vorlagen; danach nur noch Schritt 0 (Proxy-IP) eintragen und die Pruefliste abarbeiten.

## 0. Vorher klaeren: wie wird der Knoten erreicht?

Nicht raten — mitschneiden. Der Dienst lauscht auf 8090; davor sitzt ein Reverse-Proxy (TLS, `https://<instanz>`).

    sudo timeout 120 tcpdump -nn -i <schnittstelle> 'tcp dst port 8090 and tcp[tcpflags] & tcp-syn != 0' | awk '{print $3}' | sed 's/\.[0-9]*$//' | sort | uniq -c

Das zeigt, wer TCP-Verbindungen aufbaut (die uvicorn-Logs zeigen dagegen schon die Adresse AUS X-Forwarded-For, solange
`--forwarded-allow-ips=*` gilt — daran sieht man den Proxy nicht). Typisches Bild (Beispieladressen):
- `192.0.2.10` = Reverse-Proxy,
- `192.0.2.0/24` = Knoten auf demselben Host (sprechen direkt auf 8090, `abruf_url`) und der eigene Abgleich-Timer
  (fragt die eigene interne Adresse); Knoten auf ANDEREN Hosts kommen ueber https, also ueber den Proxy.
Ist der Proxy nicht eindeutig: FED_PROXY_IP NICHT setzen (Vorgabe 127.0.0.1 = niemandem XFF glauben) und notieren.

## 1. SSH (R2-N2) — nie aussperren

1. Pruefen, wie wir hineinkommen: Schluessel-Login als eigener Admin-Nutzer (sudo ohne Passwort). Root hat keinen Schluessel und wird
   nicht gebraucht -> `PermitRootLogin no` (braeuchte man root, dann `prohibit-password`).
2. Drop-in (wirkt, weil `Include /etc/ssh/sshd_config.d/*.conf` in sshd_config OBEN steht — erste Angabe gewinnt):

       printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' | sudo tee /etc/ssh/sshd_config.d/10-pumpfoil.conf
       sudo sshd -t && sudo systemctl reload ssh

3. Die alte Sitzung offen lassen, aus einer NEUEN Verbindung pruefen: `ssh -o BatchMode=yes … true` klappt,
   `ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password …` wird abgelehnt. `sudo sshd -T | grep -i auth`.

## 2. Firewall (nftables, R2-N2) — mit Rueckfall

Regeln: eingehend nur lo, Antworten, ICMP, 22, und 8090 nur vom Proxy + Knotennetz; weitergeleitet nichts; ausgehend alles.

    table inet filter {
      chain input { type filter hook input priority 0; policy drop;
        iif lo accept; ct state established,related accept; ct state invalid drop
        ip protocol icmp accept; ip6 nexthdr icmpv6 accept
        tcp dport 22 accept
        tcp dport 8090 ip saddr { 192.0.2.10, 192.0.2.0/24 } accept }
      chain forward { type filter hook forward priority 0; policy drop; }
      chain output { type filter hook output priority 0; policy accept; } }

Einspielen MIT automatischem Ruecksetzen nach 2 Minuten:

    sudo nft -c -f /tmp/regeln.nft                                    # nur pruefen
    sudo systemd-run --on-active=120 --unit=nft-rueckfall /usr/sbin/nft flush ruleset
    sudo nft -f /tmp/regeln.nft

Dann binnen 2 min pruefen: neue SSH-Verbindung; vom Nachbarknoten `curl http://<intern>:8090/fed/v1/info`; von einem
Knoten auf dem anderen Host `curl https://<instanz>/fed/v1/info` (Proxy-Weg). Erst wenn alles geht:

    sudo systemctl stop nft-rueckfall.timer
    sudo install -m 755 /tmp/regeln.nft /etc/nftables.conf && sudo systemctl enable nftables

Geht etwas nicht: nichts tun, nach 2 min ist alles offen wie vorher.

## 3. Dienst (R2-N1, R2-N3)

`foil-node.service` aus diesem Ordner: `--forwarded-allow-ips=${FED_PROXY_IP}` (Vorgabe 127.0.0.1) und die systemd-
Sandbox (ProtectSystem=strict, ReadWritePaths nur Daten/Medien/Cache, PrivateTmp, NoNewPrivileges …). Proxy-IP als
Drop-in (oder `FED_PROXY_IP=` in server/.env):

    sudo cp /etc/systemd/system/foil-node.service /root/foil-node.service.vorher
    sudo install -m 644 deploy/federation/foil-node.service /etc/systemd/system/
    printf '[Service]\nEnvironment=FED_PROXY_IP=192.0.2.10\n' | sudo tee /etc/systemd/system/foil-node.service.d/proxy.conf
    sudo systemctl daemon-reload && sudo systemctl restart foil-node

Pruefen: `curl -s 127.0.0.1:8090/fed/v1/info`, `ps -o args= -C uvicorn | grep forwarded`, `systemctl show foil-node -p ProtectSystem`,
10 min `journalctl -u foil-node -u foil-fed-abgleich | grep -iE 'read-only|permission|traceback'`. Zurueck: die Kopie
aus /root wieder einsetzen.

## Pruefliste danach

- [ ] neue SSH-Verbindung mit Schluessel geht, Passwort wird abgelehnt
- [ ] `nft list ruleset` = Regeln oben, `systemctl is-enabled nftables` = enabled
- [ ] /fed/v1/info lokal, ueber den Nachbarknoten (intern) und ueber https (Proxy) = 200
- [ ] uvicorn mit `--forwarded-allow-ips=<Proxy>`; im Log stehen echte Client-Adressen (nicht nur der Proxy)
- [ ] Abgleich aller Partner ohne Fehler (`journalctl -u foil-fed-abgleich`), Session-Zahlen je Paar unveraendert
- [ ] Konformitaet stichprobenhaft (`konform.py partner <instanz>`)

## Fallen (22.11.2026)

- Die uvicorn-Logs taeuschen beim Ermitteln des Proxys (s. 0.) — tcpdump nehmen.
- Knoten auf demselben Host reden direkt auf 8090 (intern), auf verschiedenen Hosts ueber https: eine Firewall nur fuer
  den Proxy wuerde den Abgleich der Nachbarn brechen. Der Abgleich-Timer fragt die eigene interne Adresse (nicht lo).
- Ein Rechner ausserhalb des Knotennetzes erreicht 8090 nicht direkt — dort immer per SSH auf den Knoten.
- Verschachtelte Heredocs (`<<EOF` in `<<'EOF'`) beim Schreiben solcher Skripte: das innere EOF beendet das aeussere,
  der Rest laeuft als Shell. Regeln als Datei schreiben, nicht per Heredoc im Heredoc.
- `nftables.service` laedt beim Start `/etc/nftables.conf` — erst nach der Probe dorthin kopieren.
