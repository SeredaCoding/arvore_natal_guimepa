"""
Gerador procedural de personagens natalinos Chibi 2D — 100% por código.

Nenhum serviço externo é utilizado. Mesmos dados de entrada (ID + traços)
sempre produzem os mesmos sprites, permitindo testes por hash.
"""

import hashlib
import io
import math
import random
import re
import unicodedata
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

TAMANHO = 128          # canvas interno de desenho
TAMANHO_SAIDA = 128    # tamanho final do frame embutido
VERSAO_ESTILO = 1
ANIMACOES = {
    "idle": 4,
    "acenando": 6,
    "andando": 6,
    "comemorando": 6,
}

TRAIT_PADRAO = {
    "pele": "#F1C27D",
    "cabelo": "#3E2723",
    "estilo_cabelo": "curto",
    "barba": "nenhuma",
    "oculos": False,
    "acessorio": "none",
    "camisa": "#D32F2F",
    "gorro": "#D32F2F",
}

ESTILOS_CABELO = ("curto", "longo", "cacheado", "careca")
BARBAS = ("nenhuma", "bigode", "barba", "barba_completa")
ACESSORIOS = ("none", "cachecol", "brinco", "fone")

PALETAS_PELE = ("#F1C27D", "#E0AC69", "#C68642", "#8D5524", "#FFDBAC")
PALETAS_CABELO = ("#3E2723", "#1B1B1B", "#6D4C41", "#B71C1C", "#9E9E9E")
PALETAS_NAVALHA = ("#D32F2F", "#2E7D32", "#1565C0", "#AD1457", "#EF6C00")


def tracos_automaticos(employee_id):
    """Traços determinísticos para revisão; podem ser editados depois."""
    semente = int.from_bytes(
        hashlib.sha256(str(employee_id).encode("utf-8")).digest()[:8], "big"
    )
    rng = random.Random(semente)
    return {
        "pele": rng.choice(PALETAS_PELE),
        "cabelo": rng.choice(PALETAS_CABELO),
        "estilo_cabelo": rng.choice(ESTILOS_CABELO),
        "barba": rng.choice(BARBAS),
        "oculos": rng.random() < 0.28,
        "acessorio": rng.choice(ACESSORIOS),
        "camisa": rng.choice(PALETAS_NAVALHA),
        "gorro": rng.choice(PALETAS_NAVALHA),
    }


def normalizar_nome(texto):
    """Remove acentos e normaliza espaços para exibição."""
    sem_acento = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento.replace("_", " ")).strip().title()


def seed_de(employee_id, traits):
    """Seed determinística a partir do ID, dos traços e da versão do estilo."""
    conteudo = "{}|{}|{}".format(
        employee_id, VERSAO_ESTILO,
        "|".join("{}={}".format(k, traits.get(k, v))
                 for k, v in sorted(TRAIT_PADRAO.items())),
    )
    return int.from_bytes(
        hashlib.sha256(conteudo.encode("utf-8")).digest()[:8], "big"
    )


def mesclar_traits(traits):
    resultado = dict(TRAIT_PADRAO)
    if isinstance(traits, dict):
        resultado.update(traits)
    return resultado


def extrair_face(caminho_foto):
    """Detecta e recorta o rosto de uma foto. Tudo processado localmente."""
    imagem = cv2.imread(str(caminho_foto))
    if imagem is None:
        return None
    cinza = cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY)
    classificador = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    if classificador.empty():
        return None
    rostos = classificador.detectMultiScale(
        cinza, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)
    )
    if len(rostos) == 0:
        return None
    x, y, larg, alt = max(rostos, key=lambda r: r[2] * r[3])
    margem = int(0.12 * max(larg, alt))
    x0 = max(0, x - margem)
    y0 = max(0, y - margem)
    x1 = min(imagem.shape[1], x + larg + margem)
    y1 = min(imagem.shape[0], y + alt + margem)
    return imagem[y0:y1, x0:x1]


def cartoonizar(face, tamanho=256):
    """Suaviza a foto e reaplica bordas para um cartoon local."""
    base = cv2.resize(face, (tamanho, tamanho), interpolation=cv2.INTER_AREA)
    suave = cv2.bilateralFilter(base, d=9, sigmaColor=100, sigmaSpace=100)
    cinza = cv2.cvtColor(suave, cv2.COLOR_BGR2GRAY)
    cinza = cv2.medianBlur(cinza, 3)
    bordas = cv2.adaptiveThreshold(
        cinza, 255,
        cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 21, 7,
    )
    cartoon = cv2.bitwise_and(suave, suave, mask=bordas)
    return Image.fromarray(
        cv2.cvtColor(cartoon, cv2.COLOR_BGR2RGB)
    ).convert("RGBA")


