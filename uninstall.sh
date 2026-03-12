#!/bin/bash
# uninstall.sh — Remove o wifi-lid-manager
set -euo pipefail

DAEMON_LABEL="com.local.wifi-lid-manager"
PLIST_DST="/Library/LaunchDaemons/${DAEMON_LABEL}.plist"
BIN_DST="/usr/local/bin/wifi-lid-manager"

if [[ $EUID -ne 0 ]]; then
    echo "Execute como root: sudo bash uninstall.sh"
    exit 1
fi

echo "=== wifi-lid-manager: desinstalação ==="

if launchctl list "$DAEMON_LABEL" &>/dev/null; then
    echo "Parando serviço..."
    launchctl bootout system "$PLIST_DST" 2>/dev/null || true
fi

[[ -f "$PLIST_DST" ]] && rm -f "$PLIST_DST" && echo "Plist removido."
[[ -f "$BIN_DST"   ]] && rm -f "$BIN_DST"   && echo "Script removido."

echo "✓ Desinstalado."
echo ""
echo "Nota: o log em /var/log/wifi-lid-manager.log foi mantido."
