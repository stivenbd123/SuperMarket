#!/bin/bash
# Instala y arranca el buscador de Macs en esta Mac.
# Se puede correr varias veces sin problema (también sirve para actualizar el código).
set -e

REPO="https://github.com/stivenbd123/SuperMarket.git"
BRANCH="claude/eager-hopper-exa393"
DEST="$HOME/mac-deals"
EXCEL="Macs_Marketplace_Colombia_oct2026.xlsx"
PLIST="$HOME/Library/LaunchAgents/com.mac-deals.plist"

eval "$(/opt/homebrew/bin/brew shellenv)"   # brew en el PATH

echo "==> 1/8 Bajando el código a $DEST"
TMP=$(mktemp -d)
git clone --quiet --depth 1 -b "$BRANCH" "$REPO" "$TMP/repo"
mkdir -p "$DEST"
BACKUP="$DEST/backup-$(date +%Y%m%d-%H%M%S)"
for f in $(ls -A "$TMP/repo/mac-deals"); do
  # Si ya tenías un archivo con ese nombre y es distinto, se guarda en backup-...
  if [ -e "$DEST/$f" ] && ! cmp -s "$TMP/repo/mac-deals/$f" "$DEST/$f"; then
    mkdir -p "$BACKUP"
    mv "$DEST/$f" "$BACKUP/"
  fi
  cp -R "$TMP/repo/mac-deals/$f" "$DEST/"
done
rm -rf "$TMP"
cd "$DEST"
if [ ! -d .git ]; then git init --quiet -b main; fi   # tu propio repo, aparte de SuperMarket

echo "==> 2/8 Python 3.13"
if [ ! -x "$(brew --prefix)/bin/python3.13" ]; then brew install python@3.13; fi
if [ ! -x .venv/bin/python ]; then "$(brew --prefix)/bin/python3.13" -m venv .venv; fi
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt

echo "==> 3/8 PostgreSQL"
PG=$(brew list --formula -1 | grep -E '^postgresql(@[0-9]+)?$' | head -1)
if [ -z "$PG" ]; then brew install postgresql@17; PG=postgresql@17; fi
export PATH="$(brew --prefix "$PG")/bin:$PATH"
brew services start "$PG" >/dev/null 2>&1 || true
for i in $(seq 1 20); do pg_isready -q -h localhost && break; sleep 1; done
psql -h localhost -d postgres -lqt | cut -d '|' -f 1 | grep -qw macdeals || createdb -h localhost macdeals

echo "==> 4/8 Tu Excel"
if [ ! -f "$EXCEL" ]; then
  FOUND=$(mdfind -name "Macs_Marketplace_Colombia" 2>/dev/null | grep -i '\.xlsx$' | grep -v "^$DEST/" | head -1)
  if [ -n "$FOUND" ]; then cp "$FOUND" "$EXCEL"; echo "Copiado desde: $FOUND"; fi
fi
if [ -f "$EXCEL" ]; then
  .venv/bin/python import_excel.py
else
  echo "AVISO: no encontré $EXCEL en tu Mac. Sin él no hay con qué comparar los precios."
  echo "       Cuando lo tengas, ponlo en $DEST y vuelve a correr este instalador."
fi

echo "==> 5/8 Claude Code (para la opinión de Claude)"
CLAUDE=""
for c in "$HOME/.local/bin/claude" "$(brew --prefix)/bin/claude" /usr/local/bin/claude; do
  if [ -x "$c" ]; then CLAUDE="$c"; break; fi
done
if [ -z "$CLAUDE" ]; then
  curl -fsSL https://claude.ai/install.sh | bash
  CLAUDE="$HOME/.local/bin/claude"
fi
if "$CLAUDE" -p "Responde solo: ok" >/dev/null 2>&1; then
  echo "Claude listo."
else
  echo ""
  echo "Claude no tiene sesión. Se abre ahora: inicia sesión con tu cuenta de Claude"
  echo "(la del plan Pro) y cuando estés dentro escribe /exit para seguir."
  "$CLAUDE" < /dev/tty || true
fi

echo "==> 6/8 Google Chrome"
if [ ! -d "/Applications/Google Chrome.app" ]; then brew install --cask google-chrome; fi
until .venv/bin/python -c "import chrome, sys; sys.exit(0 if chrome.check() else 1)"; do
  echo ""
  echo "Falta UN permiso en Chrome (se hace una sola vez):"
  echo "  Menú de Chrome, arriba: Ver > Opciones para desarrolladores > Permitir JavaScript desde eventos de Apple"
  echo "  (en inglés: View > Developer > Allow JavaScript from Apple Events)"
  echo "Si macOS pregunta si Terminal puede controlar Google Chrome, dale Permitir."
  read -r -p "Cuando lo actives, presiona Enter... " _ < /dev/tty
done
echo "Chrome listo."

echo "==> 7/8 Programando la búsqueda cada 30 minutos"
mkdir -p "$HOME/Library/LaunchAgents"
sed "s#__HOME__#$HOME#g" com.mac-deals.plist > "$PLIST"
touch run.log
LINES_BEFORE=$(wc -l < run.log)
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load -w "$PLIST"

echo "==> 8/8 Primera búsqueda (tarda unos 5 minutos)"
echo "Si macOS pregunta si Python puede controlar Google Chrome, dale Permitir."
for i in $(seq 1 180); do
  if tail -n +$((LINES_BEFORE + 1)) run.log | grep -q -e "=== Fin ===" -e "Traceback"; then break; fi
  sleep 5
done
echo ""
tail -n +$((LINES_BEFORE + 1)) run.log | tail -n 40
echo ""
echo "Listo. Se repite solo cada 30 minutos mientras la Mac esté prendida."
echo "Cuando haya una Mac que deje \$1.200.000 o más te sale una notificación"
echo "y queda escrita en $DEST/oportunidades.txt"
