r"""
Inicialização automática com o Windows (HKCU\Run, sem precisar de administrador).

No Linux usa o padrão XDG (~/.config/autostart) para manter paridade.
"""

import sys
from pathlib import Path

if sys.platform == "win32":
    import winreg  # importado no topo para o PyInstaller incluir no bundle

CHAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOME = "NatalGuimepa"
NOME_DESKTOP = "natal_guimepa.desktop"


def caminho_executavel():
    """Caminho do exe quando empacotado; do script quando em desenvolvimento."""
    return Path(sys.executable if getattr(sys, "frozen", False)
                else sys.argv[0]).resolve()


def comando_autostart(exe=None):
    """Comando gravado no registro, com o sinalizador de inicialização."""
    alvo = Path(exe) if exe else caminho_executavel()
    return '"{}" --autostart'.format(alvo)


def arquivo_desktop():
    return Path.home() / ".config" / "autostart" / NOME_DESKTOP


def ativo(winreg_mod=None):
    """True se a inicialização automática estiver ligada."""
    if sys.platform == "win32":
        wr = winreg_mod or winreg
        try:
            with wr.OpenKey(wr.HKEY_CURRENT_USER, CHAVE_RUN) as chave:
                valor, _ = wr.QueryValueEx(chave, NOME)
            return "--autostart" in str(valor)
        except OSError:
            return False
    return arquivo_desktop().exists()


def ativar(exe=None, winreg_mod=None):
    """Liga a inicialização automática. Retorna False se não conseguir."""
    if sys.platform == "win32":
        wr = winreg_mod or winreg
        try:
            with wr.CreateKey(wr.HKEY_CURRENT_USER, CHAVE_RUN) as chave:
                wr.SetValueEx(
                    chave, NOME, 0, wr.REG_SZ, comando_autostart(exe)
                )
            return True
        except OSError:
            return False

    alvo = arquivo_desktop()
    try:
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(
            "[Desktop Entry]\nType=Application\nName=Natal Guimepa\n"
            "Exec={}\nTerminal=false\n".format(comando_autostart(exe)),
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def desativar(winreg_mod=None):
    """Desliga a inicialização automática. Retorna False se não conseguir."""
    if sys.platform == "win32":
        wr = winreg_mod or winreg
        try:
            with wr.OpenKey(wr.HKEY_CURRENT_USER, CHAVE_RUN, 0,
                            wr.KEY_SET_VALUE) as chave:
                wr.DeleteValue(chave, NOME)
            return True
        except OSError:
            return False

    alvo = arquivo_desktop()
    try:
        if alvo.exists():
            alvo.unlink()
        return True
    except OSError:
        return False
