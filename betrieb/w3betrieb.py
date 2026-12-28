# w3rkraum Board · gemeinsame Funktionen für die Betriebs-Skripte
#
# Die Skripte laufen auf dem Mac (MacBook oder Mac mini), auf dem Supabase im Docker läuft.
# Sie brauchen nur Docker und python3 (kommt mit den Entwicklerwerkzeugen, Kapitel 5.1).
#
# Aufbau einer Sicherung (Ordner ~/w3/backups):
#   db/<Zeitpunkt>/            eine Datei je Tabelle, eine Zeile je Datensatz (JSON)
#   db/<Zeitpunkt>/dateien.jsonl   Liste der Fotos und Dokumente zu diesem Zeitpunkt
#   dateien/                   alle Fotos und Dokumente (wird laufend ergänzt)
#
# Beim Einspielen werden nur Spalten übernommen, die es auf beiden Seiten gibt. So passt eine
# Sicherung auch, wenn Cloud und eigener Rechner leicht unterschiedliche Supabase-Versionen haben.

import datetime
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

W3 = os.path.expanduser(os.environ.get("W3_ORDNER", "~/w3"))
SUPA = os.path.join(W3, "supabase-project")
BACKUPS = os.path.join(W3, "backups")
BUCKET = "board-dokumente"
LOKAL_API = os.environ.get("W3_LOKAL_API", "http://localhost:8000")
DB_CONTAINER = os.environ.get("W3_DB_CONTAINER", "supabase-db")
PSQL_IMAGE = "postgres:17-alpine"
AUTH_TABELLEN = ["auth.users", "auth.identities"]
HIER = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- Ausgabe
def sag(*a):
    print(*a, flush=True)


def abbruch(text):
    print("\nFEHLER: " + text, file=sys.stderr, flush=True)
    sys.exit(1)


def frage_ja(text):
    sag("")
    a = input(text + "\nZum Fortfahren JA eintippen: ").strip()
    if a != "JA":
        abbruch("Abgebrochen, es wurde nichts geändert.")


def jetzt():
    return datetime.datetime.now().strftime("%Y-%m-%d_%H%M")


# ---------------------------------------------------------------- Supabase .env (nur lesen)
def env_werte():
    p = os.path.join(SUPA, ".env")
    if not os.path.exists(p):
        abbruch("Die Datei " + p + " fehlt. Ist Supabase nach Kapitel 6 eingerichtet?")
    w = {}
    with open(p, encoding="utf-8") as f:
        for z in f:
            m = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*(.*)$", z)
            if m:
                w[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return w


def lokal_service_key():
    w = env_werte()
    k = w.get("SERVICE_ROLE_KEY") or w.get("SUPABASE_SECRET_KEY")
    if not k:
        abbruch("In der .env steht kein SERVICE_ROLE_KEY.")
    return k


# ---------------------------------------------------------------- Datenbank-Zugänge
class Datenbank:
    """Führt psql aus. art = 'docker' (eigener Rechner), 'cloud' (über Docker-Bild) oder 'direkt' (Test)."""

    def __init__(self, art, verbindung=None, passwort=None, name=""):
        self.art, self.verbindung, self.passwort, self.name = art, verbindung, passwort, name

    def _cmd(self, superuser=True):
        basis = ["psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1"]
        if self.art == "docker":
            pw = env_werte().get("POSTGRES_PASSWORD", "")
            user = "supabase_admin" if superuser else "postgres"
            return ["docker", "exec", "-i", "-e", "PGPASSWORD=" + pw, DB_CONTAINER] + basis + [
                "-h", "localhost", "-U", user, "-d", "postgres"]
        if self.art == "cloud":
            return ["docker", "run", "--rm", "-i", "-e", "PGPASSWORD", PSQL_IMAGE] + basis + [self.verbindung]
        return basis + [self.verbindung]

    def sql(self, text, superuser=True):
        env = dict(os.environ)
        if self.passwort:
            env["PGPASSWORD"] = self.passwort
        r = subprocess.run(self._cmd(superuser) + ["-c", text], capture_output=True, env=env)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).decode("utf-8", "replace").strip())
        return r.stdout

    def skript(self, text, superuser=True):
        """Ein ganzes SQL-Skript über die Standardeingabe."""
        env = dict(os.environ)
        if self.passwort:
            env["PGPASSWORD"] = self.passwort
        r = subprocess.run(self._cmd(superuser), input=text.encode("utf-8"), capture_output=True, env=env)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).decode("utf-8", "replace").strip())
        return r.stdout

    def zeilen(self, text):
        return [z for z in self.sql(text).decode("utf-8").splitlines() if z.strip()]

    def ordner_bereitstellen(self, ordner):
        """Macht einen Ordner für COPY ... FROM '<datei>' auf dem Datenbank-Server lesbar."""
        if self.art == "docker":
            ziel = "/tmp/w3import"
            subprocess.run(["docker", "exec", DB_CONTAINER, "rm", "-rf", ziel], check=False)
            r = subprocess.run(["docker", "cp", ordner, DB_CONTAINER + ":" + ziel], capture_output=True)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.decode())
            subprocess.run(["docker", "exec", DB_CONTAINER, "chmod", "-R", "a+rX", ziel], check=False)
            return ziel
        return ordner

    def ordner_aufraeumen(self):
        if self.art == "docker":
            subprocess.run(["docker", "exec", DB_CONTAINER, "rm", "-rf", "/tmp/w3import"], check=False)


