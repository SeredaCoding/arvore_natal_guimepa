"""
Exibição ocasional de personagens aprovados dentro do widget natalino.

Reutiliza o Canvas e o ciclo `_animar` existentes. Não cria outra engine.
"""

import math
import os
import random
import time
import tkinter as tk

import recursos_personagens
import sprites_externos

NOMES_ANIMACAO = ("idle", "acenando", "andando", "comemorando")
INTERVALO_MIN_S = 40
INTERVALO_MAX_S = 80
DURACAO_EXIBICAO_S = 8.0
GRUPO_MIN = 3
GRUPO_MAX = 3
VELOCIDADE_CAMINHADA = 30
ATRASO_ENTRE_PERSONAGENS = 0.9
TAMANHO_SPRITE_BASE = 64
LINHA_PISO_BASE = 176


def reposicionar_personagens(canvas):
    """Personagens na frente das luzes e atrás dos botões de controle.

    O Tk empilha os itens na ordem de criação; as luzes são recriadas
    quando o pisca-pisca muda e ficariam por cima dos personagens.
    """
    try:
        if not canvas.find_withtag("personagem"):
            return
        canvas.tag_raise("personagem")
        canvas.tag_lower("luz", "personagem")
        canvas.tag_raise("controle")
    except tk.TclError:
        pass


class PersonagemAnimado:
    """Personagem que caminha da esquerda para a direita no piso da árvore."""

    def __init__(self, canvas, dados, px, largura, altura, escala=1.0,
                 atraso=0.0):
        self.canvas = canvas
        self.dados = dados
        self.px = px
        self.escala = escala
        self.largura = largura
        self.tamanho = round(TAMANHO_SPRITE_BASE * escala)
        self.atraso = atraso
        self.imagens = []
        self.quadros = []
        ordem = ("andando",) + tuple(
            nome for nome in NOMES_ANIMACAO if nome != "andando")
        for nome in ordem:
            quadros = dados.get(nome) or []
            if not quadros:
                continue
            imagens = []
            for conteudo in quadros:
                imagem = tk.PhotoImage(data=conteudo)
                imagem = imagem.subsample(2)  # 128 px -> ~64 px
                imagens.append(imagem)
            self.quadros = imagens
            self.fps = 10
            break
        if not self.quadros:
            self.fps = 8
        self.imagens = self.quadros
        self.indice = 0
        self.idade = 0.0
        self.acumulador = 0.0
        self.x = -self.tamanho
        self.y_base = px(LINHA_PISO_BASE) - self.tamanho
        self.y = self.y_base
        self.item = canvas.create_image(
            self.x, self.y, image=self.quadros[0] if self.quadros else None,
            anchor="nw", tags="personagem")
        try:
            canvas.tag_raise(self.item)
            canvas.tag_lower(self.item, "controle")
        except tk.TclError:
            pass
        reposicionar_personagens(canvas)

    def atualizar(self, dt):
        self.idade += dt
        if self.idade >= self.atraso:
            self.x += VELOCIDADE_CAMINHADA * self.escala * dt
            self.y = self.y_base - abs(math.sin(
                self.idade * 8 * self.escala)) * 2 * self.escala
            self.canvas.coords(self.item, self.x, self.y)
            self.acumulador += dt
            passo = 1.0 / self.fps
            while self.acumulador >= passo and self.quadros:
                self.acumulador -= passo
                self.indice = (self.indice + 1) % len(self.quadros)
                self.canvas.itemconfig(
                    self.item, image=self.quadros[self.indice])
        return self.x < self.largura + self.tamanho

    def destruir(self):
        self.canvas.delete(self.item)
        self.imagens.clear()


class AgendadorPersonagens:
    """Escolhe personagens aprovados e os exibe de vez em quando."""

    def __init__(self, canvas, largura, altura, px, escala=1.0):
        self.canvas = canvas
        self.largura = largura
        self.altura = altura
        self.px = px
        self.escala = escala
        self.ativos = []
        self.habilitado = True
        self._proxima = time.monotonic() + random.uniform(
            INTERVALO_MIN_S, INTERVALO_MAX_S)

    @staticmethod
    def personagens_disponiveis():
        return sprites_externos.disponiveis(
            getattr(recursos_personagens, "PERSONAGENS", {}))

    def _escolher_grupo(self):
        """Escolhe 3 não vistos; só reinicia o ciclo quando todos passaram."""
        disponiveis = list(self.personagens_disponiveis())
        if not disponiveis:
            return []

        vistos = [
            item for item in sprites_externos.carregar_vistos()
            if item in disponiveis
        ]
        forçado = os.environ.get("NATAL_DEBUG_PERSONAGEM", "").strip()
        if forçado and forçado in disponiveis:
            if forçado not in vistos:
                vistos = vistos + [forçado]
            sprites_externos.salvar_vistos(vistos)
            return [forçado]

        candidatos = [item for item in disponiveis if item not in vistos]
        if len(candidatos) < GRUPO_MIN:
            candidatos = list(disponiveis)
            vistos = []

        quantidade = min(len(candidatos), GRUPO_MAX)
        escolhidos = random.sample(candidatos, quantidade)
        sprites_externos.salvar_vistos(vistos + escolhidos)
        return escolhidos

    def atualizar(self, dt):
        agora = time.monotonic()
        if self.habilitado and agora >= self._proxima:
            grupo = self._escolher_grupo()
            if grupo and len(self.ativos) == 0:
                dados_disponiveis = self.personagens_disponiveis()
                for indice, employee_id in enumerate(grupo):
                    self.ativos.append(PersonagemAnimado(
                        self.canvas, dados_disponiveis[employee_id],
                        self.px, self.largura, self.altura, self.escala,
                        atraso=indice * ATRASO_ENTRE_PERSONAGENS,
                    ))
            self._proxima = agora + random.uniform(
                INTERVALO_MIN_S, INTERVALO_MAX_S)
        for personagem in list(self.ativos):
            if not personagem.atualizar(dt):
                personagem.destruir()
                self.ativos.remove(personagem)

    def desativar(self):
        self.habilitado = False
        for personagem in list(self.ativos):
            personagem.destruir()
        self.ativos.clear()
