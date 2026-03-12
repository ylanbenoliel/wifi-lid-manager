#!/usr/bin/env python3
"""
wifi-lid-manager
Desativa o WiFi ao dormir se não houver downloads em andamento.
Reativa o WiFi ao acordar.
Roda como LaunchDaemon (root necessário para networksetup).
"""

import ctypes
import ctypes.util
import subprocess
import time
import logging
import os
import sys
from typing import Optional

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("wifi-lid-manager")

# ---------------------------------------------------------------------------
# Frameworks
# ---------------------------------------------------------------------------
try:
    iokit = ctypes.cdll.LoadLibrary(ctypes.util.find_library("IOKit"))
    cf    = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
except Exception as exc:
    print(f"Erro ao carregar frameworks: {exc}", file=sys.stderr)
    sys.exit(1)

# Tipos de retorno / argumentos
iokit.IORegisterForSystemPower.restype  = ctypes.c_uint32
iokit.IORegisterForSystemPower.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_uint32),
]
iokit.IONotificationPortGetRunLoopSource.restype  = ctypes.c_void_p
iokit.IONotificationPortGetRunLoopSource.argtypes = [ctypes.c_void_p]
iokit.IOAllowPowerChange.restype  = ctypes.c_int32
iokit.IOAllowPowerChange.argtypes = [ctypes.c_uint32, ctypes.c_long]

cf.CFRunLoopGetCurrent.restype  = ctypes.c_void_p
cf.CFRunLoopAddSource.restype   = None
cf.CFRunLoopAddSource.argtypes  = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
cf.CFRunLoopRun.restype         = None

# kCFRunLoopDefaultMode — lê o símbolo exportado pela biblioteca
kCFRunLoopDefaultMode = ctypes.c_void_p.in_dll(cf, "kCFRunLoopDefaultMode").value

# Mensagens de energia
kIOMessageCanSystemSleep    = 0xE0000270
kIOMessageSystemWillSleep   = 0xE0000280
kIOMessageSystemWillPowerOn = 0xE0000320
kIOMessageSystemHasPoweredOn = 0xE0000300

# ---------------------------------------------------------------------------
# WiFi
# ---------------------------------------------------------------------------
_wifi_iface: Optional[str] = None


def detect_wifi_interface() -> str:
    r = subprocess.run(
        ["/usr/sbin/networksetup", "-listallhardwareports"],
        capture_output=True, text=True,
    )
    lines = r.stdout.splitlines()
    for i, line in enumerate(lines):
        if "Wi-Fi" in line or "AirPort" in line:
            for j in range(i + 1, min(i + 4, len(lines))):
                if "Device:" in lines[j]:
                    return lines[j].split("Device:")[1].strip()
    return "en0"


def wifi_interface() -> str:
    global _wifi_iface
    if not _wifi_iface:
        _wifi_iface = detect_wifi_interface()
    return _wifi_iface


def get_wifi_on() -> bool:
    r = subprocess.run(
        ["/usr/sbin/networksetup", "-getairportpower", wifi_interface()],
        capture_output=True, text=True,
    )
    return "On" in r.stdout


def set_wifi(on: bool) -> None:
    state = "on" if on else "off"
    r = subprocess.run(
        ["/usr/sbin/networksetup", "-setairportpower", wifi_interface(), state],
        capture_output=True, text=True,
    )
    if r.returncode == 0:
        log.info("WiFi %s (%s)", state, wifi_interface())
    else:
        log.error("Falha ao %s WiFi: %s", state, r.stderr.strip())


# ---------------------------------------------------------------------------
# Detecção de downloads
# ---------------------------------------------------------------------------
DOWNLOAD_PROCS = {
    "curl", "wget", "aria2c", "aria2",
    "transmission", "transmission-daemon",
    "youtube-dl", "yt-dlp",
    "rsync", "scp",
    "nix-store",
}

