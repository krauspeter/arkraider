# ArkRaider auf dem Heimserver in Betrieb nehmen

Schritt-für-Schritt-Anleitung für den ersten Einsatz auf dem Mini-PC (Roadmap M1a, Issue #8).
Dauer: etwa 45 Minuten, plus drei Tage Beobachtung.

> Persönliche Betriebsanleitung, deshalb auf Deutsch. Die Kurzfassung auf Englisch steht im
> README unter *Quick start* und *Operation*.

**Wenn du fertig bist, gilt:**
- Der Container läuft rund um die Uhr und startet nach einem Neustart des Servers von selbst.
- Treffer und `[OPS]`-Meldungen kommen per Telegram auf dein Handy.
- Healthchecks.io meldet sich, wenn der Server oder der Monitor stehen bleibt.
- Jede Nacht wird die Datenbank gesichert, und ein Restore ist einmal getestet.

---

## 0. Voraussetzungen prüfen

Per SSH auf dem Mini-PC:

```bash
docker --version                 # Docker Engine
docker compose version           # Compose v2 ("docker compose", nicht "docker-compose")
git --version
timedatectl | grep "Time zone"   # sollte Europe/Berlin sein
free -h                          # ArkRaider braucht unter 300 MB RAM
```

Fehlt die Zeitzone:

```bash
sudo timedatectl set-timezone Europe/Berlin
```

ArkRaider übernimmt die Zeitzone des Servers. Sie steuert nur, wie Uhrzeiten in Meldungen
angezeigt werden; gespeichert wird immer in UTC.

---

## 1. Telegram-Bot anlegen (am Handy, ca. 5 Min.)

1. Öffne in Telegram [@BotFather](https://t.me/BotFather) und sende `/newbot`.
2. Wähle einen Anzeigenamen (z. B. `ArkRaider`) und einen Benutzernamen, der auf `bot` endet
   (z. B. `arkraider_<dein-name>_bot`).
3. BotFather antwortet mit dem **Token** (`123456789:AA...`). Behandle ihn wie ein Passwort:
   Er gehört nur in die `.env` auf dem Server, nicht in Chats, Screenshots oder das Repo.
4. Öffne den neuen Bot und sende ihm irgendeine Nachricht, z. B. `hallo`. Ohne diese
   Nachricht darf der Bot dir nicht schreiben.
5. Chat-ID herausfinden: Öffne im Browser `https://api.telegram.org/bot<TOKEN>/getUpdates`
   (`<TOKEN>` ersetzen). In der Antwort steht `"chat":{"id":123456789,...}`; die Zahl ist die
   **Chat-ID**.

---

## 2. Healthchecks.io-Check anlegen (am PC, ca. 5 Min.)

Damit erfährst du es, wenn der ganze Server ausfällt. Das kann ArkRaider selbst nicht melden.

1. Kostenloses Konto auf [healthchecks.io](https://healthchecks.io) anlegen.
2. **Add Check**, Name `arkraider`.
3. Unter **Schedule**: Period **5 minutes**, Grace Time **10 minutes**.
   ArkRaider pingt bei jeder Runde, also etwa alle 2 Minuten.
4. Die **Ping-URL** kopieren (`https://hc-ping.com/<uuid>`).
5. Unter **Integrations** festlegen, wie du benachrichtigt wirst: E-Mail ist voreingestellt,
   Telegram gibt es als eigene Integration.

---

## 3. Repo auf den Server holen

```bash
sudo mkdir -p /opt/arkraider
sudo chown "$USER": /opt/arkraider
git clone https://github.com/krauspeter/arkraider.git /opt/arkraider
cd /opt/arkraider
```

Alle weiteren Befehle laufen in `/opt/arkraider`.

---

## 4. Konfiguration

### 4.1 `.env`: Geheimnisse und Einstellungen

```bash
cp .env.example .env
chmod 600 .env          # nur dein Benutzer darf sie lesen
nano .env
```

Diese Zeilen ausfüllen, alle anderen bleiben, wie sie sind:

```dotenv
ARKRAIDER_TELEGRAM_BOT_TOKEN=123456789:AA...     # aus Schritt 1
ARKRAIDER_TELEGRAM_CHAT_ID=123456789             # aus Schritt 1
ARKRAIDER_HEALTHCHECK_URL=https://hc-ping.com/...  # aus Schritt 2
```

Optional: Soll der Health-Endpoint auch im LAN erreichbar sein (z. B. für Home Assistant),
trägst du die LAN-IP des Servers ein. Nie `0.0.0.0`:

```dotenv
ARKRAIDER_HEALTH_BIND=192.168.1.50
```

`ARKRAIDER_WATCHLIST_PATH`, `ARKRAIDER_DATA_DIR` und den Health-Port setzt die Compose-Datei
selbst. Diese Werte in der `.env` haben im Container keine Wirkung.

### 4.2 `watchlist.yaml`: was überwacht wird

```bash
cp watchlist.example.yaml watchlist.yaml
nano watchlist.yaml
```

Prüfe vor allem die **UVPs** (`msrp`). Sie sind die Grundlage jedes Treffers.
Die Beispielwerte sind Stand 2026-12-09; die PS5 Pro (799,99 €) liegt bei Alternate zum
Beispiel bei 899,99 €. Wenn der Preis bis zu einem bestimmten Betrag über der UVP liegen darf,
setze `max_price` oder `tolerance_pct`.

### 4.3 Datenordner

Der Container läuft als Benutzer `10001`, nicht als root. Ihm muss der Datenordner gehören:

```bash
mkdir -p data
sudo chown 10001:10001 data
```

Darin liegen später `arkraider.db` (Historie), `backups/` und `snapshots/` (gespeicherte Seiten
nach Parser-Fehlern).

---

## 5. Bauen und vor dem Start prüfen

```bash
docker compose build
```

Der erste Build dauert ein paar Minuten, danach geht es schneller.

**Konfiguration prüfen:**

```bash
docker compose run --rm arkraider validate-config
```

Erwartet: Jede Watchlist-Zeile mit Limit und Seitenanzahl, am Ende
`Telegram: configured`. Bei einem Fehler nennt die Ausgabe die Zeile und den Grund.

**Telegram testen:**

```bash
docker compose run --rm arkraider notify-test
```

Erwartet: eine Testnachricht auf dem Handy. Kommt keine an, sind meist Token oder Chat-ID
falsch, oder du hast dem Bot in Schritt 1.4 noch nicht geschrieben.

**Eine Seite abrufen** (ein einzelner, höflicher Request):

```bash
docker compose run --rm arkraider check alternate "https://www.alternate.de/Gaming/PS5-Pro"
```

Erwartet: die günstigsten Produkte mit Preis und Verfügbarkeit.

---

## 6. Starten

```bash
docker compose up -d
docker compose ps                     # STATUS: "Up ... (healthy)" nach etwa 1 Minute
docker compose logs -f arkraider      # Ctrl+C beendet nur die Anzeige
```

In den Logs (ein JSON-Objekt pro Zeile) siehst du nach kurzer Zeit:
- `Monitoring N entries from /app/watchlist.yaml`
- alle 2 Minuten `... round: 4 polled, 0 skipped, 0 failed`

**Health-Endpoint:**

```bash
curl -s http://127.0.0.1:8080/health
```

Erwartet: `{"status": "ok", "last_round": ...}`.

**Speicherverbrauch:**

```bash
docker stats --no-stream arkraider-arkraider-1
```

Er sollte deutlich unter dem Limit von 256 MiB liegen.

**Healthchecks.io:** Im Dashboard steht der Check nach ein paar Minuten auf **Up** (grün).

---

## 7. Backup prüfen

Der Monitor sichert die Datenbank einmal am Tag selbst, in der ersten Runde nach 00:00 UTC
(01:00 Uhr deutscher Zeit). Er behält die letzten 14 Sicherungen. Eine Sicherung sofort anstoßen:

```bash
docker compose exec arkraider arkraider backup
ls -lh data/backups/                  # arkraider-JJJJ-MM-TT.db
```

**Externe Sicherung:** Für den Fall, dass der Mini-PC selbst ausfällt, sollte das
heimserver-Backup den Ordner `/opt/arkraider/data/backups/` mitnehmen. Das wird im
heimserver-Repo eingerichtet (ADR-0004, REQ-203). Bis dahin liegen die Sicherungen nur
lokal; das reicht für den Anfang.

---

## 8. Restore einmal testen (ca. 5 Min.)

Ohne getesteten Restore ist ein Backup nur eine Hoffnung. Probiere es einmal durch, solange
noch wenig Historie da ist:

```bash
docker compose exec arkraider arkraider backup        # frische Sicherung
docker compose stop arkraider

mv data/arkraider.db data/arkraider.db.vor-restore
rm -f data/arkraider.db-wal data/arkraider.db-shm
cp "data/backups/arkraider-$(date -u +%F).db" data/arkraider.db
sudo chown 10001:10001 data/arkraider.db

docker compose start arkraider
docker compose logs --tail 20 arkraider
```

Erwartet: `Restored the last state of N offers ...` und danach normale Runden, **ohne**
dass Treffer erneut gemeldet werden.

Wenn alles passt, die Kopie löschen:

```bash
sudo rm data/arkraider.db.vor-restore
```

---

## 9. Drei Tage beobachten

Das Abnahmekriterium von M1a: Die Historie läuft drei Tage ohne Eingriff, und mindestens
eine echte Änderung (Preis oder Verfügbarkeit) wurde korrekt erkannt.

Was du dir zwischendurch ansiehst:

```bash
docker compose ps                                       # weiterhin "healthy"?
docker compose logs --since 24h arkraider | grep -c round   # etwa 720 Runden pro Tag
ls data/backups/                                        # jeden Tag eine Datei mehr
```

Danach: Issue #8 abhaken, und ich mache das Release `v0.1.0`.

---

## Später: Updates einspielen

```bash
cd /opt/arkraider
git pull
docker compose up -d --build
docker compose logs --tail 20 arkraider
```

Die Datenbank wird beim Start automatisch migriert. Durch den Neustart gehen keine Daten
verloren, und Treffer werden nicht doppelt gemeldet.

## Wenn etwas nicht stimmt

| Symptom | Ursache und Lösung |
|---|---|
| `PermissionError` / `unable to open database file` | `data/` gehört nicht `10001`: `sudo chown -R 10001:10001 data` |
| `validate-config` meldet einen Watchlist-Fehler | Die Ausgabe nennt Eintrag und Feld, z. B. `priorty: unknown key - typo?` |
| `notify-test` schlägt fehl | Token oder Chat-ID prüfen; dem Bot zuerst selbst eine Nachricht schicken |
| `[OPS] alternate paused: bot protection` | Alternate hat gebremst. ArkRaider pausiert 30 Min. (bei Wiederholung länger) und fragt danach langsamer ab. **Nichts tun**, vor allem nicht neu starten, um es zu umgehen. |
| `[OPS] alternate paused: parser error` | Alternate hat das Seitenlayout geändert. Die Seite liegt in `data/snapshots/alternate/`. Mit `check` nachprüfen und mir Bescheid geben, dann passe ich den Parser an. |
| Container `unhealthy` | Seit 15 Minuten keine Runde fertig: `docker compose logs --tail 50 arkraider` |
| Healthchecks.io meldet *Down* | Server, Docker oder Container aus: `docker compose ps`, ggf. `docker compose up -d` |
| Uhrzeiten in Meldungen um eine Stunde falsch | Zeitzone des Servers prüfen (Schritt 0), dann `docker compose up -d` |
