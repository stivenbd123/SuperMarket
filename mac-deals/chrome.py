# Controla TU Google Chrome (el de siempre, con tu sesión) usando AppleScript.
# Así refurb.me y Back Market ven un Chrome normal.
#
# Requisito (una sola vez): en Chrome, menú Ver > Opciones para desarrolladores >
# "Permitir JavaScript desde eventos de Apple".
import json
import time

from macos import applescript

PAUSE_SECONDS = 1.5  # pausa entre páginas para no saturar las tiendas


class Blocked(Exception):
    # La página mostró el reto de Cloudflare ("Just a moment...")
    pass


def open_window():
    # Ventana nueva y minimizada, solo para el script. Devuelve su id.
    return applescript('''
tell application "Google Chrome"
    set w to make new window
    try
        set minimized of w to true
    end try
    return id of w
end tell''')


def close_window(window_id):
    try:
        applescript(f'tell application "Google Chrome" to close window id {window_id}')
    except Exception:
        pass  # si la cerraste a mano, no pasa nada


def tab(window_id):
    return f"active tab of window id {window_id}"


def go_to(window_id, url):
    applescript(f'tell application "Google Chrome" to set URL of {tab(window_id)} to "{url}"')
    # Esperar hasta 30 s a que termine de cargar
    for i in range(60):
        time.sleep(0.5)
        loading = applescript(f'tell application "Google Chrome" to return loading of {tab(window_id)}')
        if loading == "false":
            return


def title(window_id):
    return applescript(f'tell application "Google Chrome" to return title of {tab(window_id)}')


def page_is_ok(window_id):
    # Cloudflare a veces muestra "Just a moment..." un momento y luego deja pasar solo.
    # Esperamos hasta 15 s. Si sigue ahí, la página está bloqueada.
    # Nunca intentamos resolver el reto.
    for i in range(15):
        page_title = title(window_id)
        if "Just a moment" not in page_title and "Un momento" not in page_title:
            return True
        time.sleep(1)
    return False


def run_js(window_id, js):
    # Corre JavaScript dentro de la página y devuelve el resultado como texto
    js = " ".join(js.split())                          # todo en una línea
    js = js.replace("\\", "\\\\").replace('"', '\\"')  # escapar para AppleScript
    out = applescript(f'tell application "Google Chrome" to execute {tab(window_id)} javascript "{js}"')
    if out == "missing value" or out == "":
        return None
    return out


def read_page(window_id, url, js):
    # Abre la página, corre el JavaScript (que debe devolver JSON) y lo convierte a Python
    go_to(window_id, url)
    if not page_is_ok(window_id):
        raise Blocked("Cloudflare en " + url)
    text = run_js(window_id, js)
    time.sleep(PAUSE_SECONDS)
    if text is None:
        return None
    return json.loads(text)


def check():
    # Prueba que Chrome deje correr JavaScript desde AppleScript (la usa setup.sh)
    try:
        window_id = open_window()
        try:
            go_to(window_id, "https://www.refurb.me/robots.txt")
            return run_js(window_id, "1 + 1") == "2"
        finally:
            close_window(window_id)
    except Exception as e:
        print("Chrome dijo:", e)
        return False
