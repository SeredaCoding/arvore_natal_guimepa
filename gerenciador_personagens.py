"""
Gerenciador de funcionários e personagens natalinos.

Trabalha apenas com arquivos locais. Não envia fotografias a serviços externos
e nunca modifica os arquivos da pasta de origem.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

import gerador_personagens as gerador

RAIZ = Path(__file__).resolve().parent


def sincronizar_assets(forcar=False):
    """Copia os assets do bundle para o perfil quando o seed mudou."""
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path.home() / "AppData" / "Local"
    destino = base / "NatalGuimepa" / "assets" / "personagens"
    origem = Path(getattr(sys, "_MEIPASS", str(RAIZ))) / "assets" / "personagens"
    manifesto = origem / "manifest.json"
    if not origem.exists() or not manifesto.exists():
        return destino

    try:
        assinatura = hashlib.sha256(manifesto.read_bytes()).hexdigest()
    except OSError:
        return destino

    marcador = destino / "seed_version.txt"
    atual = ""
    if marcador.exists():
        try:
            atual = marcador.read_text(encoding="utf-8").strip()
        except OSError:
            atual = ""

    if not forcar and atual == assinatura:
        return destino

    destino.mkdir(parents=True, exist_ok=True)
    for arquivo in origem.rglob("*"):
        if not arquivo.is_file():
            continue
        alvo = destino / arquivo.relative_to(origem)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(arquivo, alvo)
    marcador.write_text(assinatura + "\n", encoding="utf-8")
    return destino


def raiz_assets():
    """Pasta gravável dos personagens (fora do _MEIPASS no exe)."""
    if not getattr(sys, "frozen", False):
        return RAIZ / "assets" / "personagens"
    return sincronizar_assets()


ASSETS = raiz_assets()
MANIFESTO = ASSETS / "manifest.json"
ORIGEM_FOTOS = Path(
    r"C:\Users\DELL\OneDrive\projetos_geral\fotos_usuarios_ativos"
)
EXTENSOES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
PADRAO_ARQUIVO = re.compile(r"^(\d+)_(.+)\.(jpg|jpeg|png|webp|bmp)$", re.I)

STATUS = (
    "Aguardando fotos", "Aguardando análise", "Aguardando geração",
    "Aguardando aprovação", "Personagem aprovado", "Gerando animações",
    "Finalizado", "Erro",
)


def garantir_estrutura():
    ASSETS.mkdir(parents=True, exist_ok=True)
    if not MANIFESTO.exists():
        MANIFESTO.write_text("{}\n", encoding="utf-8")
    return ASSETS


def carregar_manifesto():
    garantir_estrutura()
    try:
        dados = json.loads(MANIFESTO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def salvar_manifesto(dados):
    garantir_estrutura()
    MANIFESTO.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def interpretar_nome(nome_arquivo):
    """Extrai ID e nome de `1234_NOME_SOBRENOME.jpg`."""
    encontrado = PADRAO_ARQUIVO.match(nome_arquivo)
    if not encontrado:
        return None, gerador.normalizar_nome(Path(nome_arquivo).stem)
    return encontrado.group(1), gerador.normalizar_nome(encontrado.group(2))


def listar_fotos(origem=None):
    """Lista fotos sem copiar, alterar ou excluir os originais."""
    pasta = Path(origem) if origem else ORIGEM_FOTOS
    if not pasta.exists():
        return []
    resultado = []
    for arquivo in sorted(pasta.rglob("*")):
        if not arquivo.is_file() or arquivo.suffix.lower() not in EXTENSOES:
            continue
        employee_id, nome = interpretar_nome(arquivo.name)
        try:
            tamanho = arquivo.stat().st_size
        except OSError:
            tamanho = 0
        resultado.append({
            "arquivo": str(arquivo),
            "nome_arquivo": arquivo.name,
            "employee_id": employee_id,
            "nome": nome,
            "tamanho": tamanho,
        })
    return resultado


def agrupar_por_id(fotos):
    """Agrupa fotos por ID; arquivos sem ID ficam em `sem_id`."""
    grupos = {}
    for foto in fotos:
        chave = foto["employee_id"] or "sem_id"
        grupos.setdefault(chave, []).append(foto)
    return grupos


def pasta_funcionario(employee_id):
    return ASSETS / str(employee_id)


def cadastrar(employee_id, nome, fotos=None, traits=None):
    """Cria/atualiza o cadastro e copia fotos de trabalho para o projeto."""
    manifesto = carregar_manifesto()
    chave = str(employee_id)
    dados = manifesto.get(chave, {
        "nome": nome,
        "aprovado": False,
        "status": STATUS[0],
        "data_criacao": datetime.now().isoformat(timespec="seconds"),
        "fotos": [],
        "traicos": dict(gerador.TRAIT_PADRAO),
        "personagem_base": None,
        "animacoes": {},
    })
    dados["nome"] = nome or dados["nome"]
    if traits:
        dados["traicos"].update(traits)

    destino = pasta_funcionario(chave)
    (destino / "fotos").mkdir(parents=True, exist_ok=True)
    for foto in fotos or []:
        origem = Path(foto)
        if origem.exists():
            alvo = destino / "fotos" / origem.name
            if not alvo.exists():
                shutil.copy2(origem, alvo)
            if origem.name not in dados["fotos"]:
                dados["fotos"].append(origem.name)

    if dados["fotos"]:
        dados["status"] = STATUS[1]
    manifesto[chave] = dados
    salvar_manifesto(manifesto)
    return dados


def obter(employee_id):
    return carregar_manifesto().get(str(employee_id))


def atualizar_traicos(employee_id, traits):
    manifesto = carregar_manifesto()
    dados = manifesto.get(str(employee_id))
    if not dados:
        return None
    dados["traicos"].update(traits)
    dados["status"] = STATUS[2]
    manifesto[str(employee_id)] = dados
    salvar_manifesto(manifesto)
    return dados


def gerar_base(employee_id, versao=1):
    """Gera o personagem-base (PNG transparente) a partir dos traços."""
    manifesto = carregar_manifesto()
    dados = manifesto.get(str(employee_id))
    if not dados:
        return None
    traicos = dict(dados["traicos"])
    traicos["_id"] = str(employee_id)
    imagem = gerador.desenhar_personagem(traicos, "idle", 0)
    destino = pasta_funcionario(employee_id) / "personagem_base"
    arquivo = destino / "personagem_v{}.png".format(versao)
    gerador.salvar_png(imagem, arquivo)
    dados["personagem_base"] = str(arquivo.relative_to(ASSETS)).replace("\\", "/")
    dados["status"] = STATUS[3]
    manifesto[str(employee_id)] = dados
    salvar_manifesto(manifesto)
    return arquivo


def aprovar(employee_id, aprovado, observacao=""):
    manifesto = carregar_manifesto()
    dados = manifesto.get(str(employee_id))
    if not dados:
        return None
    dados["aprovado"] = bool(aprovado)
    if observacao:
        dados["observacao"] = observacao
    dados["status"] = STATUS[4] if aprovado else STATUS[2]
    manifesto[str(employee_id)] = dados
    salvar_manifesto(manifesto)
    return dados


def gerar_animacoes(employee_id):
    """Só gera animações para personagem-base aprovado."""
    manifesto = carregar_manifesto()
    dados = manifesto.get(str(employee_id))
    if not dados or not dados.get("aprovado"):
        return None
    traicos = dict(dados["traicos"])
    traicos["_id"] = str(employee_id)
    animacoes = gerador.gerar_animacoes(employee_id, traicos)
    base = pasta_funcionario(employee_id) / "sprites"
    registro = {}
    for nome, quadros in animacoes.items():
        diretorio = base / nome
        diretorio.mkdir(parents=True, exist_ok=True)
        for indice, imagem in enumerate(quadros):
            gerador.salvar_png(imagem, diretorio / "frame_{:02d}.png".format(indice))
        registro[nome] = {
            "frames": len(quadros),
            "fps": 8 if nome == "idle" else 10,
            "diretorio": str(diretorio.relative_to(ASSETS)).replace("\\", "/") + "/",
        }
    dados["animacoes"] = registro
    dados["status"] = STATUS[6]
    manifesto[str(employee_id)] = dados
    salvar_manifesto(manifesto)
    return registro


def gerar_a_partir_foto(employee_id):
    """Gera animações com o rosto real da primeira foto do cadastro."""
    manifesto = carregar_manifesto()
    chave = str(employee_id)
    dados = manifesto.get(chave)
    if not dados or not dados.get("fotos"):
        return None

    pasta_fotos = pasta_funcionario(chave) / "fotos"
    caminho = next(
        (pasta_fotos / nome for nome in dados["fotos"]
         if (pasta_fotos / nome).exists()),
        None,
    )
    if caminho is None:
        return None

    tracos_foto = gerador.tracos_da_foto(caminho)
    if tracos_foto:
        dados["traicos"].update(tracos_foto)
    animacoes = gerador.gerar_a_partir_foto(chave, caminho, dados["traicos"])
    if not animacoes:
        return None

    base = pasta_funcionario(chave) / "sprites"
    registro = {}
    for nome, quadros in animacoes.items():
        diretorio = base / nome
        diretorio.mkdir(parents=True, exist_ok=True)
        for indice, imagem in enumerate(quadros):
            gerador.salvar_png(imagem, diretorio / "frame_{:02d}.png".format(indice))
        registro[nome] = {
            "frames": len(quadros),
            "fps": 8 if nome == "idle" else 10,
            "diretorio": str(diretorio.relative_to(ASSETS)).replace("\\", "/") + "/",
        }
    dados["animacoes"] = registro
    dados["status"] = STATUS[6]
    dados["origem_face"] = "foto"
    manifesto[chave] = dados
    salvar_manifesto(manifesto)
    return registro


def sprites_em_base64():
    """Sprites de todos os aprovados, prontos para salvar fora do exe."""
    manifesto = carregar_manifesto()
    resultado = {}
    for employee_id, dados in manifesto.items():
        if not dados.get("aprovado"):
            continue
        animacoes = {}
        for nome, info in dados.get("animacoes", {}).items():
            diretorio = ASSETS / info["diretorio"]
            quadros = sorted(diretorio.glob("frame_*.png")) \
                if diretorio.exists() else []
            if quadros:
                animacoes[nome] = [
                    base64.b64encode(arquivo.read_bytes()).decode("ascii")
                    for arquivo in quadros
                ]
        if animacoes:
            resultado[str(employee_id)] = animacoes
    return resultado


def excluir(employee_id):
    """Remove cadastro e arquivos de trabalho, sem tocar na origem."""
    manifesto = carregar_manifesto()
    chave = str(employee_id)
    if chave not in manifesto:
        return False
    manifesto.pop(chave)
    salvar_manifesto(manifesto)
    destino = pasta_funcionario(chave)
    if destino.exists():
        shutil.rmtree(destino)
    return True


def aprovados():
    return {
        chave: dados for chave, dados in carregar_manifesto().items()
        if dados.get("aprovado")
    }
