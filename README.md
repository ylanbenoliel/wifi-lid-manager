# wifi-lid-manager

Serviço para macOS que desativa o WiFi ao fechar a tampa do notebook (se não houver downloads em andamento) e reativa ao abrir.

## Como funciona

| Evento | Ação |
|---|---|
| Tampa fecha (sleep) | Verifica downloads → se nenhum, desativa WiFi |
| Tampa abre (wake) | Reativa o WiFi automaticamente |

**Detecção de downloads** — verifica:
1. Processos rodando: `curl`, `wget`, `aria2c`, `transmission`, `youtube-dl`, `yt-dlp`, `rsync`, etc.
2. Taxa de rede: se > 50 KB/s nos últimos 2 segundos

**Tecnologia**: `IORegisterForSystemPower` (IOKit via ctypes) — escuta notificações de energia do kernel, sem polling, sem dependências externas.

## Log esperado

Ao fechar a tampa:
```
SystemWillSleep
WiFi estava ligado
Sem downloads → desativando WiFi
WiFi off (en0)
```

Ao abrir a tampa:
```
WillPowerOn
Reativando WiFi
WiFi on (en0)
HasPoweredOn
```

## Estrutura

```
wifi-lid-manager/
├── wifi_lid_manager.py               # Script principal
├── com.local.wifi-lid-manager.plist  # Definição do LaunchDaemon
├── install.sh                        # Instalador
└── uninstall.sh                      # Desinstalador
```

## Instalação

```bash
cd ~/wifi-lid-manager
sudo bash install.sh
```

O instalador detecta o `python3` do sistema, copia o script para `/usr/local/bin/wifi-lid-manager`, registra o LaunchDaemon em `/Library/LaunchDaemons/` e inicia o serviço.

## Comandos úteis

```bash
tail -f /var/log/wifi-lid-manager.log          # logs em tempo real
sudo launchctl list com.local.wifi-lid-manager  # status do serviço
sudo bash uninstall.sh                          # desinstalar
```

## Observações

- Roda como **root** (LaunchDaemon) — necessário para o `networksetup` controlar o hardware WiFi
- Reinicia automaticamente se o processo morrer (`KeepAlive`)
- Com monitor externo conectado (modo clamshell), o macOS não dorme, então o WiFi não é afetado
- O log é gravado via stdout redirecionado pelo launchd — não usar `FileHandler` no Python para evitar duplicatas
- Requer Python 3.10+ para `str | None`; em versões anteriores usa `Optional[str]` do `typing`
