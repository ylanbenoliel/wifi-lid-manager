#!/bin/bash
# install.sh — Instala o wifi-lid-manager como LaunchDaemon (root)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DAEMON_LABEL="com.local.wifi-lid-manager"
PLIST_DST="/Library/LaunchDaemons/${DAEMON_LABEL}.plist"
BIN_DST="/usr/local/bin/wifi-lid-manager"

# Garante que está rodando como root
if [[ $EUID -ne 0 ]]; then
    echo "Execute como root: sudo bash install.sh"
    exit 1
fi

echo "=== wifi-lid-manager: instalação ==="

# --- python3 ---
PYTHON3="$(command -v python3 2>/dev/null || true)"
if [[ -z "$PYTHON3" ]]; then
    echo "ERRO: python3 não encontrado. Instale via 'xcode-select --install' ou Homebrew."
    exit 1
fi
echo "Usando Python: $PYTHON3"

# Garante que o diretório existe
mkdir -p "$(dirname "$BIN_DST")"

# Adiciona o shebang correto no script de destino
echo "Copiando script para $BIN_DST..."
echo "#!${PYTHON3}" > "$BIN_DST"
tail -n +2 "${SCRIPT_DIR}/wifi_lid_manager.py" >> "$BIN_DST"
chmod 755 "$BIN_DST"

# --- plist ---
echo "Copiando plist para $PLIST_DST..."
cp "${SCRIPT_DIR}/${DAEMON_LABEL}.plist" "$PLIST_DST"
chown root:wheel "$PLIST_DST"
chmod 644 "$PLIST_DST"

# --- Log ---
touch /var/log/wifi-lid-manager.log
chmod 644 /var/log/wifi-lid-manager.log

# --- Carrega (ou recarrega) o daemon ---
if launchctl list "$DAEMON_LABEL" &>/dev/null; then
    echo "Recarregando serviço..."
    launchctl bootout system "$PLIST_DST" 2>/dev/null || true
fi

echo "Carregando serviço..."
launchctl bootstrap system "$PLIST_DST"

echo ""
echo "✓ Instalado com sucesso!"
echo ""
echo "Comandos úteis:"
echo "  Ver logs:        tail -f /var/log/wifi-lid-manager.log"
echo "  Status:          sudo launchctl list $DAEMON_LABEL"
echo "  Desinstalar:     sudo bash uninstall.sh"
