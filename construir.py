"""
Gera Natal_Guimepa.exe (arquivo único) e o version.json para publicação.

Uso:
    python construir.py
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent
VERSAO = "1.2.5"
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


def montar_comando(pasta_saida):
    escrever_modulo_mensagem()
    comando = [
        sys.executable, "-m", "PyInstaller",
        "--onefile", "--noconsole", "--clean", "--noconfirm",
        "--noupx",  # menos falsos positivos no Defender
        "--version-file", str(escrever_arquivo_versao()),
        "--distpath", str(pasta_saida),
        "--name", "Natal_Guimepa",
        "--icon", str(PASTA / "guimepa.ico"),
        "--hidden-import", "splash_natal",
        "--hidden-import", "atualizador",
        "--hidden-import", "configuracao",
        "--hidden-import", "compatibilidade",
        "--hidden-import", "recursos",
        "--hidden-import", "mensagem",
        "--hidden-import", "tkinter.font",
        "--hidden-import", "winreg",
    ]
    for modulo in EXCLUIR:
        comando += ["--exclude-module", modulo]
    comando.append(str(PASTA / "arvore_natal_guimepa.py"))
    return comando


def main():
    nome_saida = sys.argv[1] if len(sys.argv) > 1 else "dist"
    pasta_saida = PASTA / nome_saida
    exe = pasta_saida / NOME_EXE
    subprocess.run(montar_comando(pasta_saida), check=True, cwd=str(PASTA))
    if not exe.exists():
        raise SystemExit("Executável não foi gerado: {}".format(exe))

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
