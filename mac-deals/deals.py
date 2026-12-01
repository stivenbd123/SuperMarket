# Calcula el margen de cada Mac, te avisa de las buenas y le pide opinión a Claude.
import os
import shutil
import subprocess
from datetime import datetime

import macos

TAX = 0.08625            # impuesto de venta de San Francisco (algunos códigos postales: 0.09875)
SHIPPING_USD = 100       # envío a Colombia
MIN_MARGIN_COP = 1_200_000
RESULTS_FILE = "oportunidades.txt"


def landed_cost_cop(price_usd, trm):
    # Cuánto te cuesta la Mac puesta en Colombia
    return round((price_usd * (1 + TAX) + SHIPPING_USD) * trm)


def margin_cop(sale_cop, cost_cop):
    return sale_cop - cost_cop


def normalize(text):
    # 'MacBook Pro M1 Max 16”  64GB' -> 'macbook pro m1 max 16" 64gb'
    text = str(text).lower().replace("”", '"').replace("″", '"')
    return " ".join(text.split())


def load_market_refs(conn):
    refs = {}
    for row in conn.execute("SELECT * FROM market_refs").fetchall():
        refs[normalize(row["group_key"])] = row
    return refs


def find_market_ref(refs, mac):
    # Nombres posibles en el Excel, del más exacto al más general.
    # Primero con RAM: 'MacBook Pro M1 Max 16" 64GB'. Si no, sin RAM: 'MacBook Pro M1 Max 16"'
    name = mac["model"] + " " + mac["chip"]
    names = []
    if mac["screen_in"] > 0:
        names.append(name + " " + str(mac["screen_in"]) + '"')
        if mac["model"] == "MacBook Air" and mac["screen_in"] == 13:
            names.append(name + ' 13.6"')
        if mac["model"] == "MacBook Air" and mac["screen_in"] == 15:
            names.append(name + ' 15.3"')
    names.append(name)

    for n in names:
        key = normalize(n + " " + str(mac["ram_gb"]) + "GB")
        if key in refs:
            return refs[key]
    for n in names:
        if normalize(n) in refs:
            return refs[normalize(n)]
    return None


def find_claude():
    for path in ["~/.local/bin/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude"]:
        path = os.path.expanduser(path)
        if os.path.exists(path):
            return path
    return shutil.which("claude")


def ask_claude(text):
    claude = find_claude()
    if claude is None:
        return "(no está instalado el comando claude)"
    prompt = (
        "Revendo Macs usadas de USA en Colombia. Estas pasaron mi filtro de margen. "
        "Ordénalas de mejor a peor oportunidad y di qué tan rara es cada configuración "
        "(pocos anuncios en Colombia = rara). Máximo 10 líneas, en español.\n\n" + text
    )
    try:
        result = subprocess.run([claude, "-p", prompt], capture_output=True,
                                text=True, encoding="utf-8", timeout=300)
    except Exception as e:
        return "(Claude no respondió: " + str(e) + ")"
    if result.returncode != 0:
        return "(Claude no respondió: " + (result.stderr or result.stdout).strip()[:300] + ")"
    return result.stdout.strip()


def check_deals(conn, trm):
    # Solo las que todavía no te avisamos con este precio
    # (IS DISTINCT FROM también cuenta NULL = nunca avisada)
    rows = conn.execute(
        """SELECT l.id, l.source, l.price_usd_cents, l.seller, l.condition, l.url,
                  p.model, p.chip, p.screen_in, p.ram_gb, p.storage_gb
           FROM listings l
           JOIN products p ON p.id = l.product_id
           WHERE l.is_active
             AND l.notified_price_usd_cents IS DISTINCT FROM l.price_usd_cents"""
    ).fetchall()
    refs = load_market_refs(conn)

    good = []
    not_in_excel = 0
    for mac in rows:
        ref = find_market_ref(refs, mac)
        if ref is None:
            not_in_excel += 1
            continue

        sale = ref["my_sale_cop"] or ref["p25_cop"]  # tu precio manda sobre el P25
        if not sale:
            continue

        price_usd = mac["price_usd_cents"] / 100
        cost = landed_cost_cop(price_usd, trm)
        margin = margin_cop(sale, cost)
        if margin >= MIN_MARGIN_COP:
            good.append((mac, ref, price_usd, cost, sale, margin))

    if not_in_excel:
        print(not_in_excel, "ofertas nuevas sin grupo en el Excel (no se pueden comparar)")
    if not good:
        print("Nada nuevo que pase el filtro.")
        return

    good.sort(key=lambda deal: deal[5], reverse=True)  # mayor margen primero
    lines = []
    for mac, ref, price_usd, cost, sale, margin in good:
        screen = f' {mac["screen_in"]}"' if mac["screen_in"] else ""
        lines.append(
            f'{mac["model"]} {mac["chip"]}{screen} {mac["ram_gb"]}GB/{mac["storage_gb"]}GB '
            f'grado {mac["condition"] or "?"} ({mac["seller"]}, {mac["source"]}) | '
            f'USD {price_usd:,.0f} | costo ${cost:,} | venta ${sale:,} | margen ${margin:,} | '
            f'{ref["listings_count"]} anuncios en Colombia | {mac["url"]}'
        )
    text = "\n".join(lines)
    opinion = ask_claude(text)

    print("=== OPORTUNIDADES ===")
    print(text)
    print("=== CLAUDE ===")
    print(opinion)

    # Archivo con lo último encontrado, para abrirlo cuando llegue la notificación
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        f.write(f"Encontradas el {datetime.now():%Y-%m-%d %H:%M} con TRM {trm:,.2f}\n\n")
        f.write(text + "\n\nOpinión de Claude:\n" + opinion + "\n")

    best = good[0]
    macos.notify(
        f"{len(good)} Mac(s) con margen de $1.200.000 o más",
        f'La mejor: {best[0]["model"]} {best[0]["chip"]} margen ${best[5]:,}. Mira oportunidades.txt',
    )

    # Marcar como avisadas con este precio para no repetirlas
    for mac, ref, price_usd, cost, sale, margin in good:
        conn.execute(
            "UPDATE listings SET notified_price_usd_cents = price_usd_cents WHERE id = %s",
            (mac["id"],),
        )
    conn.commit()
