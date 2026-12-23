"""
Gera Natal_Guimepa.exe (arquivo único) e o version.json para publicação.

Uso:
    python construir.py
"""

import base64
import hashlib
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import gerenciador_personagens

PASTA = Path(__file__).resolve().parent
VERSAO = "1.2.10"
REPO = "SeredaCoding/arvore_natal_guimepa"
NOME_EXE = "Natal_Guimepa.exe"

EXCLUIR = (
    "matplotlib", "numpy", "pandas", "PIL", "scipy", "cv2",
    "pytest", "unittest", "doctest", "pydoc",
)


def calcular_hash_mensagem():
    """Hash do conteúdo da splash e das imagens embutidas."""
    conteudo = b"".join(
        (PASTA / nome).read_bytes()
        for nome in ("splash_natal.py", "recursos.py")
    )
    return hashlib.sha256(conteudo).hexdigest()


def escrever_modulo_mensagem():
    """Grava o hash da mensagem para o exe saber se a splash mudou."""
    hash_msg = calcular_hash_mensagem()
    (PASTA / "mensagem.py").write_text(
        '"""Hash da mensagem inicial (gerado automaticamente no build)."""\n\n'
        'MENSAGEM_HASH = "{}"\n'.format(hash_msg),
        encoding="utf-8",
    )
    return hash_msg


def escrever_recursos_personagens():
    """Gera o módulo com os sprites aprovados embutidos em base64."""
    aprovados = gerenciador_personagens.aprovados()
    linhas = [
        '"""Sprites de personagens aprovados (gerado automaticamente)."""',
        "",
        "PERSONAGENS = {",
    ]
    for employee_id, dados in sorted(aprovados.items()):
        linhas.append("    {}: {{".format(repr(str(employee_id))))
        for nome, info in sorted(dados.get("animacoes", {}).items()):
            diretorio = gerenciador_personagens.ASSETS / info["diretorio"]
            quadros = sorted(diretorio.glob("frame_*.png")) \
                if diretorio.exists() else []
            if not quadros:
                continue
            linhas.append("        {}: [".format(repr(nome)))
            for arquivo in quadros:
                dados_b64 = base64.b64encode(
                    arquivo.read_bytes()
                ).decode("ascii")
                partes = textwrap.wrap(dados_b64, 100)
                if len(partes) == 1:
                    linhas.append("            \"{}\",".format(partes[0]))
                else:
                    linhas.append("            (")
                    for parte in partes:
                        linhas.append("                \"{}\"".format(parte))
                    linhas.append("            ),")
            linhas.append("        ],")
        linhas.append("    },")
    linhas.append("}")
    caminho = PASTA / "recursos_personagens.py"
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return len(aprovados)


def escrever_build_info(debug=False):
    """Marca o executável como debug para habilitar o menu de depuração."""
    (PASTA / "build_info.py").write_text(
        '"""Marcador de build gerado automaticamente."""\n\n'
        'DEBUG = {}\n'.format("True" if debug else "False"),
        encoding="utf-8",
    )


