"""
Checagens de compatibilidade com Windows 10 e Windows 11.

Ambos reportam a versão principal 10; a distinção é o número de build:
Windows 10 começa em 10240 e Windows 11 começa em 22000.
"""

import platform
import sys

BUILD_MINIMO_WIN10 = 10240
BUILD_MINIMO_WIN11 = 22000

# APIs do sistema usadas pelo programa, todas presentes no Windows 10 e 11.
APIS_SISTEMA = {
    "GetSystemMetrics": "user32.dll",
    "EnumDisplayMonitors": "user32.dll",
    "GetMonitorInfoW": "user32.dll",
    "SetProcessDpiAwareness": "shcore.dll",
    "SetProcessDPIAware": "user32.dll",
}


def versao_windows():
    """Devolve (principal, build) a partir de platform.version()."""
    partes = str(platform.version()).split(".")
    try:
        principal = int(partes[0])
        build = int(partes[2]) if len(partes) > 2 else 0
    except (ValueError, IndexError):
        return (0, 0)
    return principal, build


def eh_windows_10_ou_11():
    """True no Windows 10 (build >= 10240) ou Windows 11 (build >= 22000)."""
    if sys.platform != "win32":
        return False
    principal, build = versao_windows()
    return principal == 10 and build >= BUILD_MINIMO_WIN10


def eh_windows_11():
    if sys.platform != "win32":
        return False
    principal, build = versao_windows()
    return principal == 10 and build >= BUILD_MINIMO_WIN11
