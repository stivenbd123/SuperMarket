# Una corrida completa: TRM -> refurb.me -> Back Market -> filtro + Claude.
# launchd la ejecuta cada 30 minutos (ver com.mac-deals.plist).
import os
from datetime import datetime

import backmarket
import chrome
import db
import deals
import macos
import refurbme
import trm

# Trabajar siempre dentro de la carpeta del proyecto
os.chdir(os.path.dirname(os.path.abspath(__file__)))

print("=== Corrida", datetime.now().strftime("%Y-%m-%d %H:%M"), "===")
conn = db.connect()
today_trm = trm.get_trm(conn)

try:
    window_id = chrome.open_window()
except Exception as e:
    window_id = None
    print("ERROR abriendo Chrome:", e)
    run_id = db.start_run(conn, "chrome")
    db.finish_run(conn, run_id, "error", 0, str(e))
    macos.notify("mac-deals no pudo usar Chrome", str(e)[:150])

if window_id:
    try:
        refurbme.scrape(conn, window_id)
        backmarket.scrape(conn, window_id)
    finally:
        chrome.close_window(window_id)

deals.check_deals(conn, today_trm)
conn.close()
print("=== Fin ===\n")
