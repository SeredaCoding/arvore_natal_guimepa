"""
Árvore de Natal animada em tkinter — edição Guimepa (versão leve).

    • Janela 140x180, sem borda e sem barra de título
    • Fundo transparente e sempre na frente de todas as janelas
    • Arraste com o botão esquerdo para reposicionar (posição lembrada)
    • Botão × para fechar (canto superior direito)
    • Botão de engrenagem: iniciar com o Windows / checar atualizações
    • Verificação de atualização na abertura (via GitHub)
    • Árvore verde com luzes e presentes em azul/branco
    • Logo Guimepa pulsando no topo, com halo e raios
    • Neve caindo ao fundo, 10 fps e cores em cache (baixo consumo)
    • Fecha também com ESC ou botão direito do mouse

Para rodar:
    python arvore_natal_guimepa.py
"""

import json
import math
import os
import random
import sys
import threading
import time
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from tkinter import messagebox

import atualizador
import configuracao
import mensagem
import recursos
import splash_natal as splash

# ------------------------------------------------------------------ configuração
LARGURA = 140
ALTURA = 210  # espaço extra para a contagem abaixo da árvore
MARGEM_DIREITA = 16
MARGEM_INFERIOR = 56  # deixa a árvore acima da barra de tarefas do Windows
INTERVALO_MS = 100    # 10 fps: suave e bem leve
INTERVALO_VERIFICACAO_MS = 20 * 60 * 1000  # update a cada 20 minutos
PAUSA_APOS_RECUSA_S = 3600  # "Agora não" silencia por 1 hora
QUANTIDADE_FLOCOS = 12  # mais neve, ainda barato para o Tk
SEMPRE_NO_TOPO = True  # sempre na frente de tudo

# Cor-chave da transparência: nunca pode ser usada nos desenhos.
COR_TRANSPARENTE = "#010203"

CX = LARGURA // 2  # centro horizontal da árvore

# Azuis amostrados do logo Guimepa.
AZUL_GUIMEPA = "#4BBDF3"
AZUL_CLARO = "#8FD9FF"
AZUL_ESCURO = "#1976B9"
BRANCO = "#FFFFFF"
VERMELHO = "#E53935"
DOURADO = "#FFB300"

# Cada camada tem um verde iluminado (esquerda) e um verde na sombra (direita).
VERDES = (
    ("#128A4A", "#0C6A39"),  # camada de baixo
    ("#1CA45A", "#147C45"),  # camada do meio
    ("#27C06C", "#1E9B54"),  # camada de cima
)
CONTORNO_ARVORE = "#073A20"
VASO = AZUL_ESCURO
VASO_BORDA = AZUL_GUIMEPA
VASO_CONTORNO = "#0D4E80"
SOMBRA = "#243B4A"

# Paleta natalina com o azul Guimepa entre cores quentes.
PALETA_LUZES = (
    "#FFCA28", "#FF7043", "#FF4081",
    AZUL_GUIMEPA, "#66BB6A", BRANCO,
)

# 15 posições: mais cor sem pesar no Tk (10 fps).
POSICOES_LUZES = (
    (70, 46), (62, 62), (78, 63),
    (62, 84), (70, 76), (56, 92), (84, 93),
    (70, 100), (58, 106), (82, 106),
    (48, 126), (78, 118), (92, 126),
    (58, 130), (70, 138),
)

ARQUIVO_LOGO = "guimepa-logo-40.png"  # PNG 720px reduzido com anti-aliasing
ARQUIVO_ICO = "guimepa.ico"
ARQUIVO_POSICAO = "posicao.json"
CY_LOGO = 24


