"""Verbindungsdiagnose fuer den RoboMaster im Direktmodus (Roboter-WLAN).

Ausfuehren, waehrend der Mac mit dem WLAN des Roboters verbunden ist:
    source venv/bin/activate
    python robo_check.py

Alle Ergebnisse landen zusaetzlich in robo_check.log, damit man sie
spaeter (wieder mit Internet) auswerten kann.
"""
import socket
import subprocess
import sys

LOG = open("robo_check.log", "w")


def out(msg=""):
    print(msg)
    LOG.write(msg + "\n")
    LOG.flush()


def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception as e:
        return f"<Fehler: {e}>"


out("== 1. IP-Adresse des Mac (sollte mit 192.168.2. beginnen)")
ip = sh("ipconfig getifaddr en0")
out(ip or "<keine IPv4-Adresse>")

out("\n== 2. Ping an den Roboter (192.168.2.1)")
out(sh("ping -c 3 -t 5 192.168.2.1 | tail -2"))

out("\n== 3. UDP-Paket an den Roboter senden (prueft 'Lokales Netzwerk'-Erlaubnis)")
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(2)
    s.sendto(b"test", ("192.168.2.1", 30030))
    out("OK: Senden erlaubt")
except OSError as e:
    out(f"FEHLER beim Senden: {e}")
    if e.errno == 65:  # EHOSTUNREACH
        out("-> macOS blockiert den Zugriff aufs lokale Netzwerk fuer dieses Programm.")
        out("   Systemeinstellungen > Datenschutz & Sicherheit > Lokales Netzwerk > Terminal (bzw. VS Code) erlauben.")

out("\n== 4. SDK-Verbindung mit ausfuehrlichem Log")
import robomaster
from robomaster import robot
import logging

robomaster.logger.setLevel(logging.INFO)
fh = logging.StreamHandler(LOG)
fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(filename)s:%(lineno)d %(message)s"))
robomaster.logger.addHandler(fh)

ep = robot.Robot()
try:
    ok = ep.initialize(conn_type="ap")
    out(f"initialize -> {ok}")
    if ok:
        out(f"Roboter-Version: {ep.get_version()}")
except Exception as e:
    out(f"initialize fehlgeschlagen: {type(e).__name__}: {e}")
finally:
    try:
        ep.close()
    except Exception:
        pass

out("\nFertig. Ergebnisse stehen in robo_check.log")
LOG.close()
sys.exit(0)
