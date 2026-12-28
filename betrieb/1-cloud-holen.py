#!/usr/bin/env python3
# w3rkraum Board · Skript 1: echte Daten aus der Supabase-Cloud auf diesen Mac holen
#
# Holt alle Projekte, Mitarbeiter, Bestellungen, persönlichen ToDos, das Team, die Zugänge
# (mit den bisherigen Passwörtern) sowie alle Fotos und Dokumente aus der Cloud und ersetzt
# damit die Daten auf diesem Mac. Die Cloud selbst wird nur gelesen, nicht verändert.
#
# Start im Terminal:   python3 ~/w3/w3-board/betrieb/1-cloud-holen.py
import getpass
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w3betrieb as w  # noqa: E402


def anon_key_aus_board():
    p = os.path.join(w.HIER, "..", "site", "config.js")
    try:
        t = open(p, encoding="utf-8").read()
        m = re.search(r"key\s*:\s*[\"']([^\"']+)[\"']", t)
        return m.group(1) if m else ""
    except Exception:
        return ""


def main():
    w.sag("w3rkraum Board · Skript 1: Daten aus der Cloud auf diesen Mac holen")
    w.sag("=" * 66)
    w.zeige_ziel()
    db_lokal = w.lokal()
    w.lokal_pruefen(db_lokal)

    w.sag("\nIn Supabase (supabase.com) im Projekt oben auf „Connect“ klicken,")
    w.sag("„Session pooler“ wählen und die Adresse (beginnt mit postgresql://) kopieren.")
    uri = os.environ.get("W3_CLOUD_URI") or input("Adresse hier einfügen: ").strip()
    uri = uri.replace("[YOUR-PASSWORD]", "").replace("[YOUR_PASSWORD]", "")
    u = urllib.parse.urlparse(uri)
    if u.scheme not in ("postgres", "postgresql") or not u.hostname:
        w.abbruch("Das ist keine gültige Adresse. Sie beginnt mit postgresql://")
    user = urllib.parse.unquote(u.username or "postgres")
    m = re.match(r"postgres\.([a-z0-9]+)$", user)
    ref = m.group(1) if m else ""
    pw = urllib.parse.unquote(u.password) if u.password else ""
    if not pw:
        pw = os.environ.get("W3_CLOUD_PW") or getpass.getpass("Passwort der Cloud-Datenbank (wird nicht angezeigt): ")
    verbindung = "host=%s port=%s user=%s dbname=%s sslmode=require" % (
        u.hostname, u.port or 5432, user, (u.path or "/postgres").lstrip("/") or "postgres")
    if os.environ.get("W3_TEST_CLOUD"):
        cloud = w.Datenbank("direkt", os.environ["W3_TEST_CLOUD"], name="Test-Cloud")
    else:
        cloud = w.Datenbank("cloud", verbindung, pw, name="Supabase-Cloud " + (ref or u.hostname))
    try:
        n = cloud.zeilen("select count(*) from public.board_projekte;")[0]
    except Exception as e:
        w.abbruch("Keine Verbindung zur Cloud: " + str(e)[:300])
    w.sag("Verbindung zur Cloud steht, %s Projekte gefunden." % n)

    api = os.environ.get("W3_CLOUD_API") or ("https://%s.supabase.co" % ref if ref else "")
    if not api:
        api = input("Projekt-Adresse (https://….supabase.co): ").strip()
    anon = os.environ.get("W3_CLOUD_ANON") or anon_key_aus_board() or input("Öffentlicher Schlüssel (anon) des Cloud-Projekts: ").strip()
    w.sag("\nFür Fotos und Dokumente einmal mit dem Board-Zugang von SD oder OF anmelden.")
    mail = os.environ.get("W3_CLOUD_MAIL") or input("E-Mail: ").strip()
    mpw = os.environ.get("W3_CLOUD_MAILPW") or getpass.getpass("Passwort (wird nicht angezeigt): ")
    try:
        r = w.anfrage(api.rstrip("/") + "/auth/v1/token?grant_type=password", "POST",
                      json.dumps({"email": mail, "password": mpw}).encode(),
                      {"apikey": anon, "Content-Type": "application/json"})
        token = json.loads(r)["access_token"]
    except Exception as e:
        w.abbruch("Anmeldung in der Cloud hat nicht geklappt: " + str(e)[:200])

    w.frage_ja("ACHTUNG: Alle Board-Daten, Zugänge, Fotos und Dokumente auf DIESEM Mac werden durch den "
               "Stand aus der Cloud ersetzt. Testdaten auf diesem Mac gehen dabei verloren.\n"
               "Vorher allen sagen, dass sie im Netlify-Board nichts mehr eintragen.")

    ordner = os.path.join(w.BACKUPS, "db", "cloud-" + w.jetzt())
    w.sag("\n1) Datenbank aus der Cloud lesen …")
    liste = w.db_exportieren(cloud, ordner)
    w.sag("\n2) %d Fotos und Dokumente aus der Cloud laden …" % len(liste))
    neu, fehler = w.dateien_herunterladen(api, {"apikey": anon, "Authorization": "Bearer " + token},
                                          liste, os.path.join(w.BACKUPS, "dateien"))
    w.sag("  %d geladen%s" % (neu, (", %d Fehler" % fehler) if fehler else ""))
    if fehler:
        w.frage_ja("%d Dateien konnten nicht geladen werden (siehe oben). Trotzdem weitermachen?" % fehler)

    fehler2 = w.einspielen(ordner, os.path.join(w.BACKUPS, "dateien"))
    w.sag("\nFertig. Der Cloud-Stand liegt zusätzlich als Sicherung in " + ordner)
    w.sag("Nächste Schritte:")
    w.sag("  - Board-App neu laden (Cmd+R) und mit dem gewohnten Passwort anmelden.")
    w.sag("  - Netlify-Board sperren: betrieb/cloud-sperren.sql im SQL Editor der CLOUD ausführen.")
    w.sag("  - Nächtliche Sicherung einrichten: python3 ~/w3/w3-board/betrieb/2-sicherung.py --einrichten")
    if fehler2:
        sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        w.abbruch("Abgebrochen.")