NETWORK_THRESHOLD_KB = 50   # KB/s — considera como download em andamento
NETWORK_SAMPLE_SEC   = 2    # segundos de amostragem


def has_download_process() -> bool:
    r = subprocess.run(["/bin/ps", "-eo", "comm="], capture_output=True, text=True)
    running = {os.path.basename(p.strip()) for p in r.stdout.splitlines() if p.strip()}
    found = running & DOWNLOAD_PROCS
    if found:
        log.info("Processos de download detectados: %s", found)
        return True
    return False


def rx_bytes() -> int:
    """Bytes recebidos na interface WiFi (linha <Link#>)."""
    iface = wifi_interface()
    r = subprocess.run(["/usr/sbin/netstat", "-ib"], capture_output=True, text=True)
    for line in r.stdout.splitlines():
        if line.startswith(iface) and "<Link#" in line:
            parts = line.split()
            try:
                return int(parts[6])   # coluna Ibytes
            except (ValueError, IndexError):
                pass
    return 0


def has_network_activity() -> bool:
    b1 = rx_bytes()
    time.sleep(NETWORK_SAMPLE_SEC)
    b2 = rx_bytes()
    kbps = (b2 - b1) / NETWORK_SAMPLE_SEC / 1024
    if kbps > NETWORK_THRESHOLD_KB:
        log.info("Atividade de rede: %.0f KB/s", kbps)
        return True
    return False


def is_downloading() -> bool:
    return has_download_process() or has_network_activity()


# ---------------------------------------------------------------------------
# Callback de energia
# ---------------------------------------------------------------------------
_root_port: int = 0
_wifi_was_on: bool = True

CALLBACK_TYPE = ctypes.CFUNCTYPE(
    None,
    ctypes.c_void_p,   # refcon
    ctypes.c_uint32,   # service
    ctypes.c_uint32,   # messageType
    ctypes.c_void_p,   # messageArgument
)


def _power_callback(refcon, service, msg_type, msg_arg):
    global _wifi_was_on

    if msg_type == kIOMessageCanSystemSleep:
        log.info("CanSystemSleep → permitindo")
        iokit.IOAllowPowerChange(_root_port, ctypes.c_long(msg_arg or 0))

    elif msg_type == kIOMessageSystemWillSleep:
        log.info("SystemWillSleep")
        _wifi_was_on = get_wifi_on()
        log.info("WiFi estava %s", "ligado" if _wifi_was_on else "desligado")
        if _wifi_was_on:
            if not is_downloading():
                log.info("Sem downloads → desativando WiFi")
                set_wifi(False)
            else:
                log.info("Download em andamento → mantendo WiFi ligado")
        iokit.IOAllowPowerChange(_root_port, ctypes.c_long(msg_arg or 0))

    elif msg_type == kIOMessageSystemWillPowerOn:
        log.info("WillPowerOn")
        if _wifi_was_on:
            log.info("Reativando WiFi")
            set_wifi(True)

    elif msg_type == kIOMessageSystemHasPoweredOn:
        log.info("HasPoweredOn")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    global _root_port

    log.info("wifi-lid-manager iniciando. Interface WiFi: %s", wifi_interface())

    notify_port = ctypes.c_void_p()
    notifier    = ctypes.c_uint32()
    callback    = CALLBACK_TYPE(_power_callback)

    _root_port = iokit.IORegisterForSystemPower(
        None,
        ctypes.byref(notify_port),
        callback,
        ctypes.byref(notifier),
    )

    if not _root_port:
        log.error("IORegisterForSystemPower falhou")
        sys.exit(1)

    source   = iokit.IONotificationPortGetRunLoopSource(notify_port)
    run_loop = cf.CFRunLoopGetCurrent()
    cf.CFRunLoopAddSource(run_loop, source, kCFRunLoopDefaultMode)

    log.info("Aguardando eventos de energia...")
    cf.CFRunLoopRun()


if __name__ == "__main__":
    main()