def escrever_arquivo_versao():
    """Gera o recurso de versão do Windows (metadados do exe)."""
    partes = [int(p) for p in VERSAO.split(".")]
    while len(partes) < 4:
        partes.append(0)
    tupla = ", ".join(str(p) for p in partes[:4])
    modelo = '''# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=(__TUPLA__), prodvers=(__TUPLA__),
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
    subtype=0x0, date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', 'Guimepa'),
        StringStruct('FileDescription', 'Arvore de Natal Guimepa'),
        StringStruct('FileVersion', '__VERSAO__.0'),
        StringStruct('InternalName', 'Natal_Guimepa'),
        StringStruct('LegalCopyright', 'Copyright Guimepa'),
        StringStruct('OriginalFilename', 'Natal_Guimepa.exe'),
        StringStruct('ProductName', 'Natal Guimepa'),
        StringStruct('ProductVersion', '__VERSAO__.0')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
'''
    texto = modelo.replace("__TUPLA__", tupla).replace("__VERSAO__", VERSAO)
    caminho = PASTA / "version_info.txt"
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def montar_comando(pasta_saida, nome_exe=NOME_EXE, debug=False):
    escrever_modulo_mensagem()
    escrever_recursos_personagens()
    escrever_build_info(debug)
    comando = [
        sys.executable, "-m", "PyInstaller",
        "--onefile", "--noconsole", "--clean", "--noconfirm",
        "--noupx",  # menos falsos positivos no Defender
        "--version-file", str(escrever_arquivo_versao()),
        "--distpath", str(pasta_saida),
        "--name", Path(nome_exe).stem,
        "--icon", str(PASTA / "guimepa.ico"),
        "--hidden-import", "splash_natal",
        "--hidden-import", "atualizador",
        "--hidden-import", "configuracao",
        "--hidden-import", "compatibilidade",
        "--hidden-import", "recursos",
        "--hidden-import", "recursos_personagens",
        "--hidden-import", "sprites_externos",
        "--hidden-import", "personagens_widget",
        "--hidden-import", "efeitos",
        "--hidden-import", "hud_debug",
        "--hidden-import", "build_info",
        "--hidden-import", "mensagem",
        "--hidden-import", "tkinter.font",
        "--hidden-import", "certifi",
        "--collect-data", "certifi",
        "--hidden-import", "winreg",
    ]
    if debug and (PASTA / "assets").exists():
        comando += ["--add-data", "{};assets".format(PASTA / "assets")]
    excluir = tuple(
        m for m in EXCLUIR if not (debug and m in ("PIL", "cv2", "numpy"))
    )
    for modulo in excluir:
        comando += ["--exclude-module", modulo]
    if debug:
        for modulo in ("gerador_personagens", "gerenciador_personagens",
                       "gerenciador_ui", "personagens_widget",
                       "recursos_personagens", "cv2", "cv2.data",
                       "numpy", "comandos_remotos", "paho.mqtt.client",
                       "paho.mqtt"):
            comando += ["--hidden-import", modulo]
    else:
        # A release não usa comandos remotos: mantém o executável leve.
        for modulo in ("comandos_remotos", "paho", "paho.mqtt",
                       "paho.mqtt.client"):
            comando += ["--exclude-module", modulo]
    comando.append(str(PASTA / "arvore_natal_guimepa.py"))
    return comando


def main():
    argumentos = [a for a in sys.argv[1:] if not a.startswith("--")]
    debug = "--debug" in sys.argv
    nome_exe = "Natal_Guimepa_DEBUG.exe" if debug else NOME_EXE
    nome_saida = (argumentos[0] if argumentos
                  else ("dist_debug" if debug else "dist"))
    pasta_saida = PASTA / nome_saida
    exe = pasta_saida / nome_exe
    subprocess.run(montar_comando(pasta_saida, nome_exe, debug),
                   check=True, cwd=str(PASTA))
    if not exe.exists():
        raise SystemExit("Executável não foi gerado: {}".format(exe))

    if debug:
        print("BUILD DEBUG:", exe)
        print("version.json não foi alterado.")
        return

    sha = hashlib.sha256(exe.read_bytes()).hexdigest()
    manifesto = {
        "versao": VERSAO,
        "mensagem_hash": calcular_hash_mensagem(),
        "notas": "Árvore de Natal Guimepa com splash e atualização automática.",
        "windows": {
            "url": (
                "https://github.com/{}/releases/download/v{}/{}".format(
                    REPO, VERSAO, NOME_EXE
                )
            ),
            "sha256": sha,
        },
    }
    (PASTA / "version.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print("Executável:", exe)
    print("Tamanho: {:.1f} MB".format(exe.stat().st_size / 1024 / 1024))
    print("SHA256:", sha)
    print("version.json atualizado.")
    print("Publicar: crie o Release v{} e suba {} como asset.".format(
        VERSAO, NOME_EXE))


if __name__ == "__main__":
    main()