def lokal():
    if os.environ.get("W3_TEST_LOKAL"):
        return Datenbank("direkt", os.environ["W3_TEST_LOKAL"], name="Test lokal")
    r = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True)
    if r.returncode != 0:
        abbruch("Docker antwortet nicht. Bitte Docker Desktop starten und eine Minute warten.")
    if DB_CONTAINER not in r.stdout.decode().split():
        abbruch("Die Datenbank (" + DB_CONTAINER + ") läuft nicht. Im Ordner ~/w3/supabase-project 'sh run.sh start' ausführen.")
    return Datenbank("docker", name="dieser Mac")


def lokal_pruefen(db):
    """Board-Einrichtung (supabase.sql) muss gelaufen sein."""
    ok = db.zeilen("select count(*) from pg_proc where proname = 'board_ist_team';")
    if not ok or ok[0] == "0":
        abbruch("Auf diesem Mac fehlt die Board-Einrichtung. Erst supabase.sql im SQL Editor von Studio ausführen (Anleitung Schritt 2).")
    b = db.zeilen("select count(*) from storage.buckets where id = '%s';" % BUCKET)
    if not b or b[0] == "0":
        abbruch("Die Dateiablage '%s' fehlt. supabase.sql vollständig ausführen." % BUCKET)


# ---------------------------------------------------------------- Tabellen
BOARD_FILTER = "(tablename like 'board\\_%' or tablename like 'b2\\_%' or tablename = 'kunden')"


def board_tabellen(db):
    return ["public." + t for t in db.zeilen(
        "select tablename from pg_tables where schemaname = 'public' and %s order by 1;" % BOARD_FILTER)]


def spalten(db, tabelle):
    """Spalten, die man befüllen darf (ohne berechnete Spalten)."""
    return db.zeilen(
        "select attname from pg_attribute where attrelid = '%s'::regclass and attnum > 0 "
        "and not attisdropped and attgenerated = '' and attidentity <> 'a' order by attnum;" % tabelle)


def tabelle_exportieren(db, tabelle, datei):
    daten = db.sql("copy (select to_jsonb(t) from %s t) to stdout;" % tabelle)
    with open(datei, "wb") as f:
        f.write(daten)
    return daten.count(b"\n")


def dateiliste_exportieren(db, datei):
    daten = db.sql(
        "copy (select jsonb_build_object('name', name, 'mime', coalesce(metadata->>'mimetype', ''), "
        "'etag', coalesce(metadata->>'eTag', ''), 'size', coalesce((metadata->>'size')::bigint, 0), "
        "'stand', updated_at) from storage.objects where bucket_id = '%s' order by name) to stdout;" % BUCKET)
    with open(datei, "wb") as f:
        f.write(daten)
    return [json.loads(entschluesseln(z)) for z in daten.decode("utf-8").splitlines() if z.strip()]


def entschluesseln(zeile):
    """COPY-Textformat zurück in JSON (Backslash-Folgen auflösen)."""
    t = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "\\": "\\"}
    return re.sub(r"\\(.)", lambda m: t.get(m.group(1), m.group(1)), zeile)


def schluessel_in_datei(datei):
    k = set()
    with open(datei, encoding="utf-8") as f:
        for z in f:
            if z.strip():
                k.update(json.loads(entschluesseln(z.rstrip("\n"))).keys())
    return k


