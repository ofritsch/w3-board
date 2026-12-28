#!/usr/bin/env python3
# w3rkraum Board · Skript 3: eine Sicherung auf diesem Mac einspielen
#
# Für den Umzug vom MacBook auf den Mac mini und für den Notfall (Rechner kaputt).
#   python3 ~/w3/w3-board/betrieb/3-wiederherstellen.py                     aus ~/w3/backups
#   python3 ~/w3/w3-board/betrieb/3-wiederherstellen.py /Volumes/W3-Sicherung-A/w3-board
#
# Ersetzt alle Board-Daten, Zugänge, Fotos und Dokumente auf diesem Mac durch den gewählten Stand.
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w3betrieb as w  # noqa: E402


def staende(wurzel):
    d = os.path.join(wurzel, "db")
    if not os.path.isdir(d):
        return []
    L = []
    for n in sorted(os.listdir(d), reverse=True):
        p = os.path.join(d, n, "info.json")
        if os.path.exists(p):
            try:
                L.append((n, json.load(open(p, encoding="utf-8"))))
            except Exception:
                pass
    L.sort(key=lambda x: x[1].get("zeit", ""), reverse=True)
    return L


def main():
    wurzel = os.path.abspath(os.path.expanduser(sys.argv[1])) if len(sys.argv) > 1 else w.BACKUPS
    w.sag("w3rkraum Board · Skript 3: Sicherung einspielen")
    w.sag("=" * 66)
    w.sag("Sicherung aus: " + wurzel)
    w.zeige_ziel()
    L = staende(wurzel)
    if not L:
        w.abbruch("In %s/db liegt keine Sicherung." % wurzel)
    w.sag("\nVorhandene Stände (neuester zuerst):")
    for i, (n, info) in enumerate(L[:12], 1):
        t = info.get("tabellen", {})
        w.sag("  %2d) %-22s %s · %s Projekte · %s Zugänge · %s Dateien" % (
            i, n, info.get("quelle", ""), t.get("public.board_projekte", "?"), t.get("auth.users", "?"), info.get("dateien", "?")))
    a = os.environ.get("W3_WAHL") or input("\nWelcher Stand? Nummer eintippen, Eingabetaste = 1: ").strip() or "1"
    if not a.isdigit() or not 1 <= int(a) <= min(12, len(L)):
        w.abbruch("Ungültige Auswahl.")
    name, info = L[int(a) - 1]
    w.frage_ja("ACHTUNG: Alle Board-Daten, Zugänge, Fotos und Dokumente auf DIESEM Mac werden durch den Stand "
               "„%s“ ersetzt." % name)
    fehler = w.einspielen(os.path.join(wurzel, "db", name), os.path.join(wurzel, "dateien"))
    w.sag("\nFertig. Board-App neu laden (Cmd+R) und mit dem gewohnten Passwort anmelden.")
    w.sag("Auf diesem Mac jetzt die nächtliche Sicherung einrichten:")
    w.sag("  python3 ~/w3/w3-board/betrieb/2-sicherung.py --einrichten")
    if fehler:
        sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        w.abbruch("Abgebrochen.")
