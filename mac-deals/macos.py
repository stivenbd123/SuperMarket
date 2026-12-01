# Cosas de macOS: AppleScript y notificaciones.
import subprocess


def applescript(code):
    # Corre un AppleScript y devuelve lo que imprime
    result = subprocess.run(["osascript"], input=code, capture_output=True,
                            text=True, encoding="utf-8", timeout=120)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return result.stdout.strip()


def notify(title, text):
    # Notificación en la esquina de la pantalla
    title = title.replace('"', "'")
    text = text.replace('"', "'")
    try:
        applescript(f'display notification "{text}" with title "{title}"')
    except Exception as e:
        print("No pude mostrar la notificación:", e)
