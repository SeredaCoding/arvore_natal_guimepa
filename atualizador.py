"""
Verificação e aplicação de atualizações pelo GitHub — somente biblioteca padrão.

O manifesto `version.json` fica na raiz do repositório público. O exe é
baixado de um Release, validado por SHA256 e salvo numa pasta própria do
perfil do usuário. O novo exe é lançado diretamente dali — sem sobrescrever
o executável em execução e sem corrida com a extração temporária do anterior.
"""

import base64
import hashlib
import json
import os
import shutil
import subprocess
import ssl
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

try:
    import certifi
    CONTEXTO_SSL = ssl.create_default_context(cafile=certifi.where())
except Exception:
    CONTEXTO_SSL = None


def _urlopen(url, timeout):
    """Abre HTTPS com o bundle de certificados embutido no executável."""
    if CONTEXTO_SSL is None:
        return urllib.request.urlopen(url, timeout=timeout)
    return urllib.request.urlopen(url, timeout=timeout,
                                  context=CONTEXTO_SSL)

VERSAO_LOCAL = "1.2.10"
REPO = "SeredaCoding/arvore_natal_guimepa"
URL_MANIFESTO = (
    "https://raw.githubusercontent.com/{}/main/version.json".format(REPO)
)
URL_API_MANIFESTO = (
    "https://api.github.com/repos/{}/contents/version.json?ref=main".format(REPO)
)
TIMEOUT = 6
ULTIMO_ERRO = ""


def url_release(versao=None):
    """Página do Release da versão informada (ou da versão local)."""
    return "https://github.com/{}/releases/tag/v{}".format(
        REPO, versao or VERSAO_LOCAL
    )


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


def _carregar_manifesto(url=URL_MANIFESTO):
    """Lê o version.json pela API (sem cache do CDN) com fallback no raw."""
    requisicao = urllib.request.Request(
        URL_API_MANIFESTO,
        headers={
            "User-Agent": "NatalGuimepa",
            "Accept": "application/vnd.github+json",
            "Cache-Control": "no-cache",
        },
    )
    try:
        with _urlopen(requisicao, TIMEOUT) as resposta:
            dados = json.load(resposta)
        return json.loads(
            base64.b64decode(dados["content"]).decode("utf-8")
        )
    except Exception:
        with _urlopen(url, TIMEOUT) as resposta:
            return json.load(resposta)


def verificar_atualizacao(url=URL_MANIFESTO):
    """Lê o manifesto; devolve dados da versão nova ou None (silencioso)."""
    try:
        dados = _carregar_manifesto(url)
    except (urllib.error.URLError, OSError, ValueError, KeyError):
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
        "mensagem_hash": dados.get("mensagem_hash"),
        "notas": dados.get("notas", ""),
        "url": url_asset,
        "sha256": str(sha).lower(),
    }


def _janela_modal(titulo, mensagem, botoes, link=None, parent=None):
    """Diálogo Tk sempre no topo, com botões e link opcional."""
    import tkinter as tk

    root = tk.Tk() if parent is None else None
    if root is not None:
        root.withdraw()
    base = parent if parent is not None else root

    janela = tk.Toplevel(base)
    janela.title(titulo)
    janela.attributes("-topmost", True)
    janela.resizable(False, False)
    tk.Label(
        janela, text=mensagem, wraplength=420, justify="left",
        padx=18, pady=14,
    ).pack()

    frame = tk.Frame(janela)
    frame.pack(pady=(0, 12))
    resultado = {"valor": botoes[-1][1]}

    def fechar(valor):
        resultado["valor"] = valor
        janela.destroy()

    for texto, valor in botoes:
        tk.Button(
            frame, text=texto, width=13,
            command=lambda v=valor: fechar(v),
        ).pack(side="left", padx=6)

    if link:
        import webbrowser
        tk.Button(
            frame, text="Abrir Release", width=13,
            command=lambda: webbrowser.open(link),
        ).pack(side="left", padx=6)

    janela.protocol(
        "WM_DELETE_WINDOW", lambda: fechar(botoes[-1][1])
    )
    janela.update_idletasks()
    larg = janela.winfo_width()
    alt = janela.winfo_height()
    x = (janela.winfo_screenwidth() - larg) // 2
    y = (janela.winfo_screenheight() - alt) // 2
    janela.geometry("+{}+{}".format(x, y))
    janela.grab_set()
    janela.focus_force()
    base.wait_window(janela)
    if root is not None:
        root.destroy()
    return resultado["valor"]


