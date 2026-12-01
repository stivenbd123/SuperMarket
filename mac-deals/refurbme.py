# Lee las ofertas de refurb.me con tu Chrome y las guarda en la base.
import re

import chrome
import db
import utils

BASE_URL = "https://www.refurb.me/refurbished/"
SITEMAP_PATH = "/sitemap/product-refurbished-us.xml"
SKUS_FILE = "refurbme_skus.txt"        # lista de SKUs, se renueva una vez al día
SKU_CURSOR_FILE = "refurbme_cursor.txt"
SKUS_PER_RUN = 20                       # páginas de SKU por corrida (se van turnando)

# (modelo, pulgadas, página). Mac mini = 0 pulgadas.
# Sin "?" en la URL: el robots.txt de refurb.me no lo permite.
PAGES = [
    ("MacBook Pro", 13, "macbook/macbook-pro/13-inch/m1"),
    ("MacBook Pro", 13, "macbook/macbook-pro/13-inch/m2"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m1-pro"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m1-max"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m2-pro"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m2-max"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m3"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m3-pro"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m3-max"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m4"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m4-pro"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m4-max"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m5"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m5-pro"),
    ("MacBook Pro", 14, "macbook/macbook-pro/14-inch/m5-max"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m1-pro"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m1-max"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m2-pro"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m2-max"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m3-pro"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m3-max"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m4-pro"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m4-max"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m5-pro"),
    ("MacBook Pro", 16, "macbook/macbook-pro/16-inch/m5-max"),
    ("MacBook Air", 13, "macbook/macbook-air/13-inch/m1"),
    ("MacBook Air", 13, "macbook/macbook-air/13.6-inch/m2"),
    ("MacBook Air", 13, "macbook/macbook-air/13.6-inch/m3"),
    ("MacBook Air", 13, "macbook/macbook-air/13.6-inch/m4"),
    ("MacBook Air", 13, "macbook/macbook-air/13.6-inch/m5"),
    ("MacBook Air", 15, "macbook/macbook-air/15-inch/m2"),
    ("MacBook Air", 15, "macbook/macbook-air/15-inch/m3"),
    ("MacBook Air", 15, "macbook/macbook-air/15-inch/m4"),
    ("MacBook Air", 15, "macbook/macbook-air/15-inch/m5"),
    ("Mac mini", 0, "mac-mini/2020-release"),
    ("Mac mini", 0, "mac-mini/2023-release"),
    ("Mac mini", 0, "mac-mini/2024-release"),
    ("Mac mini", 0, "mac-mini/2026-release"),
]

# JavaScript que corre dentro de la página
JS_LIST = "JSON.stringify(window.__NUXT__ ? window.__NUXT__.state.result : null)"
JS_SKU = "JSON.stringify(window.__NUXT__ ? window.__NUXT__.state.product : null)"
# El sitemap se pide desde la misma pestaña (como un fetch normal de la página)
JS_SITEMAP = f"""
(function () {{
    var request = new XMLHttpRequest();
    request.open("GET", "{SITEMAP_PATH}", false);
    request.send();
    return JSON.stringify(request.responseText);
}})()
"""


def to_gb(value):
    # "16 GB" -> 16, "1 TB" -> 1024, 512 -> 512
    text = str(value).upper()
    numbers = re.findall(r"\d+", text)
    if not numbers:
        return 0
    number = int(numbers[0])
    if "TB" in text:
        number = number * 1024
    return number


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def to_cents(price):
    # 745 -> 74500, "745.50" -> 74550, {"amount": 745} -> 74500
    if isinstance(price, dict):
        price = price.get("amount") or price.get("value")
    return round(float(str(price).replace("$", "").replace(",", "")) * 100)


def chip_name(text):
    # "Apple M1 Pro" -> "M1 Pro". Si no es un chip M (por ejemplo Intel) -> None
    match = re.search(r"\bM\d+(?:\s+(?:Pro|Max|Ultra))?\b", str(text))
    if match:
        return match.group(0)
    return None


def find_specs(data):
    # Busca el primer diccionario que tenga "cpuCollection" (las specs de la Mac)
    if isinstance(data, dict):
        if "cpuCollection" in data:
            return data
        for value in data.values():
            found = find_specs(value)
            if found:
                return found
    if isinstance(data, list):
        for value in data:
            found = find_specs(value)
            if found:
                return found
    return None


def find_offers(data):
    # Busca todo lo que parezca una oferta: tiene id, precio y tienda o grado.
    # Así no importa si vienen como group["A"] o group["offers"]["A"].
    offers = []
    if isinstance(data, dict):
        if "id" in data and "price" in data and ("merchantName" in data or "condition" in data):
            offers.append(data)
        else:
            for value in data.values():
                offers = offers + find_offers(value)
    if isinstance(data, list):
        for value in data:
            offers = offers + find_offers(value)
    return offers


def seller_name(offer):
    if offer.get("merchantName"):
        return offer["merchantName"]
    merchant = offer.get("merchant")
    if isinstance(merchant, dict):
        return merchant.get("name")
    return None


def model_from_url(url):
    # ".../macbook-pro/16-inch/sku/MK183-046" -> ("MacBook Pro", 16)
    if "/macbook-pro/" in url:
        model = "MacBook Pro"
    elif "/macbook-air/" in url:
        model = "MacBook Air"
    elif "/mac-mini/" in url:
        model = "Mac mini"
    else:
        return None, 0
    match = re.search(r"/(\d+(?:\.\d+)?)-inch/", url)
    screen_in = int(float(match.group(1))) if match else 0
    return model, screen_in


def save_offers(conn, model, screen_in, specs, offers, page_url, counts):
    seen_ids = []
    for offer in offers:
        if offer["id"] in seen_ids:
            continue  # la misma oferta puede salir dos veces (ej. "best" y grado A)
        seen_ids.append(offer["id"])
        try:
            offer_specs = find_specs(offer) or specs
            if offer_specs is None:
                continue
            chip = chip_name(offer_specs.get("cpuCollection"))
            if chip is None:
                continue  # no es Apple silicon
            product = {
                "model": model,
                "chip": chip,
                "screen_in": screen_in,
                "ram_gb": to_gb(offer_specs.get("memorySize")),
                "storage_gb": to_gb(offer_specs.get("storageSize")),
                "cpu_cores": to_int(offer_specs.get("cpuCoreCount")),
                "gpu_cores": to_int(offer_specs.get("graphicsCoreCount")),
                "release_year": offer_specs.get("releaseYear"),
            }
            status = db.save_listing(
                conn, "refurbme", str(offer["id"]), product, to_cents(offer["price"]),
                seller_name(offer), offer.get("condition"), page_url,
            )
            counts[status] += 1
        except Exception as e:
            conn.rollback()
            print("  No pude leer una oferta:", e, str(offer)[:300])


def sku_urls(window_id):
    # Lista de páginas de SKU de Mac. Se baja una vez al día del sitemap.
    if utils.is_from_today(SKUS_FILE):
        return utils.read_lines(SKUS_FILE)
    xml = chrome.read_page(window_id, BASE_URL + PAGES[0][2], JS_SITEMAP) or ""
    urls = []
    for url in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml):
        if "/sku/" in url and model_from_url(url)[0] and url not in urls:
            urls.append(url)
    utils.write_lines(SKUS_FILE, urls)
    print("Sitemap:", len(urls), "SKUs de Mac")
    return urls