def _cor_media(regiao):
    """Média de uma região BGR em hexadecimal '#RRGGBB'."""
    if regiao.size == 0:
        return TRAIT_PADRAO["pele"]
    media = np.mean(regiao.reshape(-1, 3), axis=0)
    r, g, b = (int(min(255, max(0, v))) for v in reversed(media))
    return "#{:02x}{:02x}{:02x}".format(r, g, b)


def extrair_tracos(face):
    """Infere pele, cabelo, barba e óculos diretamente do rosto recortado."""
    alt, larg = face.shape[:2]
    pele = _cor_media(face[int(alt * 0.45):int(alt * 0.60),
                           int(larg * 0.20):int(larg * 0.38)])
    cabelo = _cor_media(face[int(alt * 0.04):int(alt * 0.20),
                             int(larg * 0.30):int(larg * 0.70)])
    inferior = cv2.cvtColor(face[int(alt * 0.62):], cv2.COLOR_BGR2GRAY)
    escuros = float(np.mean(inferior < 100)) if inferior.size else 0.0
    if escuros > 0.35:
        barba = "barba_completa"
    elif escuros > 0.18:
        barba = "bigode"
    else:
        barba = "nenhuma"

    oculos = False
    try:
        olhos = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_eye.xml"
        )
        if not olhos.empty():
            cinza_olhos = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
            detectados = olhos.detectMultiScale(
                cinza_olhos, scaleFactor=1.1, minNeighbors=5)
            if len(detectados) >= 2:
                faixa = face[int(alt * 0.30):int(alt * 0.48)]
                oculos = float(np.mean(
                    cv2.cvtColor(faixa, cv2.COLOR_BGR2GRAY) < 70)) > 0.12
    except cv2.error:
        oculos = False

    return {
        "pele": pele,
        "cabelo": cabelo,
        "barba": barba,
        "oculos": oculos,
    }


def tracos_da_foto(caminho_foto):
    """Retorna os traços inferidos da foto, ou None se não houver rosto."""
    face = extrair_face(caminho_foto)
    return extrair_tracos(face) if face is not None else None


def gerar_a_partir_foto(employee_id, caminho_foto, traits=None):
    """Gera animações usando o rosto da foto; None se não detectar rosto."""
    face = extrair_face(caminho_foto)
    if face is None:
        return None
    dados = mesclar_traits(traits)
    dados.update(extrair_tracos(face))
    dados["_foto_rosto"] = cartoonizar(face)
    return gerar_animacoes(employee_id, dados)


def _cor_clara(cor, fator):
    """Clareia ou escurece uma cor hexadecimal simples."""
    cor = cor.lstrip("#")
    rgb = [int(cor[i:i + 2], 16) for i in (0, 2, 4)]
    return "#{:02x}{:02x}{:02x}".format(*(
        min(255, max(0, round(c + (255 - c) * fator))) for c in rgb
    ))