def caminho_recurso(nome):
    """Localiza um arquivo ao lado do script ou dentro do pacote PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / nome
    return Path(__file__).resolve().parent / nome


def caminho_posicao():
    """Arquivo gravável da posição (no perfil do usuário quando for .exe)."""
    if getattr(sys, "frozen", False):
        return Path.home() / "arvore_natal_guimepa_posicao.json"
    return Path(__file__).resolve().parent / ARQUIVO_POSICAO


def limites_virtuais(root):
    """Área que cobre todos os monitores: (esq, topo, dir, baixo).

    No Windows usa as métricas SM_*VIRTUALSCREEN (inclui monitores à esquerda
    /acima do principal, com coordenadas negativas). No Linux consulta o xrandr.
    Se nada disso estiver disponível, cai para o monitor principal.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            user32 = ctypes.windll.user32
            esq = user32.GetSystemMetrics(76)   # SM_XVIRTUALSCREEN
            topo = user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
            larg = user32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
            alt = user32.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN
            if larg and alt:
                return esq, topo, esq + larg, topo + alt
        except Exception:
            pass
    elif sys.platform.startswith("linux"):
        try:
            import re
            import subprocess
            saida = subprocess.check_output(
                ["xrandr", "--query"], text=True,
                stderr=subprocess.DEVNULL, timeout=2,
            )
            modos = re.findall(
                r"\bconnected\s+(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", saida
            )
            if modos:
                esq = min(int(m[2]) for m in modos)
                topo = min(int(m[3]) for m in modos)
                direita = max(int(m[2]) + int(m[0]) for m in modos)
                baixo = max(int(m[3]) + int(m[1]) for m in modos)
                if direita > esq and baixo > topo:
                    return esq, topo, direita, baixo
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


# --------------------------------------------------------------- utilidades RGB
def limitar(valor):
    """Mantém o valor entre 0 e 1."""
    return max(0.0, min(1.0, valor))


def hex_para_rgb(cor):
    """Converte '#RRGGBB' em uma tupla de inteiros."""
    return tuple(int(cor[i:i + 2], 16) for i in (1, 3, 5))


def rgb_para_hex(rgb):
    """Converte uma tupla de inteiros em '#RRGGBB'."""
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def misturar(cor_a, cor_b, fator):
    """Interpolação linear entre duas cores (0 = A, 1 = B)."""
    a, b = hex_para_rgb(cor_a), hex_para_rgb(cor_b)
    return rgb_para_hex(tuple(round(x + (y - x) * fator) for x, y in zip(a, b)))


@lru_cache(maxsize=512)
def cor_com_brilho(rgb, passo):
    """Cor com brilho quantizado em 16 níveis — evita montar strings por quadro."""
    fator = passo / 16
    return rgb_para_hex(tuple(min(255, round(c * fator)) for c in rgb))


@lru_cache(maxsize=256)
def cor_misturada(cor_a, cor_b, passo):
    """Mistura de cores com o fator quantizado."""
    return misturar(cor_a, cor_b, passo / 16)


def nivel(valor):
    """Converte um brilho 0..1 em um dos 17 níveis inteiros."""
    return max(0, min(16, round(valor * 16)))


def esperar_inicializacao(argv, dormir=time.sleep, segundos=10):
    """No autostart, aguarda o Windows terminar de carregar antes da splash."""
    if "--autostart" in argv:
        dormir(segundos)


def deve_mostrar_splash(hash_salvo):
    """Só mostra a introdução quando o conteúdo da mensagem mudou."""
    return hash_salvo != mensagem.MENSAGEM_HASH


def atualizacao_automatica():
    """Padrão é ligada; o usuário pode desativar no menu."""
    return not configuracao.preferencia(
        "desativar_atualizacao_automatica", False)


def avisar_falha_atualizacao(info, parent=None):
    """Mostra o motivo da falha de download sem fechar a aplicação."""
    atualizador.avisar_erro(
        "Não foi possível baixar a versão {}.\n\n{}".format(
            info.get("versao", "?"),
            atualizador.ULTIMO_ERRO or "Erro desconhecido.",
        ),
        versao=info.get("versao"), parent=parent,
    )


