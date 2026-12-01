# mac-deals

Cada 30 minutos revisa refurb.me y Back Market (USA) usando **tu Chrome**, calcula cuánto
te cuesta cada Mac puesta en Colombia, la compara con tu Excel de Marketplace y te avisa
(notificación + `oportunidades.txt`) de las que dejan **$1.200.000 COP o más**, con la
opinión de Claude sobre qué tan rara es la configuración.

## Instalar (una sola vez, en la Terminal de la Mac)

```
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/stivenbd123/SuperMarket/refs/heads/claude/eager-hopper-exa393/mac-deals/setup.sh)"
```

Queda todo en `~/mac-deals`. El instalador hace solo: Python 3.13, librerías, base de datos
`macdeals` en tu PostgreSQL de brew, busca tu Excel en la Mac y lo importa, instala Claude
Code, programa la tarea cada 30 minutos y corre la primera búsqueda.

Lo único que puede pedirte:
- Iniciar sesión en Claude (si no lo has hecho) y escribir `/exit`.
- En Chrome: **Ver > Opciones para desarrolladores > Permitir JavaScript desde eventos de Apple**.
- Darle **Permitir** cuando macOS pregunte si Terminal / Python puede controlar Google Chrome.

## Cómo funciona

| Archivo | Qué hace |
|---|---|
| `main.py` | Una corrida: TRM → refurb.me → Back Market → filtro + Claude |
| `chrome.py` | Maneja tu Chrome con AppleScript (ventana minimizada, se cierra al terminar) |
| `refurbme.py` | 38 páginas por tamaño + chip, y 20 páginas de SKU por corrida (se turnan) |
| `backmarket.py` | Busca los productos una vez al día y revisa 20 por corrida (se turnan) |
| `deals.py` | Costo, margen, filtro, notificación y opinión de Claude |
| `trm.py` | TRM del día (datos.gov.co); si falla usa la última guardada |
| `import_excel.py` | Pasa tu Excel a la tabla `market_refs` |
| `db.py` / `schema.sql` | La base de datos |
| `com.mac-deals.plist` | La tarea de macOS que corre `main.py` cada 30 minutos |
| `setup.sh` | El instalador (también sirve para actualizar) |

La fórmula: `costo = (precio_USD × 1,08625 + 100) × TRM` y `margen = precio_venta − costo`.
El precio de venta es "Tu precio de venta" del Excel o, si está vacío, el P25.

## Ver resultados

- `oportunidades.txt`: lo último que pasó el filtro, con la opinión de Claude.
- `run.log`: todo lo que hace cada corrida.
- La base en TablePlus: host `localhost`, puerto `5432`, usuario = tu usuario de la Mac,
  sin clave, base `macdeals`. La tabla `runs` dice si cada corrida salió `ok`, `blocked` o `error`.
- Si actualizas el Excel: `cd ~/mac-deals && .venv/bin/python import_excel.py`

## Apagar y prender

```
launchctl unload ~/Library/LaunchAgents/com.mac-deals.plist
launchctl load -w ~/Library/LaunchAgents/com.mac-deals.plist
```

## Subirlo a tu propio GitHub

La carpeta ya es un repo de git. Crea un repo vacío en GitHub y:

```
cd ~/mac-deals
git add .
git commit -m "Primera versión de mac-deals"
git remote add origin https://github.com/stivenbd123/mac-deals.git
git push -u origin main
```

## Lo que no se pudo probar

refurb.me y Back Market bloquean servidores en la nube, así que el código se probó con páginas
simuladas. Si una tienda cambia la forma de sus datos, la corrida queda como `error` en `runs`
y lo que devolvió la página queda en la carpeta `debug/`. Back Market es la parte menos segura.
