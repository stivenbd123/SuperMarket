# Ayudas pequeñas para archivos de texto.
import json
import os
from datetime import date, datetime


def is_from_today(path):
    # True si el archivo existe y se escribió hoy
    if not os.path.exists(path):
        return False
    modified = datetime.fromtimestamp(os.path.getmtime(path)).date()
    return modified == date.today()


def read_lines(path):
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def write_lines(path, lines):
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def take_batch(items, cursor_file, size):
    # Devuelve los siguientes `size` elementos de la lista y recuerda dónde quedó.
    # Así cada corrida revisa un pedazo distinto y en unas horas se revisan todos.
    if not items:
        return []
    start = 0
    if os.path.exists(cursor_file):
        start = int(open(cursor_file).read().strip() or 0)
    if start >= len(items):
        start = 0
    with open(cursor_file, "w") as f:
        f.write(str(start + size))
    return items[start:start + size]


def save_debug(name, data):
    # Guarda en debug/ lo que devolvió una página, para revisarlo si algo falla
    os.makedirs("debug", exist_ok=True)
    with open(os.path.join("debug", name), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