# --------------------------------------------------------------------- luzinha
class Luz:
    """Halo suave + núcleo brilhante, com piscar lento e imprevisível."""

    def __init__(self, x, y, cor):
        self.x, self.y = x, y
        self.rgb = hex_para_rgb(cor)
        self.fase = random.uniform(0, 2 * math.pi)
        self.velocidade = random.uniform(0.6, 1.2)   # onda bem calma
        self.alvo = random.uniform(0.35, 0.95)
        self.atual = self.alvo
        self.id_halo = None
        self.id_nucleo = None

    def atualizar(self, tempo, canvas):
        # O alvo muda raramente e é alcançado aos poucos (transição macia).
        if random.random() < 0.012:
            self.alvo = random.uniform(0.3, 1.0)
        self.atual += (self.alvo - self.atual) * 0.035

        onda = 0.5 + 0.5 * math.sin(tempo * self.velocidade + self.fase)
        brilho = limitar(0.6 * onda + 0.4 * self.atual)

        # O núcleo nunca apaga totalmente; o halo acompanha com intensidade menor.
        cor_nucleo = cor_com_brilho(self.rgb, nivel(0.45 + 0.55 * brilho))
        cor_halo = cor_com_brilho(self.rgb, nivel(0.16 + 0.24 * brilho))
        raio_nucleo = 1.6 + 0.9 * brilho
        raio_halo = 3.6 + 1.6 * brilho

        canvas.itemconfig(self.id_nucleo, fill=cor_nucleo, outline=cor_nucleo)
        canvas.coords(self.id_nucleo,
                      self.x - raio_nucleo, self.y - raio_nucleo,
                      self.x + raio_nucleo, self.y + raio_nucleo)
        canvas.itemconfig(self.id_halo, fill=cor_halo, outline=cor_halo)
        canvas.coords(self.id_halo,
                      self.x - raio_halo, self.y - raio_halo,
                      self.x + raio_halo, self.y + raio_halo)


# ------------------------------------------------------------------- floco de neve
class Floco:
    """Pequeno ponto branco que desce devagar e deriva suavemente."""

    def __init__(self, canvas):
        self.x_base = random.uniform(8, LARGURA - 8)
        self.y = random.uniform(0, ALTURA)
        self.velocidade = random.uniform(3, 9)      # pixels por segundo
        self.amplitude = random.uniform(1.5, 5.5)   # desvio lateral
        self.fase = random.uniform(0, 2 * math.pi)
        self.raio = random.uniform(0.9, 2.0)        # flocos um pouco maiores
        self.cor = misturar("#90A7AE", "#FFFFFF", random.uniform(0.35, 1.0))
        self.id = canvas.create_oval(0, 0, 1, 1, fill=self.cor, outline=self.cor)

    def atualizar(self, dt, tempo, canvas):
        self.y += self.velocidade * dt
        if self.y > ALTURA + 3:
            self.y = -3
            self.x_base = random.uniform(8, LARGURA - 8)

        x = self.x_base + self.amplitude * math.sin(tempo * 0.6 + self.fase)
        canvas.coords(self.id,
                      x - self.raio, self.y - self.raio,
                      x + self.raio, self.y + self.raio)


