# Lee precios de Back Market (USA) con tu Chrome y los guarda en la base.
#
# OJO: esta parte no se pudo probar contra la página real (Back Market bloquea
# servidores en la nube). Si falla, refurb.me sigue funcionando igual y el error
# queda en la tabla runs y en run.log.
import json
import re

import chrome
import db
import utils

# Listados de Back Market (su robots.txt permite /l/ y /p/, pero no /l/sort, /l/filters ni /search)
LIST_PAGES = [
    "https://www.backmarket.com/en-us/l/macbook-pro/a5e8d2e8-589c-4d07-9bf6-8fb8bc650bbd",
    "https://www.backmarket.com/en-us/l/macbook-air/a69352bd-3697-48e8-8b33-eccda67133ea",
    "https://www.backmarket.com/en-us/l/mac-minis/92b43796-7bed-418b-b55b-07126ecba5fa",
]
MAX_LIST_PAGES = 10
PRODUCTS_FILE = "backmarket_products.txt"   # lista de productos, se renueva una vez al día
CURSOR_FILE = "backmarket_cursor.txt"
PRODUCTS_PER_RUN = 20                        # páginas de producto por corrida (se van turnando)

# Todos los enlaces a páginas de producto
JS_LINKS = """
JSON.stringify(Array.from(document.querySelectorAll("a[href*='/p/']")).map(function (a) { return a.href }))
"""
# Los datos de producto que la página publica para Google (JSON-LD)
JS_JSON_LD = """
JSON.stringify(Array.from(document.querySelectorAll("script[type='application/ld+json']")).map(function (s) { return s.textContent }))
"""


def is_apple_silicon_mac(url):
    # ".../en-us/p/macbook-pro-2021-14-inch-apple-m1-pro-.../<uuid>"
    if not re.search(r"/p/[^/]+/[0-9a-f-]{36}$", url):
        return False
    slug = url.lower()
    if "macbook" not in slug and "mac-mini" not in slug:
        return False
    return re.search(r"-m\d", slug) is not None and "intel" not in slug


def product_urls(window_id):
    if utils.is_from_today(PRODUCTS_FILE):
        return utils.read_lines(PRODUCTS_FILE)

    urls = []
    for list_url in LIST_PAGES:
        for page in range(1, MAX_LIST_PAGES + 1):
            page_url = list_url if page == 1 else list_url + "?p=" + str(page)
            links = chrome.read_page(window_id, page_url, JS_LINKS) or []
            new = 0
            for link in links:
                link = link.split("?")[0].split("#")[0]
                if is_apple_silicon_mac(link) and link not in urls:
                    urls.append(link)
                    new += 1
            if new == 0:
                break  # esta página no trajo nada nuevo: se acabó el listado

    utils.write_lines(PRODUCTS_FILE, urls)
    print("Back Market:", len(urls), "productos encontrados")
    return urls


def find_products(data):
    # Busca los objetos {"@type": "Product", ...} dentro del JSON-LD
    found = []
    if isinstance(data, dict):
        kind = data.get("@type")
        if kind == "Product" or (isinstance(kind, list) and "Product" in kind):
            found.append(data)
        for value in data.values():
            found = found + find_products(value)
    if isinstance(data, list):
        for value in data:
            found = found + find_products(value)
    return found


def lowest_price(offers):
    # offers puede ser una oferta, una lista de ofertas o un "AggregateOffer"
    if isinstance(offers, dict):
        offers = [offers]
    prices = []
    for offer in offers or []:
        if "OutOfStock" in str(offer.get("availability", "")):
            continue
        price = offer.get("lowPrice") or offer.get("price")
        if price:
            prices.append(float(price))
    if not prices:
        return None
    return min(prices)


def parse_name(name):
    # "MacBook Pro 14-inch (2021) - Apple M1 Pro 8-core and 14-core GPU - 16GB RAM - SSD 512GB"
    if "MacBook Pro" in name:
        model = "MacBook Pro"
    elif "MacBook Air" in name:
        model = "MacBook Air"
    elif "Mac mini" in name or "Mac Mini" in name:
        model = "Mac mini"
    else:
        return None

    chip = re.search(r"\bM\d+(?:\s+(?:Pro|Max|Ultra))?\b", name)
    ram = re.search(r"(\d+)\s*GB\s*RAM", name, re.IGNORECASE)
    storage = (re.search(r"SSD\s*(\d+)\s*(GB|TB)", name, re.IGNORECASE)
               or re.search(r"(\d+)\s*(GB|TB)\s*SSD", name, re.IGNORECASE))
    if not chip or not ram or not storage:
        return None  # si falta algo, mejor no guardar datos a medias

    storage_gb = int(storage.group(1))
    if storage.group(2).upper() == "TB":
        storage_gb = storage_gb * 1024

    screen_in = 0
    screen = re.search(r"(\d+(?:\.\d+)?)\s*(?:-inch|inch|\")", name)
    if model != "Mac mini" and screen:
        screen_in = int(float(screen.group(1)))

    cpu_cores = 0
    gpu_cores = 0
    cores = re.search(r"(\d+)-core and (\d+)-core GPU", name, re.IGNORECASE)
    if cores:
        cpu_cores = int(cores.group(1))
        gpu_cores = int(cores.group(2))

    year = re.search(r"\((20\d\d)\)", name)

    return {
        "model": model,
        "chip": chip.group(0),
        "screen_in": screen_in,
        "ram_gb": int(ram.group(1)),
        "storage_gb": storage_gb,
        "cpu_cores": cpu_cores,
        "gpu_cores": gpu_cores,
        "release_year": int(year.group(1)) if year else None,
    }


def read_product(blocks):
    # De los bloques JSON-LD de la página, saca la Mac y su precio más bajo
    for text in blocks:
        try:
            data = json.loads(text)
        except ValueError:
            continue
        for item in find_products(data):
            product = parse_name(item.get("name", ""))
            price = lowest_price(item.get("offers"))
            if product is not None and price is not None:
                return product, price
    return None, None


def scrape(conn, window_id):
    run_id = db.start_run(conn, "backmarket")
    counts = {"new": 0, "same": 0, "price_changed": 0}
    try:
        urls = product_urls(window_id)
        batch = utils.take_batch(urls, CURSOR_FILE, PRODUCTS_PER_RUN)

        for i, url in enumerate(batch):
            blocks = chrome.read_page(window_id, url, JS_JSON_LD) or []
            if i == 0:
                utils.save_debug("backmarket_producto.json", blocks)

            product, price = read_product(blocks)
            if product is None:
                continue
            external_id = url.rstrip("/").split("/")[-1]  # el uuid del final
            status = db.save_listing(
                conn, "backmarket", external_id, product, round(price * 100),
                "Back Market", None, url,
            )
            counts[status] += 1

        db.mark_inactive(conn, "backmarket")
        total = sum(counts.values())
        db.finish_run(conn, run_id, "ok" if total > 0 else "error", total,
                      None if total > 0 else "0 precios: revisa debug/backmarket_producto.json")
        print("Back Market:", total, "precios de", len(batch), "páginas", counts)

    except chrome.Blocked as e:
        print("BLOQUEADO:", e)
        db.finish_run(conn, run_id, "blocked", sum(counts.values()), str(e))

    except Exception as e:
        conn.rollback()
        print("ERROR en Back Market:", e)
        db.finish_run(conn, run_id, "error", sum(counts.values()), str(e))