def desenhar_personagem(traits, animacao="idle", frame=0,
                        tamanho=TAMANHO_SAIDA):
    """Desenha um quadro transparente do personagem."""
    if animacao not in ANIMACOES:
        animacao = "idle"
    traits = mesclar_traits(traits)
    rng = random.Random(seed_de(traits.get("_id", "padrao"), traits) + frame)
    imagem = Image.new("RGBA", (TAMANHO, TAMANHO), (0, 0, 0, 0))
    draw = ImageDraw.Draw(imagem)
    fator = 1.0

    def caixa(x1, y1, x2, y2):
        return tuple(round(v * fator) for v in (x1, y1, x2, y2))

    def linha(pontos, cor, largura):
        draw.line([(round(x * fator), round(y * fator)) for x, y in pontos],
                  fill=cor, width=max(1, round(largura * fator)), joint="curve")

    pele = traits["pele"]
    cabelo = traits["cabelo"]
    camisa = traits["camisa"]
    sombra_pele = _cor_clara(pele, -0.20)

    # Saltos e balanço suave conforme a animação.
    salto = 0
    if animacao == "comemorando":
        salto = -10 if frame % 2 == 0 else -4
    elif animacao == "idle":
        salto = round(1.5 * math.sin(frame * math.pi / 2))
    deslocamento = salto

    # Pernas e botas.
    perna_esq, perna_dir = 0, 0
    if animacao == "andando":
        perna_esq = 10 if frame % 2 == 0 else -10
        perna_dir = -perna_esq
    linha([(56, 104 + deslocamento), (52 + perna_esq, 120 + deslocamento)],
         "#37474F", 8)
    linha([(72, 104 + deslocamento), (76 + perna_dir, 120 + deslocamento)],
         "#37474F", 8)
    draw.ellipse(caixa(43 + perna_esq, 117 + deslocamento,
                       61 + perna_esq, 124 + deslocamento), fill="#263238")
    draw.ellipse(caixa(67 + perna_dir, 117 + deslocamento,
                       85 + perna_dir, 124 + deslocamento), fill="#263238")

    # Corpo e mangas.
    draw.rounded_rectangle(
        caixa(42, 66 + deslocamento, 86, 108 + deslocamento),
        radius=round(12 * fator), fill=camisa, outline=_cor_clara(camisa, -0.3),
        width=max(1, round(2 * fator)),
    )
    draw.rectangle(caixa(42, 66 + deslocamento, 86, 72 + deslocamento),
                   fill=_cor_clara(camisa, 0.25))

    # Braços.
    angulo_esq, angulo_dir = 25, -25
    if animacao == "acenando":
        angulo_esq = 140 + round(15 * math.sin(frame))
        angulo_dir = -20
    elif animacao == "comemorando":
        angulo_esq, angulo_dir = 140, -140
    elif animacao == "andando":
        angulo_esq = 35 if frame % 2 == 0 else -35
        angulo_dir = -angulo_esq

    def ponto_braco(angulo, x, y):
        rad = math.radians(angulo)
        return (x + 22 * math.cos(rad), y + 22 * math.sin(rad))

    mao_esq = ponto_braco(angulo_esq, 44, 74 + deslocamento)
    mao_dir = ponto_braco(angulo_dir, 84, 74 + deslocamento)
    linha([(44, 74 + deslocamento), mao_esq], camisa, 9)
    linha([(84, 74 + deslocamento), mao_dir], camisa, 9)
    linha([mao_esq, (mao_esq[0], mao_esq[1] + 10)], pele, 6)
    linha([mao_dir, (mao_dir[0], mao_dir[1] + 10)], pele, 6)

    # Cabeça e orelhas.
    draw.ellipse(caixa(30, 20 + deslocamento, 98, 86 + deslocamento),
                 fill=pele, outline=sombra_pele, width=max(1, round(2 * fator)))
    draw.ellipse(caixa(28, 48 + deslocamento, 38, 64 + deslocamento), fill=pele)
    draw.ellipse(caixa(90, 48 + deslocamento, 100, 64 + deslocamento), fill=pele)

    # Rosto vindo da foto (quando disponível) substitui traços procedurais.
    usar_foto = traits.get("_foto_rosto") is not None
    if usar_foto:
        largura_rosto = max(1, round(66 * fator))
        altura_rosto = max(1, round(58 * fator))
        rosto = traits["_foto_rosto"].convert("RGBA").resize(
            (largura_rosto, altura_rosto), Image.LANCZOS
        )
        mascara = Image.new("L", (largura_rosto, altura_rosto), 0)
        ImageDraw.Draw(mascara).ellipse(
            (0, 0, largura_rosto - 1, altura_rosto - 1), fill=255
        )
        imagem.paste(
            rosto,
            (round(31 * fator), round(22 * fator) + deslocamento),
            mascara,
        )
        traits = dict(traits)
        traits["estilo_cabelo"] = "careca"
        traits["barba"] = "nenhuma"
        traits["oculos"] = False

    # Cabelo.
    estilo = traits["estilo_cabelo"]
    if estilo == "careca":
        pass
    elif estilo == "longo":
        draw.ellipse(caixa(28, 14 + deslocamento, 100, 66 + deslocamento),
                     fill=cabelo)
        draw.ellipse(caixa(30, 24 + deslocamento, 98, 82 + deslocamento),
                     fill=pele)
        draw.rounded_rectangle(caixa(28, 40 + deslocamento, 40, 92 + deslocamento),
                               radius=round(6 * fator), fill=cabelo)
        draw.rounded_rectangle(caixa(88, 40 + deslocamento, 100, 92 + deslocamento),
                               radius=round(6 * fator), fill=cabelo)
    elif estilo == "cacheado":
        for _ in range(9):
            x = rng.uniform(34, 94)
            y = rng.uniform(18, 40)
            draw.ellipse(caixa(x - 9, y - 9, x + 9, y + 9), fill=cabelo)
    else:
        draw.pieslice(caixa(29, 10 + deslocamento, 99, 78 + deslocamento),
                      180, 360, fill=cabelo)

    # Barba / bigode.
    barba = traits["barba"]
    if barba in ("bigode", "barba", "barba_completa"):
        draw.ellipse(caixa(52, 60 + deslocamento, 76, 68 + deslocamento),
                     fill=cabelo)
    if barba in ("barba", "barba_completa"):
        draw.pieslice(caixa(38, 52 + deslocamento, 90, 92 + deslocamento),
                      0, 180, fill=cabelo)
        draw.ellipse(caixa(46, 58 + deslocamento, 82, 80 + deslocamento),
                     fill=pele)

    # Óculos.
    if traits["oculos"]:
        cor_oculo = "#263238"
        draw.ellipse(caixa(43, 44 + deslocamento, 61, 60 + deslocamento),
                     outline=cor_oculo, width=max(1, round(2 * fator)))
        draw.ellipse(caixa(67, 44 + deslocamento, 85, 60 + deslocamento),
                     outline=cor_oculo, width=max(1, round(2 * fator)))
        linha([(61, 51 + deslocamento), (67, 51 + deslocamento)],
             cor_oculo, 2)

    # Olhos, sobrancelhas e boca (somente no rosto procedural).
    if not usar_foto:
        piscando = animacao == "idle" and frame % 4 == 3
        for x in (52, 76):
            if piscando:
                linha([(x - 4, 54 + deslocamento), (x + 4, 54 + deslocamento)],
                      "#263238", 2)
            else:
                draw.ellipse(caixa(
                    x - 3, 50 + deslocamento, x + 3, 57 + deslocamento),
                    fill="#263238")
        draw.arc(caixa(54, 60 + deslocamento, 74, 76 + deslocamento),
                 20, 160, fill="#8D3B2E", width=max(1, round(2 * fator)))

    # Gorro de Natal.
    draw.polygon([(round(34 * fator), round(32 * fator)),
                  (round(64 * fator), round(4 * fator)),
                  (round(94 * fator), round(32 * fator))],
                 fill=traits["gorro"])
    draw.rectangle(caixa(30, 28 + deslocamento, 98, 38 + deslocamento),
                   fill="#FFFFFF")
    draw.ellipse(caixa(58, 0 + deslocamento, 70, 12 + deslocamento),
                 fill="#FFFFFF")

    # Acessório.
    acessorio = traits["acessorio"]
    if acessorio == "cachecol":
        draw.rectangle(caixa(44, 64 + deslocamento, 84, 74 + deslocamento),
                       fill="#1565C0")
        linha([(80, 72 + deslocamento), (88, 96 + deslocamento)],
              "#1565C0", 8)
    elif acessorio == "brinco":
        draw.ellipse(caixa(88, 60 + deslocamento, 94, 66 + deslocamento),
                     fill="#FFCA28")
    elif acessorio == "fone":
        draw.arc(caixa(28, 12 + deslocamento, 100, 70 + deslocamento),
                 190, 350, fill="#37474F", width=max(1, round(4 * fator)))

    if tamanho != TAMANHO:
        imagem = imagem.resize((tamanho, tamanho), Image.LANCZOS)
    return imagem


def gerar_animacoes(employee_id, traits, tamanho=TAMANHO_SAIDA):
    """Gera todos os quadros de todas as animações para um funcionário."""
    dados = mesclar_traits(traits)
    dados["_id"] = str(employee_id)
    return {
        nome: [
            desenhar_personagem(dados, nome, frame, tamanho)
            for frame in range(quantidade)
        ]
        for nome, quantidade in ANIMACOES.items()
    }


def imagem_para_base64(imagem):
    """Converte uma imagem PNG em string base64 para embutir no código."""
    buffer = io.BytesIO()
    imagem.save(buffer, format="PNG")
    import base64
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def salvar_png(imagem, caminho):
    """Salva um PNG de trabalho (uso local/visualização)."""
    destino = Path(caminho)
    destino.parent.mkdir(parents=True, exist_ok=True)
    imagem.save(destino, format="PNG")
    return destino