# --------------------------------------------------------------------- aplicação
class ArvoreDeNatal:
    def __init__(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)             # sem borda/título
        self.root.attributes("-topmost", SEMPRE_NO_TOPO)
        self.root.config(bg=COR_TRANSPARENTE)
        self._limites = limites_virtuais(self.root)
        self._posicionar()

        self.canvas = tk.Canvas(
            self.root, width=LARGURA, height=ALTURA,
            bg=COR_TRANSPARENTE, highlightthickness=0, bd=0,
            cursor="fleur",
        )
        self.canvas.pack(fill="both", expand=True)

        # No Windows, -transparentcolor torna exatamente aquela cor invisível.
        # Em outros sistemas, usa-se uma aproximação com opacidade global.
        try:
            self.root.attributes("-transparentcolor", COR_TRANSPARENTE)
        except tk.TclError:
            self.root.attributes("-alpha", 0.9)

        # Logo embutida em base64: não depende de arquivos extraídos no TEMP.
        self.logo = self._carregar_logo()
        if self.logo is not None:
            try:
                self.root.iconphoto(True, self.logo)
            except tk.TclError:
                pass

        self.luzes = []
        self.flocos = []
        self.tempo = 0.0
        self._arraste = None
        self.mostrar_contagem = configuracao.preferencia("mostrar_contagem", True)
        self.id_contagem = None
        self.contagem_atual = None
        self._ultimo_segundo = -1
        self._dialogo_aberto = False
        self._verificando = False
        self._proxima_verificacao = time.monotonic()
        self._info_atualizacao = None
        self.aviso_atualizacao = False
        self._ultimo_pisca = -1
        self._desenhar()
        self._vincular_eventos()
        self.root.after(INTERVALO_MS, self._animar)
        self.root.after(INTERVALO_VERIFICACAO_MS,
                        self._verificar_periodicamente)

    @staticmethod
    def _carregar_logo():
        """Carrega o logo embutido; None se o Tk não suportar o formato."""
        try:
            return tk.PhotoImage(data=recursos.LOGO_40)
        except tk.TclError:
            return None

    # ------------------------------------------------------------ posição/salvar
    def _limitar_posicao(self, x, y):
        """Mantém a janela dentro da área virtual (todos os monitores)."""
        esq, topo, direita, baixo = self._limites
        x = max(esq, min(direita - LARGURA, x))
        y = max(topo, min(baixo - ALTURA, y))
        return x, y

    def _posicionar(self):
        """Restaura a última posição ou usa o canto inferior direito."""
        _, _, direita, baixo = self._limites
        x, y = self._limitar_posicao(
            direita - LARGURA - MARGEM_DIREITA,
            baixo - ALTURA - MARGEM_INFERIOR,
        )
        salvo = self._carregar_posicao()
        if salvo is not None:
            x, y = salvo
        self.root.geometry("{}x{}+{}+{}".format(LARGURA, ALTURA, x, y))

    def _carregar_posicao(self):
        try:
            with open(caminho_posicao(), encoding="utf-8") as arquivo:
                dados = json.load(arquivo)
            x, y = int(dados["x"]), int(dados["y"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return self._limitar_posicao(x, y)

    def _salvar_posicao(self):
        try:
            with open(caminho_posicao(), "w", encoding="utf-8") as arquivo:
                json.dump({"x": self.root.winfo_x(), "y": self.root.winfo_y()},
                          arquivo)
        except OSError:
            pass

    # --------------------------------------------------------------- desenho
    def _desenhar(self):
        # A ordem importa: neve atrás, controles e luzes na frente de tudo.
        self._desenhar_neve()
        self._desenhar_base()
        self._desenhar_arvore()
        self._desenhar_presentes()
        self._desenhar_logo()
        self._desenhar_luzes()
        self._desenhar_controles()
        self._desenhar_contagem()

    def _desenhar_contagem(self):
        """Rótulo legível: faixa escura atrás + texto branco em cima."""
        self.id_fundo_contagem = self.canvas.create_rectangle(
            CX - 58, 183, CX + 58, 205,
            fill="#0A1F33", outline=AZUL_GUIMEPA, width=1,
            tags="contagem_arvore",
        )
        self.id_contagem = self.canvas.create_text(
            CX, 194, text="", font=splash.escolher_fonte(10),
            fill=BRANCO, tags="contagem_arvore",
        )
        self._atualizar_contagem()
        if not self.mostrar_contagem:
            self.canvas.itemconfig("contagem_arvore", state="hidden")

    def _atualizar_contagem(self):
        if self.id_contagem is None:
            return
        texto = splash.formatar_contagem(futura=True)
        if texto != self.contagem_atual:
            self.canvas.itemconfig(self.id_contagem, text=texto)
            self.contagem_atual = texto

    def _desenhar_neve(self):
        for _ in range(QUANTIDADE_FLOCOS):
            self.flocos.append(Floco(self.canvas))

    def _desenhar_base(self):
        # Sombra no "chão", tronco curto e vaso azul Guimepa com borda clara.
        self.canvas.create_oval(50, 158, 90, 170, fill=SOMBRA, outline=SOMBRA)
        self.canvas.create_rectangle(
            CX - 4, 130, CX + 4, 146, fill=VASO, outline=VASO,
        )
        self.canvas.create_polygon(
            60, 142, 80, 142, 77, 157, 63, 157,
            fill=VASO, outline=VASO_CONTORNO,
        )
        self.canvas.create_rectangle(
            57, 139, 83, 145, fill=VASO_BORDA, outline=VASO_CONTORNO,
        )

    def _desenhar_arvore(self):
        # Camadas de baixo para cima; as menores ficam na frente.
        camadas = ((88, 140, 41), (62, 108, 29), (36, 74, 19))
        for indice, (topo, base, meia) in enumerate(camadas):
            claro, escuro = VERDES[indice]

            # Contorno escuro primeiro; as duas metades são inseridas 1 px
            # para dentro, deixando uma borda fina e uniforme.
            self.canvas.create_polygon(
                CX, topo, CX - meia, base, CX + meia, base,
                fill=CONTORNO_ARVORE, outline=CONTORNO_ARVORE,
            )
            self.canvas.create_polygon(
                CX, topo, CX - meia + 1, base - 1, CX, base - 1,
                fill=claro, outline="",
            )
            self.canvas.create_polygon(
                CX, topo, CX, base - 1, CX + meia - 1, base - 1,
                fill=escuro, outline="",
            )

    def _presente(self, x1, y1, x2, y2, cor, contorno, fita):
        """Caixinha com fita em cruz e um laço simples."""
        self.canvas.create_rectangle(x1, y1, x2, y2, fill=cor, outline=contorno)
        meio_x = (x1 + x2) // 2
        meio_y = (y1 + y2) // 2
        self.canvas.create_rectangle(
            meio_x - 2, y1, meio_x + 2, y2, fill=fita, outline="",
        )
        self.canvas.create_rectangle(
            x1, meio_y - 1, x2, meio_y + 2, fill=fita, outline="",
        )
        self.canvas.create_oval(
            meio_x - 6, y1 - 4, meio_x, y1 + 2, fill=fita, outline="",
        )
        self.canvas.create_oval(
            meio_x, y1 - 4, meio_x + 6, y1 + 2, fill=fita, outline="",
        )

    def _desenhar_presentes(self):
        self._presente(34, 158, 56, 174, VERMELHO, "#8E0000", BRANCO)
        self._presente(84, 160, 104, 174, DOURADO, "#A66A00", AZUL_ESCURO)

    def _desenhar_logo(self):
        # Halo azul e raios diagonais atrás do logo, que fica no lugar da estrela.
        self.halo_logo = self.canvas.create_oval(
            CX - 24, CY_LOGO - 24, CX + 24, CY_LOGO + 24,
            fill=AZUL_GUIMEPA, outline=AZUL_GUIMEPA,
        )
        self.raios = []
        for i in range(4):
            angulo = -math.pi / 4 + i * math.pi / 2
            self.raios.append(self.canvas.create_line(
                CX + 21 * math.cos(angulo), CY_LOGO + 21 * math.sin(angulo),
                CX + 26 * math.cos(angulo), CY_LOGO + 26 * math.sin(angulo),
                fill=AZUL_CLARO, width=2,
            ))
        if self.logo is not None:
            self.canvas.create_image(CX, CY_LOGO, image=self.logo)
        else:
            # Fallback vetorial, para a árvore nunca ficar sem a marca.
            self.canvas.create_oval(
                CX - 18, CY_LOGO - 18, CX + 18, CY_LOGO + 18,
                fill=AZUL_GUIMEPA, outline=AZUL_CLARO,
            )
            self.canvas.create_text(
                CX, CY_LOGO, text="GUIMEPA",
                font=splash.escolher_fonte(7), fill=BRANCO,
            )

    def _desenhar_luzes(self):
        for indice, (x, y) in enumerate(POSICOES_LUZES):
            cor = PALETA_LUZES[indice % len(PALETA_LUZES)]
            luz = Luz(x, y, cor)
            # Halo primeiro: fica atrás do núcleo brilhante.
            luz.id_halo = self.canvas.create_oval(
                x - 4, y - 4, x + 4, y + 4, fill=cor, outline=cor,
            )
            luz.id_nucleo = self.canvas.create_oval(
                x - 2, y - 2, x + 2, y + 2, fill=cor, outline=cor,
            )
            self.luzes.append(luz)

    def _desenhar_controles(self):
        """Fechar no topo e engrenagem com aviso logo abaixo, à direita."""
        # Fechar: círculo vermelho com um × branco.
        self.canvas.create_oval(
            121, 5, 135, 19, fill="#C62828", outline="#7F0000",
            tags=("fechar_btn", "controle"),
        )
        self.canvas.create_line(
            125, 9, 131, 15, fill=BRANCO, width=2,
            tags=("fechar_btn", "controle"),
        )
        self.canvas.create_line(
            131, 9, 125, 15, fill=BRANCO, width=2,
            tags=("fechar_btn", "controle"),
        )

        # Configuração: engrenagem de 8 dentes, abaixo do botão de fechar.
        gx, gy = 128, 32
        for i in range(8):
            angulo = i * math.pi / 4
            self.canvas.create_line(
                gx + 6 * math.cos(angulo), gy + 6 * math.sin(angulo),
                gx + 9 * math.cos(angulo), gy + 9 * math.sin(angulo),
                fill=AZUL_ESCURO, width=2,
                tags=("config_btn", "controle"),
            )
        self.canvas.create_oval(
            gx - 7, gy - 7, gx + 7, gy + 7,
            fill=AZUL_GUIMEPA, outline=AZUL_ESCURO, width=1,
            tags=("config_btn", "controle"),
        )
        self.canvas.create_oval(
            gx - 3, gy - 3, gx + 3, gy + 3,
            fill=AZUL_ESCURO, outline="",
            tags=("config_btn", "controle"),
        )

        # Aviso piscando de atualização disponível.
        self.id_badge = self.canvas.create_oval(
            112, 22, 120, 30, fill="#FF3D00", outline=BRANCO, width=1,
            state="hidden", tags=("badge_update", "controle"),
        )

        self.canvas.tag_bind("fechar_btn", "<Button-1>", self.fechar)
        self.canvas.tag_bind("config_btn", "<Button-1>", self._abrir_config)
        self.canvas.tag_bind("badge_update", "<Button-1>", self._abrir_config)
        self.canvas.tag_bind(
            "controle", "<Enter>",
            lambda _e: self.canvas.config(cursor="hand2"),
        )
        self.canvas.tag_bind(
            "controle", "<Leave>",
            lambda _e: self.canvas.config(cursor="fleur"),
        )

    # ------------------------------------------------------ eventos e arraste
    def _vincular_eventos(self):
        self.root.bind("<Escape>", self.fechar)
        self.root.bind("<Button-3>", self.fechar)              # botão direito
        self.root.bind("<Control-Button-1>", self.fechar)      # alternativa macOS
        self.root.protocol("WM_DELETE_WINDOW", self.fechar)
        self.root.bind("<ButtonPress-1>", self._iniciar_arraste)
        self.root.bind("<B1-Motion>", self._arrastar)
        self.root.bind("<ButtonRelease-1>", self._soltar_arraste)

    def _item_controle(self):
        """True se o ponteiro está sobre um dos botões (não inicia arraste)."""
        atual = self.canvas.find_withtag("current")
        return bool(atual) and "controle" in self.canvas.gettags(atual[0])

    def _iniciar_arraste(self, evento):
        if self._item_controle():
            return
        self._arraste = (evento.x_root - self.root.winfo_x(),
                         evento.y_root - self.root.winfo_y())

    def _arrastar(self, evento):
        if self._arraste is None:
            return
        dx, dy = self._arraste
        # x_root/y_root são coordenadas da área virtual: podem ser negativas
        # quando o monitor fica à esquerda/acima do principal.
        x, y = self._limitar_posicao(evento.x_root - dx, evento.y_root - dy)
        self.root.geometry("{}x{}+{}+{}".format(LARGURA, ALTURA, x, y))

    def _soltar_arraste(self, _evento=None):
        if self._arraste is not None:
            self._arraste = None
            self._salvar_posicao()

    # ------------------------------------------------------------ configuração
    def _abrir_config(self, _evento=None):
        """Menu popup com autostart, checagem manual e fechar."""
        menu = tk.Menu(self.root, tearoff=0)
        self._menu_config = menu  # mantém referência enquanto o menu está aberto
        self._var_autostart = tk.BooleanVar(value=configuracao.ativo())
        self._var_contagem = tk.BooleanVar(value=self.mostrar_contagem)
        self._var_auto_update = tk.BooleanVar(value=configuracao.preferencia(
            "desativar_atualizacao_automatica", False))
        if self._info_atualizacao is not None:
            menu.add_command(
                label="Atualização disponível v{}".format(
                    self._info_atualizacao.get("versao", "?")),
                command=lambda: self._oferecer_atualizacao(
                    self._info_atualizacao, ignorar_pausa=True),
            )
            menu.add_separator()
        menu.add_checkbutton(
            label="Iniciar com o Windows", variable=self._var_autostart,
            command=lambda: self._definir_autostart(self._var_autostart.get()),
        )
        menu.add_checkbutton(
            label="Mostrar contagem abaixo da árvore",
            variable=self._var_contagem,
            command=lambda: self._definir_contagem(self._var_contagem.get()),
        )
        menu.add_checkbutton(
            label="Desativar atualização automática",
            variable=self._var_auto_update,
            command=lambda: self._definir_atualizacao_automatica(
                self._var_auto_update.get()),
        )
        menu.add_command(
            label="Verificar atualizações agora", command=self._verificar_agora,
        )
        menu.add_separator()
        menu.add_command(label="Fechar", command=self.fechar)
        try:
            menu.tk_popup(self.root.winfo_pointerx(),
                          self.root.winfo_pointery())
        finally:
            menu.grab_release()

    def _definir_autostart(self, ligado):
        ok = configuracao.ativar() if ligado else configuracao.desativar()
        if ok:
            configuracao.definir_preferencia("autostart", ligado)
        else:
            messagebox.showerror(
                "Configuração",
                "Não foi possível alterar a inicialização automática.",
                parent=self.root,
            )

    def _definir_contagem(self, ligado):
        self.mostrar_contagem = ligado
        configuracao.definir_preferencia("mostrar_contagem", ligado)
        estado = "normal" if ligado else "hidden"
        self.canvas.itemconfig("contagem_arvore", state=estado)

    # ------------------------------------------------- atualização periódica
    def _verificar_periodicamente(self):
        """Reagenda a checagem e consulta o GitHub sem bloquear a animação."""
        self.root.after(INTERVALO_VERIFICACAO_MS,
                        self._verificar_periodicamente)
        if self._dialogo_aberto or self._verificando or \
                time.monotonic() < self._proxima_verificacao:
            return
        self._verificando = True
        threading.Thread(target=self._checar_em_secundario,
                         daemon=True).start()

    def _checar_em_secundario(self):
        try:
            info = atualizador.verificar_atualizacao()
        except Exception:
            info = None
        finally:
            self._verificando = False
        if not info:
            return

        self.root.after(0, lambda: self._sinalizar_atualizacao(info))
        if not atualizacao_automatica():
            return  # modo manual: só acende o aviso e espera o usuário

        if atualizador.aplicar_atualizacao(info):
            self.root.after(1500, self.fechar)
        else:
            self.root.after(
                0, lambda: avisar_falha_atualizacao(info, self.root))

    def _definir_atualizacao_automatica(self, desativar):
        configuracao.definir_preferencia(
            "desativar_atualizacao_automatica", desativar)

    def _sinalizar_atualizacao(self, info):
        """Acende o emblema piscante; o diálogo só abre se o usuário clicar."""
        self._info_atualizacao = info
        self.aviso_atualizacao = True
        try:
            self.canvas.itemconfig(self.id_badge, state="normal")
        except tk.TclError:
            pass

    def _limpar_aviso(self):
        self.aviso_atualizacao = False
        self._info_atualizacao = None
        try:
            self.canvas.itemconfig(self.id_badge, state="hidden")
        except tk.TclError:
            pass

    def _oferecer_atualizacao(self, info, ignorar_pausa=False):
        if self._dialogo_aberto:
            return
        if not ignorar_pausa and time.monotonic() < self._proxima_verificacao:
            return
        self._dialogo_aberto = True
        try:
            if not atualizador.confirmar_atualizacao(info, parent=self.root):
                self._proxima_verificacao = (
                    time.monotonic() + PAUSA_APOS_RECUSA_S
                )
                return
            if atualizador.aplicar_atualizacao(info):
                self.fechar()
            else:
                atualizador.avisar_erro(
                    "Não foi possível baixar a versão {}.\n\n{}".format(
                        info.get("versao", "?"),
                        atualizador.ULTIMO_ERRO or "Erro desconhecido.",
                    ),
                    versao=info.get("versao"), parent=self.root,
                )
        finally:
            self._dialogo_aberto = False
            self._limpar_aviso()

    def _verificar_agora(self):
        try:
            info = atualizador.verificar_atualizacao()
            if info is None:
                messagebox.showinfo(
                    "Atualizações", "Você já está na versão mais recente.",
                    parent=self.root,
                )
            else:
                self._oferecer_atualizacao(info, ignorar_pausa=True)
        except Exception:
            messagebox.showerror(
                "Atualizações", "Não foi possível verificar atualizações.",
                parent=self.root,
            )

    def fechar(self, _evento=None):
        self._salvar_posicao()
        self.root.destroy()

    # -------------------------------------------------------------- animação
    def _animar(self):
        dt = INTERVALO_MS / 1000.0
        self.tempo += dt

        for floco in self.flocos:
            floco.atualizar(dt, self.tempo, self.canvas)
        for luz in self.luzes:
            luz.atualizar(self.tempo, self.canvas)
        self._animar_logo()

        segundo = int(self.tempo)
        if segundo != self._ultimo_segundo:
            self._ultimo_segundo = segundo
            self._atualizar_contagem()
            if self.aviso_atualizacao:
                cor = "#FF3D00" if segundo % 2 == 0 else "#FFCA28"
                self.canvas.itemconfig(self.id_badge, fill=cor)

        self.root.after(INTERVALO_MS, self._animar)

    def _animar_logo(self):
        # Duas ondas lentas combinadas: pulsação natural, sem "piscar duro".
        t = self.tempo
        brilho = limitar(0.55 + 0.25 * math.sin(t * 0.9)
                         + 0.20 * math.sin(t * 0.37 + 1.1))
        passo = nivel(brilho)

        halo = cor_misturada("#1E7FBC", AZUL_CLARO, passo)
        raio = cor_misturada(AZUL_GUIMEPA, BRANCO, passo)
        raio_tamanho = round(24 + 1.5 * brilho, 1)

        self.canvas.itemconfig(self.halo_logo, fill=halo, outline=halo)
        self.canvas.coords(
            self.halo_logo,
            CX - raio_tamanho, CY_LOGO - raio_tamanho,
            CX + raio_tamanho, CY_LOGO + raio_tamanho,
        )
        for item in self.raios:
            self.canvas.itemconfig(item, fill=raio,
                                   width=1 if brilho < 0.45 else 2)


if __name__ == "__main__":
    # No autostart, deixa o Windows terminar de carregar antes de aparecer.
    esperar_inicializacao(sys.argv)

    # Primeira execução: liga o autostart, a menos que o usuário o tenha
    # desativado explicitamente numa execução anterior.
    configuracao.garantir_autostart_inicial()
    if getattr(sys, "frozen", False):
        # Depois de uma atualização o exe pode estar numa pasta nova.
        configuracao.sincronizar_autostart()

    # Atualização: automática por padrão; só pergunta se o usuário desativou.
    # NATAL_SEM_UPDATE=1 permite pular a checagem (útil em testes/offline).
    if os.environ.get("NATAL_SEM_UPDATE") != "1":
        try:
            info = atualizador.verificar_atualizacao()
            if info:
                if atualizacao_automatica() or \
                        atualizador.confirmar_atualizacao(info):
                    if atualizador.aplicar_atualizacao(info):
                        sys.exit(0)
                    avisar_falha_atualizacao(info)
        except Exception:
            pass  # sem rede não impede o uso

    # Splash só quando a mensagem mudou desde a última vez exibida.
    try:
        SplashNatal = splash.SplashNatal
    except AttributeError:
        SplashNatal = None
    if SplashNatal is not None and deve_mostrar_splash(
            configuracao.preferencia("ultima_mensagem_hash")):
        SplashNatal().root.mainloop()
        configuracao.definir_preferencia(
            "ultima_mensagem_hash", mensagem.MENSAGEM_HASH)
    ArvoreDeNatal().root.mainloop()