def scrape(conn, window_id):
    run_id = db.start_run(conn, "refurbme")
    counts = {"new": 0, "same": 0, "price_changed": 0}
    try:
        # 1) Páginas por tamaño + chip: la mejor oferta de cada grado
        for model, screen_in, path in PAGES:
            url = BASE_URL + path
            result = chrome.read_page(window_id, url, JS_LIST)
            if path == PAGES[0][2]:
                utils.save_debug("refurbme_lista.json", result)
            if not result:
                print("  Sin datos en", path)
                continue

            groups = result.get("data") or []
            if (result.get("pagination") or {}).get("haveNext"):
                print("  OJO: más de 12 grupos en", path, "- el resto sale por las páginas de SKU")
            for group in groups:
                save_offers(conn, model, screen_in, find_specs(group), find_offers(group), url, counts)
            print(" ", path, "->", len(groups), "grupos")

        # 2) Páginas de SKU: todas las ofertas sueltas. Unas pocas por corrida.
        skus = sku_urls(window_id)
        batch = utils.take_batch(skus, SKU_CURSOR_FILE, SKUS_PER_RUN)
        for i, url in enumerate(batch):
            data = chrome.read_page(window_id, url, JS_SKU)
            if i == 0:
                utils.save_debug("refurbme_sku.json", data)
            if not data:
                continue
            product_data = data.get("data") or data
            offers = find_offers(product_data.get("offersRefurbished") or [])
            model, screen_in = model_from_url(url)
            save_offers(conn, model, screen_in, find_specs(product_data), offers, url, counts)
        print("  SKUs revisados:", len(batch), "de", len(skus))

        db.mark_inactive(conn, "refurbme")
        total = sum(counts.values())
        db.finish_run(conn, run_id, "ok" if total > 0 else "error", total,
                      None if total > 0 else "0 ofertas: revisa debug/refurbme_lista.json")
        print("refurb.me:", total, "ofertas", counts)

    except chrome.Blocked as e:
        print("BLOQUEADO:", e)
        db.finish_run(conn, run_id, "blocked", sum(counts.values()), str(e))

    except Exception as e:
        conn.rollback()
        print("ERROR en refurb.me:", e)
        db.finish_run(conn, run_id, "error", sum(counts.values()), str(e))
