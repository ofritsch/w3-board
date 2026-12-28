#!/usr/bin/env python3
# w3rkraum Board · Skript 2: Sicherung
#
#   python3 ~/w3/w3-board/betrieb/2-sicherung.py               jetzt sichern
#   python3 ~/w3/w3-board/betrieb/2-sicherung.py --einrichten  jede Nacht um 23:30 automatisch sichern
#   python3 ~/w3/w3-board/betrieb/2-sicherung.py --aus         nächtliche Sicherung abschalten
#
# Sichert die Datenbank (Board-Daten und Zugänge) als Zeitpunkt-Ordner unter ~/w3/backups/db/
# und alle Fotos und Dokumente unter ~/w3/backups/dateien/ (nur neue und geänderte werden geladen).
# Danach wird ~/w3/backups auf die eingetragenen Ziele kopiert (externe Festplatten, NAS).
# Die Ziele stehen in ~/w3/sicherung.conf, die beim ersten Start angelegt wird.
import configparser
import datetime
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w3betrieb as w  # noqa: E402

CONF = os.path.join(w.W3, "sicherung.conf")
PLIST = os.path.expanduser("~/Library/LaunchAgents/de.w3rkraum.sicherung.plist")
LOG = os.path.join(w.BACKUPS, "sicherung.log")
VORLAGE = """# w3rkraum Board · Einstellungen für die Sicherung (Skript 2)
[sicherung]
# Wohin ~/w3/backups zusätzlich kopiert wird. Mehrere Ziele mit Komma trennen.
# Ein Ziel wird nur benutzt, wenn die Festplatte bzw. das NAS gerade angeschlossen ist.
ziele = /Volumes/W3-Sicherung-A/w3-board, /Volumes/W3-Sicherung-B/w3-board, /Volumes/w3-nas/w3-board
# Wie viele Tage Datenbank-Stände aufbewahrt werden (mindestens die letzten 7 bleiben immer).
tage = 30
"""


def einstellungen():
    if not os.path.exists(CONF):
        os.makedirs(w.W3, exist_ok=True)
        with open(CONF, "w", encoding="utf-8") as f:
            f.write(VORLAGE)
        w.sag("Einstellungen angelegt: " + CONF + " (Ziele dort anpassen)")
    c = configparser.ConfigParser()
    c.read(CONF, encoding="utf-8")
    ziele = [z.strip() for z in c.get("sicherung", "ziele", fallback="").split(",") if z.strip()]
    tage = c.getint("sicherung", "tage", fallback=30)
    return ziele, tage


def melden(text, fehler=False):
    w.sag(text)
    try:
        subprocess.run(["osascript", "-e", 'display notification "%s" with title "w3rkraum Sicherung"%s' % (
            text.replace('"', "'"), ' sound name "Basso"' if fehler else "")], capture_output=True, timeout=10)
    except Exception:
        pass


def aufraeumen(db_ordner, tage):
    if not os.path.isdir(db_ordner):
        return 0
    staende = sorted(d for d in os.listdir(db_ordner) if os.path.isdir(os.path.join(db_ordner, d)) and not d.startswith("cloud-"))
    grenze = (datetime.datetime.now() - datetime.timedelta(days=tage)).strftime("%Y-%m-%d")
    weg = 0
    for d in staende[:-7]:
        if d[:10] < grenze:
            shutil.rmtree(os.path.join(db_ordner, d), ignore_errors=True)
            weg += 1
    return weg


def volume_da(ziel):
    if not ziel.startswith("/Volumes/"):
        return os.path.isdir(os.path.dirname(ziel.rstrip("/")))
    teile = ziel.split("/")
    return len(teile) > 2 and os.path.ismount("/".join(teile[:3]))


