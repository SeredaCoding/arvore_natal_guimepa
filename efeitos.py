"""
Efeitos natalinos temporários desenhados atrás da árvore.

Cada efeito é autocontido: cria seus itens, atualiza por alguns segundos e
se remove ao terminar. Imagens vêm de recursos.py (base64), sem arquivos externos.
"""

import math
import random
import tkinter as tk

import recursos

NOMES = ("noel", "boneco", "estrela", "bola")


class Efeito:
    """Classe base com ciclo de vida e gerenciamento de itens do canvas."""

    def __init__(self, canvas, largura, altura, px=lambda valor: valor,
                 imagem_factory=None, duracao=8.0):
        self.canvas = canvas
        self.largura = largura
        self.altura = altura
        self.px = px
        self.imagem_factory = imagem_factory or (
            lambda dados: tk.PhotoImage(data=dados)
        )
        self.imagens = []
        self.itens = []
        self.idade = 0.0
        self.duracao = duracao

    def _imagem(self, dados):
        imagem = self.imagem_factory(dados)
        self.imagens.append(imagem)
        return imagem

    def _item(self, tipo, *args, **kwargs):
        item = getattr(self.canvas, "create_" + tipo)(*args, **kwargs)
        self.itens.append(item)
        try:
            # Fica atrás dos botões, mas à frente da árvore, para ser visível.
            self.canvas.tag_lower(item, "controle")
        except Exception:
            pass
        return item

    def atualizar(self, dt):
        self.idade += dt
        self._mover(self.idade)
        return self.idade < self.duracao

    def _mover(self, _tempo):
        """Sobrescrito pelas subclasses."""

    def destruir(self):
        for item in self.itens:
            self.canvas.delete(item)
        self.itens.clear()
        self.imagens.clear()


class Noel(Efeito):
    """Papai Noel correndo da esquerda para a direita com sua sacola."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("duracao", 8.0)
        super().__init__(*args, **kwargs)
        self.item = self._item(
            "image", -self.px(40), self.altura * 0.42,
            image=self._imagem(recursos.SPRITE_NOEL),
        )

    def _mover(self, tempo):
        progresso = tempo / self.duracao
        x = -self.px(40) + (self.largura + self.px(80)) * progresso
        y = self.altura * 0.42 + self.px(5) * math.sin(tempo * 7)
        self.canvas.coords(self.item, x, y)


class Rena(Efeito):
    """Rena correndo para a frente (esquerda → direita), sem moonwalk."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("duracao", 7.0)
        super().__init__(*args, **kwargs)
        self.item = self._item(
            "image", -self.px(44), self.altura * 0.30,
            image=self._imagem(recursos.SPRITE_RENA),
        )
        self.nariz = self._item(
            "oval", 0, 0, self.px(4), self.px(4),
            fill="#FF1744", outline="#FF1744",
        )

    def _mover(self, tempo):
        progresso = tempo / self.duracao
        x = -self.px(44) + (self.largura + self.px(88)) * progresso
        y = self.altura * 0.30 + self.px(8) * math.sin(tempo * 4)
        self.canvas.coords(self.item, x, y)
        cor = "#FF1744" if int(tempo * 4) % 2 == 0 else "#FFCDD2"
        self.canvas.itemconfig(self.nariz, fill=cor, outline=cor)
        self.canvas.coords(
            self.nariz, x + self.px(39), y + self.px(11),
            x + self.px(44), y + self.px(16),
        )


class Boneco(Efeito):
    """Boneco de neve que quica no lugar."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("duracao", 7.0)
        super().__init__(*args, **kwargs)
        self.x = self.largura * 0.5 - self.px(15)
        self.base_y = self.altura * 0.62
        self.item = self._item(
            "image", self.x, self.base_y,
            image=self._imagem(recursos.SPRITE_BONECO),
        )

    def _mover(self, tempo):
        y = self.base_y - abs(math.sin(tempo * 3)) * self.px(14)
        self.canvas.coords(self.item, self.x, y)


class Estrela(Efeito):
    """Estrela cadente com rastro diagonal."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("duracao", 1.8)  # queda rápida
        super().__init__(*args, **kwargs)
        self.item = self._item(
            "image", self.largura, 0,
            image=self._imagem(recursos.SPRITE_ESTRELA),
        )
        self.rastro = self._item(
            "line", 0, 0, 0, 0, fill="#FFD54F", width=2,
        )

    def _mover(self, tempo):
        progresso = tempo / self.duracao
        # Aceleração: começa devagar no topo e despacha no fim.
        x = self.largura * (1 - progresso)
        y = self.altura * (progresso ** 1.8) * 0.9
        self.canvas.coords(self.item, x, y)
        self.canvas.coords(
            self.rastro, x + self.px(20), y - self.px(12),
            x + self.px(66), y - self.px(46),
        )


class Bola(Efeito):
    """Bola de enfeite que cai e quica suavemente."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("duracao", 6.0)
        super().__init__(*args, **kwargs)
        self.x = self.largura * random.random()
        self.item = self._item(
            "image", self.x, 0,
            image=self._imagem(recursos.SPRITE_BOLA),
        )

    def _mover(self, tempo):
        progresso = tempo / self.duracao
        y = (self.altura - self.px(25)) * (progresso ** 1.5)
        y -= abs(math.sin(tempo * 3)) * self.px(6)
        self.canvas.coords(self.item, self.x + math.sin(tempo * 2) * self.px(4), y)


FABRICA = {
    "noel": Noel,
    "boneco": Boneco,
    "estrela": Estrela,
    "bola": Bola,
}


def criar_efeito(nome, canvas, largura, altura, px=lambda valor: valor,
                 imagem_factory=None):
    """Cria um efeito pelo nome; retorna None para nome desconhecido."""
    classe = FABRICA.get(nome)
    if classe is None:
        return None
    return classe(
        canvas, largura, altura, px=px, imagem_factory=imagem_factory
    )
