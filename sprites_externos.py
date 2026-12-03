"""Sprites aprovados salvos fora do executável (persistentes entre execuções)."""

import json
import os
from pathlib import Path


def arquivo():
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path.home() / "AppData" / "Local"
    return base / "NatalGuimepa" / "personagens_sprites.json"


def carregar():
    try:
        dados = json.loads(arquivo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def salvar(dados):
    caminho = arquivo()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps(dados, ensure_ascii=False), encoding="utf-8"
    )
    return caminho


def arquivo_vistos():
    return arquivo().with_name("personagens_vistos.json")


def carregar_vistos():
    try:
        dados = json.loads(arquivo_vistos().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(dados, list):
        return []
    vistos = []
    for item in dados:
        item = str(item)
        if item not in vistos:
            vistos.append(item)
    return vistos


def salvar_vistos(ids):
    caminho = arquivo_vistos()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps([str(item) for item in ids], ensure_ascii=False),
        encoding="utf-8",
    )


def disponiveis(embutidos=None):
    """Mescla os sprites embutidos no exe com os gerados depois da instalação."""
    resultado = dict(embutidos or {})
    resultado.update(carregar())
    return resultado