def kopieren(ziele, tage):
    erg = []
    for z in ziele:
        if not volume_da(z):
            erg.append("%s: nicht angeschlossen" % z)
            continue
        os.makedirs(z, exist_ok=True)
        if shutil.which("rsync"):
            r = subprocess.run(["rsync", "-a", "--exclude", "*.teil", w.BACKUPS.rstrip("/") + "/", z.rstrip("/") + "/"],
                               capture_output=True)
        else:
            try:
                shutil.copytree(w.BACKUPS, z, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.teil"))
                r = subprocess.CompletedProcess([], 0, b"", b"")
            except Exception as e:
                r = subprocess.CompletedProcess([], 1, b"", str(e).encode())
        if r.returncode == 0:
            aufraeumen(os.path.join(z, "db"), tage)
            erg.append("%s: kopiert" % z)
        else:
            erg.append("%s: FEHLER %s" % (z, r.stderr.decode("utf-8", "replace").strip()[:200]))
    return erg


def sichern():
    ziele, tage = einstellungen()
    w.sag("w3rkraum Board · Sicherung " + datetime.datetime.now().strftime("%d.%m.%Y %H:%M"))
    db = w.lokal()
    key = w.lokal_service_key()
    ordner = os.path.join(w.BACKUPS, "db", w.jetzt())
    w.sag("1) Datenbank …")
    liste = w.db_exportieren(db, ordner)
    w.sag("2) Fotos und Dokumente (%d) …" % len(liste))
    neu, fehler = w.dateien_herunterladen(w.LOKAL_API, w.schluessel_kopf(key), liste,
                                          os.path.join(w.BACKUPS, "dateien"))
    w.sag("  %d neu oder geändert%s" % (neu, (", %d Fehler" % fehler) if fehler else ""))
    weg = aufraeumen(os.path.join(w.BACKUPS, "db"), tage)
    if weg:
        w.sag("  %d alte Stände entfernt (älter als %d Tage)" % (weg, tage))
    w.sag("3) Kopie auf die Ziele …")
    erg = kopieren(ziele, tage)
    for e in erg:
        w.sag("  " + e)
    kopiert = sum(1 for e in erg if e.endswith(": kopiert"))
    if fehler or any("FEHLER" in e for e in erg):
        melden("Sicherung mit Fehlern – bitte %s ansehen." % LOG, True)
        sys.exit(2)
    if ziele and not kopiert:
        melden("Sicherung nur auf diesem Mac: keine Festplatte und kein NAS angeschlossen.", True)
    else:
        melden("Sicherung fertig: %d Dateien, %d Ziel(e)." % (len(liste), kopiert))


def einrichten():
    einstellungen()
    py = sys.executable or "/usr/bin/python3"
    skript = os.path.abspath(__file__)
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    os.makedirs(w.BACKUPS, exist_ok=True)
    pfad = "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin:/Applications/Docker.app/Contents/Resources/bin"
    inhalt = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>de.w3rkraum.sicherung</string>
  <key>ProgramArguments</key>
  <array><string>%s</string><string>%s</string></array>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>23</integer><key>Minute</key><integer>30</integer></dict>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>%s</string></dict>
  <key>StandardOutPath</key><string>%s</string>
  <key>StandardErrorPath</key><string>%s</string>
</dict>
</plist>
""" % (py, skript, pfad, LOG, LOG)
    with open(PLIST, "w", encoding="utf-8") as f:
        f.write(inhalt)
    uid = str(os.getuid())
    subprocess.run(["launchctl", "bootout", "gui/" + uid, PLIST], capture_output=True)
    r = subprocess.run(["launchctl", "bootstrap", "gui/" + uid, PLIST], capture_output=True)
    if r.returncode != 0:
        w.abbruch("Einrichten hat nicht geklappt: " + r.stderr.decode().strip())
    w.sag("Eingerichtet: jede Nacht um 23:30 Sicherung, Protokoll in " + LOG)
    w.sag("Ziele anpassen in " + CONF)


def aus():
    subprocess.run(["launchctl", "bootout", "gui/" + str(os.getuid()), PLIST], capture_output=True)
    if os.path.exists(PLIST):
        os.remove(PLIST)
    w.sag("Nächtliche Sicherung abgeschaltet.")


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if a == "--einrichten":
            einrichten()
        elif a == "--aus":
            aus()
        else:
            sichern()
    except SystemExit:
        raise
    except Exception as e:
        melden("Sicherung fehlgeschlagen: " + str(e)[:150], True)
        raise