def zeilen_in_datei(datei):
    with open(datei, "rb") as f:
        return sum(1 for z in f if z.strip())


def dateiname(tabelle):
    return tabelle.replace(".", "__") + ".jsonl"


# ---------------------------------------------------------------- Export
def db_exportieren(db, ordner, mit_auth=True):
    os.makedirs(ordner, exist_ok=True)
    info = {"zeit": datetime.datetime.now().isoformat(timespec="seconds"), "quelle": db.name, "tabellen": {}}
    tabellen = (AUTH_TABELLEN if mit_auth else []) + board_tabellen(db)
    for t in tabellen:
        n = tabelle_exportieren(db, t, os.path.join(ordner, dateiname(t)))
        info["tabellen"][t] = n
        sag("  %-32s %6d Einträge" % (t, n))
    liste = dateiliste_exportieren(db, os.path.join(ordner, "dateien.jsonl"))
    info["dateien"] = len(liste)
    with open(os.path.join(ordner, "info.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    return liste


# ---------------------------------------------------------------- Dateiablage (Fotos, Dokumente)
def pfad_url(basis, art, name):
    return basis.rstrip("/") + "/storage/v1/object/" + art + BUCKET + "/" + "/".join(
        urllib.parse.quote(s, safe="") for s in name.split("/"))


def anfrage(url, methode="GET", daten=None, kopf=None, versuche=3):
    for i in range(versuche):
        try:
            req = urllib.request.Request(url, data=daten, method=methode, headers=kopf or {})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")[:300]
            if e.code < 500 or i == versuche - 1:
                raise RuntimeError("HTTP %d: %s" % (e.code, text))
        except urllib.error.URLError as e:
            if i == versuche - 1:
                raise RuntimeError(str(e.reason))
        time.sleep(2 * (i + 1))


def schluessel_kopf(key):
    k = {"apikey": key}
    if not key.startswith("sb_"):
        k["Authorization"] = "Bearer " + key
    return k


def dateien_herunterladen(api, kopf, liste, ziel, nur_neue=True, art="authenticated/"):
    """Lädt Fotos und Dokumente in den Ordner ziel. Bereits vorhandene mit gleichem Stand werden übersprungen."""
    os.makedirs(ziel, exist_ok=True)
    standdatei = os.path.join(ziel, ".stand.json")
    try:
        with open(standdatei, encoding="utf-8") as f:
            stand = json.load(f)
    except Exception:
        stand = {}
    neu = fehler = 0
    for i, d in enumerate(liste, 1):
        name = d["name"]
        datei = os.path.join(ziel, *name.split("/"))
        kennung = "%s|%s" % (d.get("etag", ""), d.get("stand", ""))
        if nur_neue and stand.get(name) == kennung and os.path.exists(datei):
            continue
        try:
            inhalt = anfrage(pfad_url(api, art, name), kopf=kopf)
            os.makedirs(os.path.dirname(datei), exist_ok=True)
            with open(datei + ".teil", "wb") as f:
                f.write(inhalt)
            os.replace(datei + ".teil", datei)
            stand[name] = kennung
            neu += 1
        except Exception as e:
            fehler += 1
            sag("  ! %s: %s" % (name, e))
        if i % 25 == 0:
            sag("  … %d von %d geprüft" % (i, len(liste)))
            with open(standdatei, "w", encoding="utf-8") as f:
                json.dump(stand, f)
    with open(standdatei, "w", encoding="utf-8") as f:
        json.dump(stand, f)
    return neu, fehler


def lokal_dateien_leeren(db, key):
    namen = db.zeilen("select name from storage.objects where bucket_id = '%s';" % BUCKET)
    kopf = dict(schluessel_kopf(key), **{"Content-Type": "application/json"})
    for i in range(0, len(namen), 100):
        anfrage(LOKAL_API.rstrip("/") + "/storage/v1/object/" + BUCKET, "DELETE",
                json.dumps({"prefixes": namen[i:i + 100]}).encode(), kopf)
    return len(namen)


def dateien_hochladen(key, liste, quelle):
    kopf = schluessel_kopf(key)
    ok = fehler = 0
    for i, d in enumerate(liste, 1):
        datei = os.path.join(quelle, *d["name"].split("/"))
        if not os.path.exists(datei):
            fehler += 1
            sag("  ! fehlt in der Sicherung: " + d["name"])
            continue
        with open(datei, "rb") as f:
            inhalt = f.read()
        k = dict(kopf, **{"Content-Type": d.get("mime") or "application/octet-stream", "x-upsert": "true"})
        try:
            anfrage(pfad_url(LOKAL_API, "", d["name"]), "POST", inhalt, k)
            ok += 1
        except Exception as e:
            fehler += 1
            sag("  ! %s: %s" % (d["name"], e))
        if i % 25 == 0:
            sag("  … %d von %d hochgeladen" % (i, len(liste)))
    return ok, fehler


# ---------------------------------------------------------------- Einspielen in die Datenbank dieses Macs
def db_einspielen(db, ordner):
    """Ersetzt alle Board-Daten und Zugänge auf diesem Mac durch die Sicherung in ordner (eine Transaktion)."""
    lokal_tab = board_tabellen(db)
    quelle = [t for t in AUTH_TABELLEN] + sorted(
        dateiname_zu_tabelle(f) for f in os.listdir(ordner)
        if f.startswith("public__") and f.endswith(".jsonl"))
    fehlend = [t for t in quelle if t.startswith("public.") and t not in lokal_tab]
    if fehlend:
        abbruch("Diese Tabellen gibt es in der Sicherung, aber nicht auf diesem Mac: " + ", ".join(fehlend) +
                ". Erst die passenden SQL-Updates (supabase/ bzw. supabase/b2/) im SQL Editor ausführen.")
    pfad = db.ordner_bereitstellen(ordner)
    teile = ["begin;"]
    for t in lokal_tab:
        teile.append("delete from %s;" % t)
    teile.append("delete from auth.users;")
    teile.append("set local session_replication_role = replica;")
    teile.append("create temp table w3j (d jsonb) on commit drop;")
    erwartet = {}
    for t in quelle:
        datei = os.path.join(ordner, dateiname(t))
        if not os.path.exists(datei) or zeilen_in_datei(datei) == 0:
            continue
        ziel = spalten(db, t)
        gemeinsam = [s for s in ziel if s in schluessel_in_datei(datei)]
        if not gemeinsam:
            continue
        sp = ", ".join('"%s"' % s for s in gemeinsam)
        rp = ", ".join('r."%s"' % s for s in gemeinsam)
        teile.append("truncate w3j;")
        teile.append("copy w3j (d) from '%s/%s';" % (pfad, dateiname(t)))
        teile.append("insert into %s (%s) select %s from w3j, jsonb_populate_record(null::%s, w3j.d) r;" % (t, sp, rp, t))
        erwartet[t] = zeilen_in_datei(datei)
    teile.append("commit;")
    try:
        db.skript("\n".join(teile))
    finally:
        db.ordner_aufraeumen()
    for t, n in erwartet.items():
        ist = db.zeilen("select count(*) from %s;" % t)[0]
        sag("  %-32s %6s von %d übernommen" % (t, ist, n))
        if int(ist) != n:
            abbruch("Bei %s fehlen Einträge. Bitte die Meldungen oben an Claude schicken." % t)
    return erwartet


def dateiname_zu_tabelle(f):
    return f[:-len(".jsonl")].replace("__", ".", 1)


def dateiliste_lesen(ordner):
    p = os.path.join(ordner, "dateien.jsonl")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [json.loads(entschluesseln(z.rstrip("\n"))) for z in f if z.strip()]


def einspielen(ordner_db, ordner_dateien):
    """Gemeinsamer Ablauf für Skript 1 und 3."""
    db = lokal()
    lokal_pruefen(db)
    key = lokal_service_key()
    liste = dateiliste_lesen(ordner_db)
    sag("\n3) Datenbank auf diesem Mac ersetzen …")
    db_einspielen(db, ordner_db)
    sag("\n4) Fotos und Dokumente auf diesem Mac ersetzen …")
    weg = lokal_dateien_leeren(db, key)
    if weg:
        sag("  %d alte Dateien entfernt" % weg)
    ok, fehler = dateien_hochladen(key, liste, ordner_dateien)
    sag("  %d von %d Dateien übernommen%s" % (ok, len(liste), (", %d Fehler" % fehler) if fehler else ""))
    return fehler


def zeige_ziel():
    sag("Ziel: dieser Mac (" + LOKAL_API + ", Datenbank " + DB_CONTAINER + ")")
