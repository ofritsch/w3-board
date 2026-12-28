# Betrieb: Daten holen, sichern, umziehen

Drei Skripte für den Betrieb des Boards auf einem eigenen Mac (MacBook, später Mac mini) mit Supabase im Docker.
Sie brauchen nur Docker Desktop und `python3` (Entwicklerwerkzeuge, Kapitel 5.1 der Selfhosting-Anleitung).

Einmal auf den Mac holen bzw. aktualisieren:

```sh
cd ~/w3 && git clone https://github.com/ofritsch/w3-board.git   # beim ersten Mal
cd ~/w3/w3-board && git pull                                    # später
```

| Skript | Wofür | Aufruf |
| --- | --- | --- |
| `1-cloud-holen.py` | Echte Daten aus der Supabase-Cloud auf diesen Mac holen (einmal, zum Start des eigenen Betriebs) | `python3 ~/w3/w3-board/betrieb/1-cloud-holen.py` |
| `2-sicherung.py` | Sicherung jetzt; `--einrichten` = jede Nacht 23:30; `--aus` = abschalten | `python3 ~/w3/w3-board/betrieb/2-sicherung.py --einrichten` |
| `3-wiederherstellen.py` | Eine Sicherung auf diesem Mac einspielen (Umzug MacBook → Mac mini, Notfall) | `python3 ~/w3/w3-board/betrieb/3-wiederherstellen.py /Volumes/…/w3-board` |
| `cloud-sperren.sql` | Nach Skript 1 im SQL Editor der Cloud: Netlify-Board nur noch ansehen | im Supabase SQL Editor der Cloud |
| `cloud-entsperren.sql` | Sperre wieder aufheben | im Supabase SQL Editor der Cloud |

Was gesichert und übertragen wird: alle Tabellen `board_*` (später auch `b2_*` und `kunden`), die Zugänge
(`auth.users`, `auth.identities`, mit den bisherigen Passwörtern) und alle Fotos und Dokumente.
Nicht übertragen werden Anmeldesitzungen: Nach einem Umzug meldet sich jeder einmal neu an.

Voraussetzungen auf dem Ziel-Mac: Supabase läuft (Kapitel 6), `supabase.sql` und alle SQL-Updates sind im
SQL Editor ausgeführt. Die Skripte ersetzen dann alle Board-Daten auf diesem Mac und fragen vorher mit „JA“ nach.

Aufbau einer Sicherung in `~/w3/backups` (wird auf die Ziele in `~/w3/sicherung.conf` kopiert):

```
db/<Datum_Uhrzeit>/    eine Datei je Tabelle (eine Zeile JSON je Datensatz), info.json, dateien.jsonl
db/cloud-<…>/          der Stand, den Skript 1 aus der Cloud geholt hat
dateien/               alle Fotos und Dokumente (nur Neues wird nachgeladen)
sicherung.log          Protokoll der nächtlichen Sicherung
```

Sicherheit: Die Skripte speichern keine Passwörter. Das Cloud-Passwort und der Board-Zugang werden nur während
Skript 1 abgefragt. Den `SERVICE_ROLE_KEY` liest das Skript auf dem Mac aus `~/w3/supabase-project/.env`;
er wird weder angezeigt noch kopiert. Die Sicherung enthält Kundendaten und Passwort-Kennungen: Festplatten
verschlüsselt formatieren (Festplattendienstprogramm: „APFS (verschlüsselt)“).
