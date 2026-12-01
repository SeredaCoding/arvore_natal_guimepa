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
VERSAO = "1.2.0"
REPO = "SeredaCoding/arvore_natal_guimepa"
NOME_EXE = "Natal_Guimepa.exe"

EXCLUIR = (
    "matplotlib", "numpy", "pandas", "PIL", "scipy", "cv2",
    "pytest", "unittest", "doctest", "pydoc",
)


def montar_comando(pasta_saida):
    comando = [
        sys.executable, "-m", "PyInstaller",
        "--onefile", "--noconsole", "--clean", "--noconfirm",
        "--distpath", str(pasta_saida),
        "--name", "Natal_Guimepa",
        "--icon", str(PASTA / "guimepa.ico"),
        "--hidden-import", "splash_natal",
        "--hidden-import", "atualizador",
        "--hidden-import", "configuracao",
        "--hidden-import", "compatibilidade",
        "--hidden-import", "tkinter.font",
        "--hidden-import", "winreg",
    ]
    for imagem in ("guimepa-logo-40.png", "guimepa-logo-160.png",
                   "guimepa.ico"):
        comando += ["--add-data", "{};.".format(PASTA / imagem)]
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
