r"""
Inicialização automática com o Windows (HKCU\Run, sem precisar de administrador).

No Linux usa o padrão XDG (~/.config/autostart) para manter paridade.
"""

import json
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


def _interpretador_sem_terminal():
    """pythonw.exe quando existir: evita abrir janela de console."""
    executavel = Path(sys.executable)
    if executavel.name.lower() == "python.exe":
        sem_console = executavel.with_name("pythonw.exe")
        if sem_console.exists():
            return sem_console
    return executavel


def comando_autostart(exe=None):
    """Comando gravado no registro, com o sinalizador de inicialização."""
    if exe:
        alvo = Path(exe)
        if alvo.suffix.lower() == ".exe":
            return '"{}" --autostart'.format(alvo)
        return '"{}" "{}" --autostart'.format(
            _interpretador_sem_terminal(), alvo)
    if getattr(sys, "frozen", False):
        return '"{}" --autostart'.format(Path(sys.executable).resolve())
    # Em desenvolvimento: pythonw.exe + caminho do script (sem terminal).
    return '"{}" "{}" --autostart'.format(
        _interpretador_sem_terminal(), Path(sys.argv[0]).resolve()
    )


def arquivo_desktop():
    return Path.home() / ".config" / "autostart" / NOME_DESKTOP


def arquivo_preferencias():
    """Preferências do usuário no perfil (gravável mesmo no exe isolado)."""
    return Path.home() / ".natal_guimepa_config.json"


def carregar_preferencias():
    """Lê o JSON de preferências; devolve {} se ausente ou inválido."""
    try:
        dados = json.loads(
            arquivo_preferencias().read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def salvar_preferencias(dados):
    try:
        arquivo_preferencias().write_text(
            json.dumps(dados, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def preferencia(nome, padrao=True):
    return carregar_preferencias().get(nome, padrao)


def definir_preferencia(nome, valor):
    dados = carregar_preferencias()
    dados[nome] = bool(valor)
    return salvar_preferencias(dados)


def garantir_autostart_inicial(exe=None, winreg_mod=None):
    """Ativa o autostart na primeira execução; respeita preferência salva."""
    dados = carregar_preferencias()
    if "autostart" in dados:
        return
    if ativar(exe=exe, winreg_mod=winreg_mod):
        dados["autostart"] = True
        salvar_preferencias(dados)


def sincronizar_autostart(winreg_mod=None):
    """Após uma atualização, aponta o autostart para o exe em execução."""
    if carregar_preferencias().get("autostart", True):
        ativar(winreg_mod=winreg_mod)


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