def confirmar_atualizacao(info, parent=None):
    """Pergunta ao usuário. Retorna True se ele aceitou."""
    mensagem = "Nova versão {} disponível.\n\n{}\n\nDeseja atualizar agora?".format(
        info.get("versao", "?"), info.get("notas", "")
    )
    return _janela_modal(
        "Atualização disponível", mensagem,
        [("Sim", True), ("Agora não", False)], parent=parent,
    )


def avisar_erro(mensagem, versao=None, parent=None):
    """Mostra falha de download/verificação com link para o Release."""
    return _janela_modal(
        "Atualização", mensagem, [("OK", False)],
        link=url_release(versao), parent=parent,
    )


def baixar(url, destino, sha256, timeout=TIMEOUT * 4):
    """Baixa em blocos e confere o SHA256. Retorna True se íntegro."""
    global ULTIMO_ERRO
    ULTIMO_ERRO = ""
    resumo = hashlib.sha256()
    try:
        with _urlopen(url, timeout) as resposta, \
                open(destino, "wb") as arquivo:
            while True:
                bloco = resposta.read(65536)
                if not bloco:
                    break
                arquivo.write(bloco)
                resumo.update(bloco)
    except urllib.error.HTTPError as exc:
        ULTIMO_ERRO = "HTTP {} ao baixar o executável.".format(exc.code)
        return False
    except (urllib.error.URLError, OSError) as exc:
        ULTIMO_ERRO = "Falha de rede: {}".format(exc)
        return False
    if resumo.hexdigest().lower() != str(sha256).lower():
        ULTIMO_ERRO = "SHA256 não confere (arquivo corrompido)."
        return False
    return True


def pasta_instalacao():
    """Pasta gravável do perfil onde as versões baixadas ficam salvas."""
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path.home() / "AppData" / "Local"
    return base / "NatalGuimepa"


def gerar_script_lancamento(destino, novo, script):
    """VBS que apenas lança o novo exe; não sobrescreve nada em execução."""
    return '''Set ws = CreateObject("WScript.Shell")
WScript.Sleep 2500
ws.Run Chr(34) & "{destino}" & Chr(34), 1, False
On Error Resume Next
Set fso = CreateObject("Scripting.FileSystemObject")
fso.DeleteFile "{novo}", True
fso.DeleteFile "{script}", True
'''.format(destino=destino, novo=novo, script=script)


def aplicar_atualizacao(info, exe_atual=None, diretorio_temp=None,
                        destino_final=None):
    """Baixa, valida, salva a nova versão e a lança. True se o app deve sair."""
    global ULTIMO_ERRO
    versao = str(info.get("versao", "nova")).lstrip("vV")
    destino = Path(destino_final) if destino_final else (
        pasta_instalacao() / "Natal_Guimepa_{}.exe".format(versao)
    )
    base = Path(diretorio_temp or tempfile.gettempdir())
    pasta = base / "natal_guimepa_update"
    pasta.mkdir(parents=True, exist_ok=True)

    novo = pasta / "Natal_Guimepa_novo.exe"
    script = pasta / "atualizar.vbs"

    if not baixar(info["url"], novo, info["sha256"]):
        return False

    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(novo, destino)
    except OSError as exc:
        ULTIMO_ERRO = "Não foi possível salvar a nova versão: {}".format(exc)
        return False

    script.write_text(
        gerar_script_lancamento(destino, novo, script), encoding="utf-8"
    )
    sinalizadores = getattr(subprocess, "CREATE_NO_WINDOW", 0) | \
        getattr(subprocess, "DETACHED_PROCESS", 0)
    try:
        subprocess.Popen(
            ["wscript", str(script)],
            creationflags=sinalizadores if sys.platform == "win32" else 0,
        )
    except OSError as exc:
        ULTIMO_ERRO = "Não foi possível iniciar o atualizador: {}".format(exc)
        return False
    return True
