"""
Verificação e aplicação de atualizações pelo GitHub — somente biblioteca padrão.

O manifesto `version.json` fica na raiz do repositório público. O exe é
baixado de um Release, validado por SHA256 e trocado por um atualizador
temporário (no Windows o executável em execução não pode ser sobrescrito).
"""

import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

VERSAO_LOCAL = "1.1.0"
REPO = "SeredaCoding/arvore_natal_guimepa"
URL_MANIFESTO = (
    "https://raw.githubusercontent.com/{}/main/version.json".format(REPO)
)
TIMEOUT = 6


def versao_como_tupla(texto):
    """Converte 'v1.2.3' em (1, 2, 3); inválido vira (0, 0, 0)."""
    try:
        partes = str(texto).strip().lstrip("vV").split(".")
        return tuple(int(p) for p in partes)
    except (ValueError, AttributeError):
        return (0, 0, 0)


def nova_versao_disponivel(manifesto):
    """True apenas se a versão remota for maior que a embutida no exe."""
    return versao_como_tupla(
        manifesto.get("versao", "0")
    ) > versao_como_tupla(VERSAO_LOCAL)


def verificar_atualizacao(url=URL_MANIFESTO):
    """Lê o manifesto; devolve dados da versão nova ou None (silencioso)."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resposta:
            dados = json.load(resposta)
    except (urllib.error.URLError, OSError, ValueError):
        return None

    if not isinstance(dados, dict) or not nova_versao_disponivel(dados):
        return None

    info = dados.get("windows")
    if not isinstance(info, dict):
        return None

    url_asset = info.get("url")
    sha = info.get("sha256")
    if not url_asset or not sha or not str(url_asset).startswith("https://"):
        return None

    return {
        "versao": dados.get("versao"),
        "notas": dados.get("notas", ""),
        "url": url_asset,
        "sha256": str(sha).lower(),
    }


def confirmar_atualizacao(info, parent=None):
    """Pergunta ao usuário. Retorna True se ele aceitou."""
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk() if parent is None else None
    if root is not None:
        root.withdraw()
    try:
        return messagebox.askyesno(
            "Atualização disponível",
            "Nova versão {} disponível.\n\n{}\n\nDeseja atualizar agora?".format(
                info.get("versao", "?"), info.get("notas", "")
            ),
            parent=parent,
        )
    finally:
        if root is not None:
            root.destroy()


def baixar(url, destino, sha256, timeout=TIMEOUT * 4):
    """Baixa em blocos e confere o SHA256. Retorna True se íntegro."""
    resumo = hashlib.sha256()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resposta, \
                open(destino, "wb") as arquivo:
            while True:
                bloco = resposta.read(65536)
                if not bloco:
                    break
                arquivo.write(bloco)
                resumo.update(bloco)
    except (urllib.error.URLError, OSError):
        return False
    return resumo.hexdigest().lower() == str(sha256).lower()


def gerar_script_atualizador(novo, destino, script):
    """Texto do VBS que troca o exe depois que este processo terminou."""
    return '''Set ws = CreateObject("WScript.Shell")
WScript.Sleep 1500
Set fso = CreateObject("Scripting.FileSystemObject")
fso.CopyFile "{novo}", "{destino}", True
ws.Run Chr(34) & "{destino}" & Chr(34), 1, False
On Error Resume Next
fso.DeleteFile "{novo}", True
fso.DeleteFile "{script}", True
'''.format(novo=novo, destino=destino, script=script)


def aplicar_atualizacao(info, exe_atual=None, diretorio_temp=None):
    """Baixa, valida, agenda a troca e retorna True se o app deve sair."""
    exe = Path(exe_atual or sys.executable).resolve()
    base = Path(diretorio_temp or tempfile.gettempdir())
    pasta = base / "natal_guimepa_update"
    pasta.mkdir(parents=True, exist_ok=True)

    novo = pasta / "Natal_Guimepa_novo.exe"
    script = pasta / "atualizar.vbs"

    if not baixar(info["url"], novo, info["sha256"]):
        return False

    script.write_text(
        gerar_script_atualizador(novo, exe, script), encoding="utf-8"
    )
    sinalizadores = getattr(subprocess, "CREATE_NO_WINDOW", 0) | \
        getattr(subprocess, "DETACHED_PROCESS", 0)
    try:
        subprocess.Popen(
            ["wscript", str(script)],
            creationflags=sinalizadores if sys.platform == "win32" else 0,
        )
    except OSError:
        return False
    return True
