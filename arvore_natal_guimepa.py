"""
Árvore de Natal animada em tkinter — edição Guimepa (versão leve).

    • Janela redimensionável (75% a 150%), sem borda e sempre no topo
    • Fundo transparente e arraste para qualquer monitor (posição lembrada)
    • Botões × (fechar) e engrenagem (configurações), à direita
    • Menu: tamanho, autostart, contagem, efeitos e atualizações
    • Sprites natalinos temporários passando atrás da árvore
    • Verificação e atualização automática a cada 20 minutos
    • Árvore colorida, logo Guimepa pulsante, neve e contagem regressiva
    • Fecha também com ESC ou botão direito do mouse

Para rodar:
    python arvore_natal_guimepa.py
"""

import json
import math
import os
import random
import sys
import tempfile
import threading
import time
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from tkinter import messagebox

import arvore_layout
import atualizador
import build_info
import configuracao
import efeitos
import mensagem
import personagens_widget
import recursos
import splash_natal as splash

# ------------------------------------------------------------------ configuração
LARGURA_BASE = 140
ALTURA_BASE = 235  # espaço para os presentes e a contagem abaixo da árvore
ESCALAS = (0.75, 1.0, 1.25, 1.5)
INTERVALO_EFEITO_MIN_S = 45
INTERVALO_EFEITO_MAX_S = 90
MAX_EFEITOS = 2
MARGEM_DIREITA = 16
MARGEM_INFERIOR = 56  # deixa a árvore acima da barra de tarefas do Windows
INTERVALO_MS = 100    # 10 fps: suave e bem leve
INTERVALO_VERIFICACAO_MS = 20 * 60 * 1000  # update a cada 20 minutos
PAUSA_APOS_RECUSA_S = 3600  # "Agora não" silencia por 1 hora
QUANTIDADE_FLOCOS = 12  # mais neve, ainda barato para o Tk
SEMPRE_NO_TOPO = True  # sempre na frente de tudo

# Cor-chave da transparência: nunca pode ser usada nos desenhos.
COR_TRANSPARENTE = "#010203"

def dimensoes(escala):
    """Dimensões da janela para um fator de escala."""
    return round(LARGURA_BASE * escala), round(ALTURA_BASE * escala)


CHAVES_ARVORE = {0.75: "75", 1.0: "100", 1.25: "125", 1.5: "150"}
LOGO_CONFIG_BASE = (116, 64)  # faixa livre abaixo da engrenagem


def dados_arvore(escala):
    """Base64 do asset pixel art na escala escolhida."""
    return getattr(recursos, "ARVORE_{}".format(CHAVES_ARVORE[escala]))


def pontos_estrela(cx, cy, externo, interno, pontas=5):
    """Vértices de uma estrela de N pontas como lista plana x,y."""
    pontos = []
    for i in range(pontas * 2):
        angulo = -math.pi / 2 + i * math.pi / pontas
        raio = externo if i % 2 == 0 else interno
        pontos.extend((cx + raio * math.cos(angulo),
                       cy + raio * math.sin(angulo)))
    return pontos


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

# Luzes quentes de guirlanda, com o azul Guimepa entre elas.
PALETA_LUZES = (
    "#FFCA28", "#E53935", AZUL_GUIMEPA,
    "#66BB6A", "#FF7043", "#FFD54F",
)
PADROES_LUZES = ("suave", "alternado", "onda", "corrido", "aleatorio")
VELOCIDADES_LUZES = {"lenta": 0.5, "normal": 1.2, "rapida": 2.2}
INTENSIDADES_LUZES = {"fraca": 0.75, "normal": 1.0, "forte": 1.35}
PALETAS_LUZES = {
    "natalina": PALETA_LUZES,
    "guimepa": (AZUL_GUIMEPA, BRANCO, AZUL_CLARO, "#29A0DC", "#E8F7FF"),
    "multicolorida": (
        "#FF4081", "#FFCA28", "#4BBDF3", "#66BB6A", "#FF7043", "#7E57C2"),
}

# Posições ao longo das três guirlandas.
POSICOES_LUZES = (
    (50, 70), (60, 70), (70, 70), (80, 70), (90, 70),
    (42, 100), (56, 100), (70, 100), (84, 100), (98, 100),
    (34, 130), (52, 130), (70, 130), (88, 130), (106, 130),
)
GUIRLANDAS = (
    ((50, 70), (60, 70), (70, 70), (80, 70), (90, 70)),
    ((42, 100), (56, 100), (70, 100), (84, 100), (98, 100)),
    ((34, 130), (52, 130), (70, 130), (88, 130), (106, 130)),
)

ARQUIVO_LOGO = "guimepa-logo-40.png"  # PNG 720px reduzido com anti-aliasing
ARQUIVO_ICO = "guimepa.ico"
ARQUIVO_POSICAO = "posicao.json"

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


def deve_mostrar_splash(hash_salvo, chave=None):
    """Só mostra a introdução quando a mensagem ou o modo mudou."""
    return hash_salvo != (chave if chave is not None
                          else mensagem.MENSAGEM_HASH)


def chave_splash(agora=None):
    """Identidade da splash exibida: hash da mensagem + modo."""
    modo = "natal" if splash.modo_natal_ativo(agora) else "contagem"
    return "{}:{}".format(mensagem.MENSAGEM_HASH, modo)


def atualizacao_automatica():
    """Padrão é ligada; o usuário pode desativar no menu."""
    return not configuracao.preferencia(
        "desativar_atualizacao_automatica", False)


def modo_debug():
    """True apenas na build de debug ou quando o launcher debug é usado."""
    return build_info.DEBUG or os.environ.get("NATAL_DEBUG") == "1"


def posicao_monitor(indice):
    """Canto de um monitor em coordenadas virtuais (para o menu debug)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class RECT(ctypes.Structure):
                _fields_ = [
                    ("left", wintypes.LONG), ("top", wintypes.LONG),
                    ("right", wintypes.LONG), ("bottom", wintypes.LONG),
                ]

            encontrados = []
            Callback = ctypes.WINFUNCTYPE(
                wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                ctypes.POINTER(RECT), wintypes.LPARAM)

            def coletar(_hmon, _hdc, rect, _dado):
                encontrados.append(
                    (rect.contents.left, rect.contents.top))
                return True

            ctypes.windll.user32.EnumDisplayMonitors(
                None, None, Callback(coletar), 0)
            if 0 <= indice < len(encontrados):
                esq, topo = encontrados[indice]
                return "{},{}".format(esq + 16, topo + 16)
        except Exception:
            pass
    return "16,16"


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

    def __init__(self, x, y, cor, escala=1.0, indice=0,
                 padrao="suave", fator_velocidade=1.0, intensidade=1.0):
        self.x, self.y = x, y
        self.escala = escala
        self.indice = indice
        self.padrao = padrao
        self.fator_velocidade = fator_velocidade
        self.intensidade = intensidade
        self.rgb = hex_para_rgb(cor)
        self.fase = random.uniform(0, 2 * math.pi)
        self.velocidade = random.uniform(0.6, 1.2)   # onda bem calma
        self.alvo = random.uniform(0.35, 0.95)
        self.atual = self.alvo
        self.id_halo = None
        self.id_nucleo = None

    def atualizar(self, tempo, canvas):
        if self.padrao == "aleatorio":
            if random.random() < 0.03 * self.fator_velocidade:
                self.alvo = random.uniform(0.15, 1.0)
            self.atual += (self.alvo - self.atual) * min(
                0.9, 0.08 * self.fator_velocidade)
            brilho = limitar(self.atual)
        elif self.padrao == "alternado":
            ligado = (int(tempo * 3 * self.fator_velocidade) + self.indice) % 2
            alvo = 1.0 if ligado == 0 else 0.18
            self.atual += (alvo - self.atual) * min(
                0.9, 0.22 * self.fator_velocidade)
            brilho = limitar(self.atual)
        elif self.padrao == "onda":
            deslocamento = self.x * 0.08 + self.fase * 0.15
            brilho = limitar(0.6 + 0.4 * math.sin(
                tempo * 3 * self.fator_velocidade + deslocamento))
        elif self.padrao == "corrido":
            passo = int(tempo * 6 * self.fator_velocidade) % 12
            alvo = 1.0 if passo == (self.indice % 12) else 0.18
            self.atual += (alvo - self.atual) * min(
                0.9, 0.3 * self.fator_velocidade)
            brilho = limitar(self.atual)
        else:
            self.alvo = 0.9
            self.atual += (self.alvo - self.atual) * 0.05
            ritmo = tempo * self.velocidade * self.fator_velocidade + self.fase
            onda = 0.5 + 0.5 * math.sin(ritmo)
            respiro = 0.5 + 0.5 * math.sin(ritmo * 0.37 + 1.1)
            brilho = limitar(0.55 * onda + 0.25 * respiro + 0.20 * self.atual)

        brilho = limitar(brilho * self.intensidade)
        # O núcleo nunca apaga totalmente; o halo acompanha com intensidade menor.
        cor_nucleo = cor_com_brilho(self.rgb, nivel(0.55 + 0.45 * brilho))
        cor_halo = cor_com_brilho(self.rgb, nivel(0.25 + 0.50 * brilho))
        raio_nucleo = (1.6 + 0.9 * brilho) * self.escala
        raio_halo = (3.6 + 1.6 * brilho) * self.escala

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

    def __init__(self, canvas, largura, altura, escala=1.0):
        self.largura = largura
        self.altura = altura
        self.escala = escala
        self.x_base = random.uniform(8 * escala, largura - 8 * escala)
        self.y = random.uniform(0, altura)
        self.velocidade = random.uniform(3, 9) * escala  # pixels por segundo
        self.amplitude = random.uniform(1.5, 5.5) * escala
        self.fase = random.uniform(0, 2 * math.pi)
        self.raio = random.uniform(0.9, 2.0) * escala
        self.cor = misturar("#90A7AE", "#FFFFFF", random.uniform(0.35, 1.0))
        self.id = canvas.create_oval(0, 0, 1, 1, fill=self.cor, outline=self.cor)

    def atualizar(self, dt, tempo, canvas):
        self.y += self.velocidade * dt
        if self.y > self.altura + 3:
            self.y = -3
            self.x_base = random.uniform(8 * self.escala,
                                         self.largura - 8 * self.escala)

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

        self.escala = configuracao.preferencia("escala", 1.0)
        try:
            escala_debug = float(os.environ.get("NATAL_DEBUG_ESCALA", ""))
        except ValueError:
            escala_debug = None
        if escala_debug in ESCALAS:
            self.escala = escala_debug
        elif self.escala not in ESCALAS:
            self.escala = 1.0
        self._posicao_debug = None
        try:
            pos = os.environ.get("NATAL_DEBUG_POSICAO", "")
            if pos:
                self._posicao_debug = tuple(int(v) for v in pos.split(","))
        except ValueError:
            self._posicao_debug = None
        try:
            fps = float(os.environ.get("NATAL_DEBUG_FPS", ""))
            self.intervalo_ms = max(20, round(1000 / fps))
        except (ValueError, ZeroDivisionError):
            self.intervalo_ms = INTERVALO_MS
        self.largura, self.altura = dimensoes(self.escala)
        self.cx = self.largura / 2
        self.logo_x = self.px(LOGO_CONFIG_BASE[0])
        self.cy_logo = self.px(LOGO_CONFIG_BASE[1])
        self._posicionar()

        self.canvas = tk.Canvas(
            self.root, width=self.largura, height=self.altura,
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
        self.imagem_arvore = tk.PhotoImage(data=dados_arvore(self.escala))
        self.logo = self._carregar_logo()
        self.logo_pequeno = tk.PhotoImage(data=recursos.LOGO_40)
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
        self.efeitos = []
        self._hud = None
        self._indice_ciclo = 0
        self.mostrar_personagens = configuracao.preferencia(
            "mostrar_personagens", True)
        self.personagens = personagens_widget.AgendadorPersonagens(
            self.canvas, self.largura, self.altura, self.px, self.escala)
        self.personagens.habilitado = self.mostrar_personagens
        self.mostrar_efeitos = configuracao.preferencia(
            "animacoes_tematicas", True)
        self._proximo_efeito = time.monotonic() + random.uniform(
            INTERVALO_EFEITO_MIN_S, INTERVALO_EFEITO_MAX_S)
        if os.environ.get("NATAL_DEBUG_EFEITO", "").strip().lower() in (
                "ciclo", "todos"):
            self._proximo_efeito = time.monotonic()
        if modo_debug():
            try:
                import gerenciador_personagens as gerenciador
                self._log_debug("personagens assets: {}".format(
                    gerenciador.ASSETS))
            except Exception as exc:
                self._log_debug("erro personagens: {}".format(exc))
        self._desenhar()
        self._forcar_efeito_debug()
        if modo_debug():
            self._iniciar_comandos_remotos()
        self._vincular_eventos()
        self._id_animar = self.root.after(self.intervalo_ms, self._animar)
        self._id_verificar = self.root.after(
            INTERVALO_VERIFICACAO_MS, self._verificar_periodicamente)

    @staticmethod
    def _carregar_logo():
        """Carrega o logo embutido; None se o Tk não suportar o formato."""
        try:
            return tk.PhotoImage(data=recursos.LOGO_40)
        except tk.TclError:
            return None

    def px(self, valor):
        """Converte uma medida base para a escala atual."""
        return round(valor * self.escala)

    def fonte(self, tamanho):
        """Fonte proporcional à escala atual."""
        return splash.escolher_fonte(max(6, round(tamanho * self.escala)))

    # ------------------------------------------------------------ posição/salvar
    def _limitar_posicao(self, x, y):
        """Mantém a janela dentro da área virtual (todos os monitores)."""
        esq, topo, direita, baixo = self._limites
        x = max(esq, min(direita - self.largura, x))
        y = max(topo, min(baixo - self.altura, y))
        return x, y

    def _posicionar(self):
        """Restaura a última posição ou usa o canto inferior direito."""
        _, _, direita, baixo = self._limites
        x, y = self._limitar_posicao(
            direita - self.largura - MARGEM_DIREITA,
            baixo - self.altura - MARGEM_INFERIOR,
        )
        salvo = self._carregar_posicao()
        if salvo is not None:
            x, y = salvo
        if self._posicao_debug is not None:
            x, y = self._limitar_posicao(*self._posicao_debug)
        self.root.geometry("{}x{}+{}+{}".format(
            self.largura, self.altura, x, y))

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
        self._desenhar_arte()
        self._desenhar_luzes()
        self._desenhar_controles()
        self._desenhar_contagem()

    def _desenhar_arte(self):
        """Árvore pixel art com o logo Guimepa abaixo da engrenagem."""
        p = self.px
        self.id_arte = self.canvas.create_image(
            0, 0, image=self.imagem_arvore, anchor="nw", tags="arte")
        self.raios = []
        self.canvas.create_oval(
            self.logo_x - p(23), self.cy_logo - p(23),
            self.logo_x + p(23), self.cy_logo + p(23),
            fill="#0A1F33", outline="#061827", width=max(1, p(1)),
        )
        self.halo_logo = self.canvas.create_oval(
            self.logo_x - p(20), self.cy_logo - p(20),
            self.logo_x + p(20), self.cy_logo + p(20),
            fill=AZUL_GUIMEPA, outline=AZUL_CLARO, width=max(1, p(1)),
        )
        if self.logo_pequeno is not None:
            self.canvas.create_image(
                self.logo_x, self.cy_logo, image=self.logo_pequeno)
        else:
            self.canvas.create_text(
                self.logo_x, self.cy_logo, text="G",
                font=self.fonte(6), fill=BRANCO,
            )

    def _desenhar_contagem(self):
        """Rótulo legível: faixa escura atrás + texto branco em cima."""
        p = self.px
        metade = max(58, p(58))  # largura mínima para o texto completo
        self.id_fundo_contagem = self.canvas.create_rectangle(
            self.cx - metade, p(208), self.cx + metade, p(230),
            fill="#0A1F33", outline=AZUL_GUIMEPA, width=max(1, p(1)),
            tags="contagem_arvore",
        )
        self.id_contagem = self.canvas.create_text(
            self.cx, p(219), text="", font=self.fonte(10),
            fill=BRANCO, tags="contagem_arvore",
        )
        self._atualizar_contagem()
        if not self.mostrar_contagem:
            self.canvas.itemconfig("contagem_arvore", state="hidden")

    def _atualizar_contagem(self):
        if self.id_contagem is None:
            return
        texto = splash.texto_contagem_arvore()
        if texto != self.contagem_atual:
            self.canvas.itemconfig(self.id_contagem, text=texto)
            self.contagem_atual = texto

    def _desenhar_neve(self):
        for _ in range(QUANTIDADE_FLOCOS):
            self.flocos.append(Floco(
                self.canvas, self.largura, self.altura, self.escala))

    def _desenhar_base(self):
        # Sombra no "chão", tronco curto e vaso azul Guimepa com borda clara.
        p = self.px
        self.canvas.create_oval(
            p(50), p(158), p(90), p(170), fill=SOMBRA, outline=SOMBRA)
        self.canvas.create_rectangle(
            self.cx - p(4), p(130), self.cx + p(4), p(146),
            fill=VASO, outline=VASO,
        )
        self.canvas.create_polygon(
            p(60), p(142), p(80), p(142), p(77), p(157), p(63), p(157),
            fill=VASO, outline=VASO_CONTORNO,
        )
        self.canvas.create_rectangle(
            p(57), p(139), p(83), p(145),
            fill=VASO_BORDA, outline=VASO_CONTORNO,
        )

    def _desenhar_arvore(self):
        # Camadas em pixel art: contorno, luz/sombra e textura em fileiras.
        p = self.px
        camadas = ((88, 140, 41), (62, 108, 29), (36, 74, 19))
        for indice, (topo, base, meia) in enumerate(camadas):
            claro, escuro = VERDES[indice]

            self.canvas.create_polygon(
                self.cx, p(topo), self.cx - p(meia), p(base),
                self.cx + p(meia), p(base),
                fill=CONTORNO_ARVORE, outline=CONTORNO_ARVORE,
            )
            self.canvas.create_polygon(
                self.cx, p(topo), self.cx - p(meia) + p(1), p(base) - p(1),
                self.cx, p(base) - p(1),
                fill=claro, outline="",
            )
            self.canvas.create_polygon(
                self.cx, p(topo), self.cx, p(base) - p(1),
                self.cx + p(meia) - p(1), p(base) - p(1),
                fill=escuro, outline="",
            )

            altura_camada = base - topo
            for linha in range(4):
                y = p(topo + (linha + 1) * altura_camada / 5)
                largura = p(meia) * (y - p(topo)) / (p(base) - p(topo))
                self.canvas.create_line(
                    self.cx - largura, y, self.cx + largura, y,
                    fill=claro if linha % 2 == 0 else escuro,
                    width=max(1, p(1)),
                )
            for indice_pixel in range(6):
                fator = ((indice_pixel * 37) % 100) / 100
                largura = meia - 8
                x = self.cx + p((fator - 0.5) * 2 * largura)
                y = p(topo + 8 + ((indice_pixel * 23) % (altura_camada - 16)))
                self.canvas.create_rectangle(
                    x, y, x + p(3), y + p(3),
                    fill=claro if indice_pixel % 2 else escuro, outline="",
                )

        # Guirlandas em zigue-zague entre as camadas.
        for pontos in GUIRLANDAS:
            coordenadas = []
            for indice, (x, y) in enumerate(pontos):
                desvio = 3 if indice % 2 else -3
                coordenadas.extend((p(x), p(y + desvio)))
            self.canvas.create_line(
                *coordenadas, fill="#FFD54F", width=max(1, p(1)),
                tags="guirlanda",
            )

    def _presente(self, x1, y1, x2, y2, cor, contorno, fita):
        """Caixinha com fita em cruz e um laço simples."""
        p = self.px
        self.canvas.create_rectangle(
            x1, y1, x2, y2, fill=cor, outline=contorno, tags="presente")
        meio_x = (x1 + x2) // 2
        meio_y = (y1 + y2) // 2
        self.canvas.create_rectangle(
            meio_x - p(2), y1, meio_x + p(2), y2, fill=fita, outline="",
        )
        self.canvas.create_rectangle(
            x1, meio_y - p(1), x2, meio_y + p(2), fill=fita, outline="",
        )
        self.canvas.create_oval(
            meio_x - p(6), y1 - p(4), meio_x, y1 + p(2),
            fill=fita, outline="",
        )
        self.canvas.create_oval(
            meio_x, y1 - p(4), meio_x + p(6), y1 + p(2),
            fill=fita, outline="",
        )

    def _desenhar_presentes(self):
        p = self.px
        self._presente(p(16), p(157), p(40), p(175),
                       "#FF8F00", "#E65100", BRANCO)
        self._presente(p(46), p(160), p(68), p(175),
                       "#1976D2", "#0D47A1", AZUL_CLARO)
        self._presente(p(82), p(157), p(106), p(175),
                       VERMELHO, "#8E0000", DOURADO)

    def _desenhar_logo(self):
        # Estrela dourada atrás do logo: a estrela da árvore é sempre o logo.
        p = self.px
        self.estrela_logo = self.canvas.create_polygon(
            pontos_estrela(self.cx, self.cy_logo, p(30), p(13)),
            fill="#FFCA28", outline="#F9A825", width=max(1, p(1)),
        )
        self.halo_logo = self.canvas.create_oval(
            self.cx - p(17), self.cy_logo - p(17),
            self.cx + p(17), self.cy_logo + p(17),
            fill=AZUL_GUIMEPA, outline=AZUL_GUIMEPA,
        )
        self.raios = []
        for i in range(4):
            angulo = -math.pi / 4 + i * math.pi / 2
            self.raios.append(self.canvas.create_line(
                self.cx + p(21) * math.cos(angulo),
                self.cy_logo + p(21) * math.sin(angulo),
                self.cx + p(26) * math.cos(angulo),
                self.cy_logo + p(26) * math.sin(angulo),
                fill=AZUL_CLARO, width=max(1, p(2)),
            ))
        if self.logo is not None:
            self.canvas.create_image(self.cx, self.cy_logo, image=self.logo)
        else:
            # Fallback vetorial, para a árvore nunca ficar sem a marca.
            self.canvas.create_oval(
                self.cx - p(18), self.cy_logo - p(18),
                self.cx + p(18), self.cy_logo + p(18),
                fill=AZUL_GUIMEPA, outline=AZUL_CLARO,
            )
            self.canvas.create_text(
                self.cx, self.cy_logo, text="GUIMEPA",
                font=self.fonte(7), fill=BRANCO,
            )

    def _desenhar_luzes(self):
        p = self.px
        padrao = configuracao.preferencia("padrao_luzes", "suave")
        velocidade = configuracao.preferencia("velocidade_luzes", "normal")
        fator = VELOCIDADES_LUZES.get(velocidade, 1.0)
        intensidade_nome = configuracao.preferencia(
            "intensidade_luzes", "normal")
        intensidade = INTENSIDADES_LUZES.get(intensidade_nome, 1.0)
        nome_paleta = configuracao.preferencia("paleta_luzes", "natalina")
        paleta = PALETAS_LUZES.get(nome_paleta, PALETA_LUZES)
        for indice, (x_base, y_base) in enumerate(arvore_layout.BOLAS_BASE):
            cor = paleta[indice % len(paleta)]
            x, y = p(x_base), p(y_base)
            luz = Luz(x, y, cor, self.escala, indice, padrao, fator,
                      intensidade)
            # Halo primeiro: fica atrás do núcleo brilhante.
            luz.id_halo = self.canvas.create_oval(
                x - p(4), y - p(4), x + p(4), y + p(4),
                fill=cor, outline=cor, tags="luz",
            )
            luz.id_nucleo = self.canvas.create_oval(
                x - p(2), y - p(2), x + p(2), y + p(2),
                fill=cor, outline=cor, tags="luz",
            )
            self.luzes.append(luz)

    def _redesenhar_luzes(self):
        self.canvas.delete("luz")
        self.luzes = []
        self._desenhar_luzes()
        # As luzes são recriadas por cima no canvas: devolve os personagens
        # para a frente delas (e atrás dos botões), como na montagem inicial.
        self._reposicionar_personagens()

    def _reposicionar_personagens(self):
        """Personagens à frente das luzes e atrás dos controles."""
        personagens_widget.reposicionar_personagens(self.canvas)

    def _desenhar_controles(self):
        """Fechar no topo e engrenagem com aviso logo abaixo, à direita."""
        p = self.px
        # Fechar: círculo vermelho com um × branco.
        self.canvas.create_oval(
            p(121), p(5), p(135), p(19),
            fill="#C62828", outline="#7F0000",
            tags=("fechar_btn", "controle"),
        )
        self.canvas.create_line(
            p(125), p(9), p(131), p(15), fill=BRANCO,
            width=max(1, p(2)), tags=("fechar_btn", "controle"),
        )
        self.canvas.create_line(
            p(131), p(9), p(125), p(15), fill=BRANCO,
            width=max(1, p(2)), tags=("fechar_btn", "controle"),
        )

        # Configuração: engrenagem de 8 dentes, abaixo do botão de fechar.
        gx, gy = p(128), p(32)
        for i in range(8):
            angulo = i * math.pi / 4
            self.canvas.create_line(
                gx + p(6) * math.cos(angulo), gy + p(6) * math.sin(angulo),
                gx + p(9) * math.cos(angulo), gy + p(9) * math.sin(angulo),
                fill=AZUL_ESCURO, width=max(1, p(2)),
                tags=("config_btn", "controle"),
            )
        self.canvas.create_oval(
            gx - p(7), gy - p(7), gx + p(7), gy + p(7),
            fill=AZUL_GUIMEPA, outline=AZUL_ESCURO, width=max(1, p(1)),
            tags=("config_btn", "controle"),
        )
        self.canvas.create_oval(
            gx - p(3), gy - p(3), gx + p(3), gy + p(3),
            fill=AZUL_ESCURO, outline="",
            tags=("config_btn", "controle"),
        )

        # Aviso piscando de atualização disponível.
        self.id_badge = self.canvas.create_oval(
            p(112), p(22), p(120), p(30), fill="#FF3D00", outline=BRANCO,
            width=max(1, p(1)),
            state="normal" if self.aviso_atualizacao else "hidden",
            tags=("badge_update", "controle"),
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
        self.root.bind("<F10>", self._abrir_menu_debug)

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
        self.root.geometry("{}x{}+{}+{}".format(
            self.largura, self.altura, x, y))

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
        self._var_efeitos = tk.BooleanVar(value=self.mostrar_efeitos)
        self._var_personagens = tk.BooleanVar(value=self.mostrar_personagens)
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
        menu.add_cascade(label="Luzes", menu=self._criar_menu_luzes(menu))
        submenu = tk.Menu(menu, tearoff=0)
        self._menu_escala = submenu
        self._var_escala = tk.DoubleVar(value=self.escala)
        for texto, valor in (("75%", 0.75), ("100%", 1.0),
                             ("125%", 1.25), ("150%", 1.5)):
            submenu.add_radiobutton(
                label=texto, variable=self._var_escala, value=valor,
                command=lambda v=valor: self._aplicar_escala(v),
            )
        menu.add_cascade(label="Tamanho da árvore", menu=submenu)
        menu.add_checkbutton(
            label="Animações temáticas", variable=self._var_efeitos,
            command=lambda: self._definir_efeitos(self._var_efeitos.get()),
        )
        menu.add_checkbutton(
            label="Mostrar personagens aprovados",
            variable=self._var_personagens,
            command=lambda: self._definir_personagens(
                self._var_personagens.get()),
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
        if modo_debug():
            menu.add_cascade(label="Depurar", menu=self._criar_menu_debug(menu))
        menu.add_separator()
        menu.add_command(label="Fechar", command=self.fechar)
        try:
            menu.tk_popup(self.root.winfo_pointerx(),
                          self.root.winfo_pointery())
        finally:
            menu.grab_release()

    # ---------------------------------------------------------------- debug
    def _criar_menu_debug(self, pai):
        submenu = tk.Menu(pai, tearoff=0)
        self._menu_debug = submenu
        self._menu_debug_efeitos = tk.Menu(submenu, tearoff=0)
        for nome in ("noel", "boneco", "estrela", "bola", "ciclo"):
            self._menu_debug_efeitos.add_command(
                label=nome,
                command=lambda n=nome: self._debug_forcar_efeito(n),
            )
        submenu.add_cascade(label="Forçar efeito",
                            menu=self._menu_debug_efeitos)
        submenu.add_command(label="Forçar splash",
                            command=self._debug_forcar_splash)
        submenu.add_command(label="Forçar splash natalino",
                            command=lambda: self._debug_forcar_splash(
                                natal=True))
        submenu.add_command(label="Mostrar/ocultar HUD",
                            command=self._debug_alternar_hud)
        self._menu_debug_monitores = tk.Menu(submenu, tearoff=0)
        for indice in (0, 1):
            self._menu_debug_monitores.add_command(
                label="Monitor {}".format(indice),
                command=lambda m=indice: self._debug_monitor(m),
            )
        submenu.add_cascade(label="Reposicionar",
                            menu=self._menu_debug_monitores)
        submenu.add_command(label="Iniciar/parar log",
                            command=self._debug_alternar_log)
        submenu.add_cascade(label="Personagens",
                            menu=self._criar_menu_personagens_debug())
        submenu.add_cascade(label="Comandos remotos",
                            menu=self._criar_menu_comandos_debug())
        submenu.add_command(label="Ver estado", command=self._debug_estado)
        return submenu

    def _criar_menu_personagens_debug(self):
        submenu = tk.Menu(self._menu_debug, tearoff=0)
        self._menu_debug_personagens = submenu
        submenu.add_command(label="Sincronizar assets do bundle",
                            command=self._debug_sincronizar_assets)
        submenu.add_command(label="Preparar os 31 para teste",
                            command=self._debug_preparar_personagens)
        submenu.add_command(label="Ver cadastrados",
                            command=self._debug_listar_personagens)
        submenu.add_command(label="Abrir gerenciador",
                            command=self._debug_abrir_gerenciador)
        submenu.add_command(label="Aprovar todos",
                            command=self._debug_aprovar_personagens)
        submenu.add_command(label="Gerar animações dos aprovados",
                            command=self._debug_gerar_animacoes)
        submenu.add_command(label="Recarregar sprites aprovados",
                            command=self._debug_recarregar_personagens)
        self._menu_debug_forcar_personagem = tk.Menu(submenu, tearoff=0)
        try:
            import gerenciador_personagens as gerenciador
            cadastros = gerenciador.carregar_manifesto()
        except Exception:
            cadastros = {}
        for employee_id, dados in sorted(cadastros.items()):
            nome = dados.get("nome") or employee_id
            submenu.add_command(
                label="Forçar: {} {}".format(employee_id, nome[:22]),
                command=lambda i=employee_id: self._debug_forcar_personagem(i),
            )
        submenu.add_separator()
        submenu.add_command(
            label="Forçar aleatório",
            command=lambda: self._debug_forcar_personagem(""),
        )
        return submenu

    def _abrir_menu_debug(self, _evento=None):
        if not modo_debug():
            return
        menu = self._criar_menu_debug(self.root)
        try:
            menu.tk_popup(self.root.winfo_pointerx(),
                          self.root.winfo_pointery())
        finally:
            menu.grab_release()

    def _debug_forcar_efeito(self, nome):
        for efeito in list(self.efeitos):
            efeito.destruir()
        self.efeitos.clear()
        os.environ["NATAL_DEBUG_EFEITO"] = nome
        if nome == "ciclo":
            self._proximo_efeito = time.monotonic()
        else:
            self._iniciar_efeito(nome)

    def _debug_forcar_splash(self, natal=False):
        try:
            anterior = getattr(self, "_splash_debug", None)
            if anterior is not None:
                anterior.encerrar()
            opcoes = {"master": self.root}
            if natal:
                opcoes["modo_natal"] = True
            self._splash_debug = splash.SplashNatal(**opcoes)
            configuracao.definir_preferencia(
                "ultima_mensagem_hash", chave_splash())
        except Exception:
            pass

    def _debug_alternar_hud(self):
        if self._hud is not None:
            try:
                if self._hud.winfo_exists():
                    if self._hud.state() == "withdrawn":
                        self._hud.deiconify()
                    else:
                        self._hud.withdraw()
                    return
            except tk.TclError:
                self._hud = None
        try:
            import hud_debug
            self._hud = hud_debug.instalar(self)
        except Exception:
            pass

    def _debug_monitor(self, indice):
        try:
            x, y = (int(v) for v in posicao_monitor(indice).split(","))
            self._posicao_debug = (x, y)
            self._posicionar()
            self._salvar_posicao()
        except ValueError:
            pass

    def _debug_alternar_log(self):
        if os.environ.get("NATAL_DEBUG_LOG"):
            os.environ.pop("NATAL_DEBUG_LOG", None)
        else:
            os.environ["NATAL_DEBUG_LOG"] = str(
                Path(tempfile.gettempdir()) / "natal_guimepa_debug.log"
            )

    def _criar_menu_comandos_debug(self):
        submenu = tk.Menu(self._menu_debug, tearoff=0)
        self._menu_debug_comandos = submenu
        submenu.add_command(label="Mostrar tópico",
                            command=self._debug_mostrar_topico)
        submenu.add_separator()
        for rotulo, acao, valor in (
                ("Publicar: tema natalina", "luzes", "natalina"),
                ("Publicar: tema Guimepa", "luzes", "guimepa"),
                ("Publicar: luz corrida", "luzes", "corrido"),
                ("Publicar: mensagem", "mensagem", "Feliz Natal, equipe!"),
                ("Publicar: pausa", "pausa", "")):
            submenu.add_command(
                label=rotulo,
                command=lambda a=acao, v=valor: self._debug_publicar_comando(a, v))
        return submenu

    def _iniciar_comandos_remotos(self):
        """Escuta comandos ao vivo apenas na distribuição de debug."""
        try:
            import comandos_remotos

            def aplicar(acao, valor):
                self.root.after(0, lambda: self._aplicar_comando(acao, valor))

            threading.Thread(
                target=comandos_remotos.escutar, args=(aplicar,),
                daemon=True,
            ).start()
            self._log_debug("mqtt topico: {}".format(comandos_remotos.topico()))
        except Exception as exc:
            self._log_debug("erro mqtt: {}".format(exc))

    def _aplicar_comando(self, acao, valor):
        """Aplica uma ação remota debuggável."""
        try:
            if acao in ("tema", "luzes"):
                if valor in PALETAS_LUZES:
                    self._definir_luzes("paleta_luzes", valor)
                elif valor in PADROES_LUZES:
                    self._definir_luzes("padrao_luzes", valor)
                elif valor in VELOCIDADES_LUZES:
                    self._definir_luzes("velocidade_luzes", valor)
            elif acao == "efeito" and valor in efeitos.NOMES:
                self._debug_forcar_efeito(valor)
            elif acao == "mensagem":
                messagebox.showinfo("Comando remoto", valor, parent=self.root)
            elif acao == "personagem":
                os.environ["NATAL_DEBUG_PERSONAGEM"] = valor
                self.personagens._proxima = time.monotonic()
                self.personagens.atualizar(0)
            elif acao == "pausa":
                self._definir_efeitos(False)
                self.personagens.desativar()
            self._log_debug("comando: {}={}".format(acao, valor))
        except Exception as exc:
            self._log_debug("erro comando: {}".format(exc))

    def _debug_publicar_comando(self, acao, valor=""):
        try:
            import comandos_remotos
            comandos_remotos.publicar(acao, valor)
            self._log_debug("publicado: {}={}".format(acao, valor))
        except Exception as exc:
            messagebox.showerror("Comandos", str(exc), parent=self.root)

    def _debug_mostrar_topico(self):
        try:
            import comandos_remotos
            messagebox.showinfo(
                "Comandos remotos",
                "Tópico MQTT:\n{}".format(comandos_remotos.topico()),
                parent=self.root,
            )
        except Exception as exc:
            messagebox.showerror("Comandos", str(exc), parent=self.root)

    def _debug_sincronizar_assets(self):
        try:
            import gerenciador_personagens as gerenciador
            caminho = gerenciador.sincronizar_assets(forcar=True)
            messagebox.showinfo(
                "Personagens",
                "Assets sincronizados em:\n{}".format(caminho),
                parent=self.root,
            )
        except Exception as exc:
            messagebox.showerror("Personagens", str(exc), parent=self.root)

    def _salvar_sprites_externos(self, gerenciador):
        """Persiste os sprites aprovados fora do exe e retorna a quantidade."""
        import sprites_externos
        dados = gerenciador.sprites_em_base64()
        sprites_externos.salvar(dados)
        return len(dados)

    def _debug_preparar_personagens(self):
        """Aprova, gera animações e recarrega os sprites dos 31 cadastros."""
        try:
            import gerenciador_personagens as gerenciador

            cadastros = gerenciador.carregar_manifesto()
            for employee_id in cadastros:
                gerenciador.aprovar(employee_id, True)
            aprovados = gerenciador.aprovados()
            for employee_id in aprovados:
                if not gerenciador.gerar_a_partir_foto(employee_id):
                    gerenciador.gerar_animacoes(employee_id)
            total = self._salvar_sprites_externos(gerenciador)
            messagebox.showinfo(
                "Personagens",
                "{} aprovados e {} com sprites recarregados.".format(
                    len(aprovados), total),
                parent=self.root,
            )
        except Exception as exc:
            messagebox.showerror("Personagens", str(exc), parent=self.root)

    def _debug_listar_personagens(self):
        try:
            import gerenciador_personagens as gerenciador
            cadastros = gerenciador.carregar_manifesto()
        except Exception as exc:
            messagebox.showerror("Personagens", str(exc), parent=self.root)
            return
        linhas = ["ID | Nome | Status | Aprovado"]
        for employee_id, dados in sorted(cadastros.items()):
            linhas.append("{} | {} | {} | {}".format(
                employee_id, str(dados.get("nome", ""))[:26],
                dados.get("status", ""),
                "sim" if dados.get("aprovado") else "nao",
            ))
        messagebox.showinfo(
            "Personagens ({})".format(len(cadastros)),
            "\n".join(linhas), parent=self.root,
        )

    def _debug_abrir_gerenciador(self):
        try:
            import gerenciador_ui
            janela = tk.Toplevel(self.root)
            self._gerenciador_janela = janela
            gerenciador_ui.GerenciadorUI(janela)
        except Exception as exc:
            messagebox.showerror("Gerenciador", str(exc), parent=self.root)

    def _debug_aprovar_personagens(self):
        try:
            import gerenciador_personagens as gerenciador
            cadastros = gerenciador.carregar_manifesto()
            for employee_id in cadastros:
                gerenciador.aprovar(employee_id, True)
            messagebox.showinfo(
                "Personagens",
                "{} personagens aprovados.".format(len(cadastros)),
                parent=self.root,
            )
        except Exception as exc:
            messagebox.showerror("Personagens", str(exc), parent=self.root)

    def _debug_gerar_animacoes(self):
        try:
            import gerenciador_personagens as gerenciador
            aprovados = gerenciador.aprovados()
            for employee_id in aprovados:
                gerenciador.gerar_animacoes(employee_id)
            self._salvar_sprites_externos(gerenciador)
            messagebox.showinfo(
                "Animações",
                "Animações geradas para {} personagens.".format(len(aprovados)),
                parent=self.root,
            )
        except Exception as exc:
            messagebox.showerror("Animações", str(exc), parent=self.root)

    def _debug_recarregar_personagens(self):
        try:
            import gerenciador_personagens as gerenciador
            total = self._salvar_sprites_externos(gerenciador)
            messagebox.showinfo(
                "Personagens",
                "{} personagens com sprites recarregados.".format(total),
                parent=self.root,
            )
        except Exception as exc:
            messagebox.showerror("Personagens", str(exc), parent=self.root)

    def _debug_forcar_personagem(self, employee_id):
        os.environ["NATAL_DEBUG_PERSONAGEM"] = str(employee_id)
        self.personagens._proxima = time.monotonic()
        self.personagens.atualizar(0)
        disponiveis = personagens_widget.AgendadorPersonagens.personagens_disponiveis()
        if employee_id and str(employee_id) not in disponiveis:
            messagebox.showinfo(
                "Personagens",
                "O personagem {} ainda não tem sprites embutidos. "
                "Gere as animações e recarregue os sprites.".format(employee_id),
                parent=self.root,
            )

    def _debug_estado(self):
        linhas = (
            "Versão: {}".format(atualizador.VERSAO_LOCAL),
            "Build debug: {}".format(modo_debug()),
            "Escala: {} ({}x{})".format(self.escala, self.largura, self.altura),
            "FPS: {:.0f}".format(1000 / self.intervalo_ms),
            "Efeitos ativos: {}".format(len(self.efeitos)),
            "Personagens ativos: {}".format(len(self.personagens.ativos)),
            "Hash da mensagem: {}".format(mensagem.MENSAGEM_HASH[:12]),
            "Update: {}".format(
                "pendente" if self.aviso_atualizacao else "em dia"),
        )
        messagebox.showinfo("Estado do debug", "\n".join(linhas),
                            parent=self.root)

    def _criar_menu_luzes(self, pai):
        submenu = tk.Menu(pai, tearoff=0)
        self._menu_luzes = submenu
        self._var_padrao_luzes = tk.StringVar(value=configuracao.preferencia(
            "padrao_luzes", "suave"))
        self._var_velocidade_luzes = tk.StringVar(
            value=configuracao.preferencia("velocidade_luzes", "normal"))
        self._var_paleta_luzes = tk.StringVar(
            value=configuracao.preferencia("paleta_luzes", "natalina"))
        self._var_intensidade_luzes = tk.StringVar(
            value=configuracao.preferencia("intensidade_luzes", "normal"))

        for rotulo, valor in (
                ("Suave", "suave"), ("Alternado", "alternado"),
                ("Onda", "onda"), ("Corrido", "corrido"),
                ("Aleatório", "aleatorio")):
            submenu.add_radiobutton(
                label=rotulo, variable=self._var_padrao_luzes, value=valor,
                command=lambda v=valor: self._definir_luzes("padrao_luzes", v))
        submenu.add_separator()
        for rotulo, valor in (
                ("Lenta", "lenta"), ("Normal", "normal"), ("Rápida", "rapida")):
            submenu.add_radiobutton(
                label=rotulo, variable=self._var_velocidade_luzes, value=valor,
                command=lambda v=valor: self._definir_luzes(
                    "velocidade_luzes", v))
        submenu.add_separator()
        for rotulo, valor in (
                ("Fraca", "fraca"), ("Normal", "normal"), ("Forte", "forte")):
            submenu.add_radiobutton(
                label=rotulo, variable=self._var_intensidade_luzes,
                value=valor,
                command=lambda v=valor: self._definir_luzes(
                    "intensidade_luzes", v))
        submenu.add_separator()
        for rotulo, valor in (
                ("Natalina quente", "natalina"),
                ("Guimepa azul/branco", "guimepa"),
                ("Multicolorida", "multicolorida")):
            submenu.add_radiobutton(
                label=rotulo, variable=self._var_paleta_luzes, value=valor,
                command=lambda v=valor: self._definir_luzes("paleta_luzes", v))
        return submenu

    def _definir_luzes(self, chave, valor):
        configuracao.definir_preferencia(chave, valor)
        self._redesenhar_luzes()
        self._log_debug("luzes: {}={}".format(chave, valor))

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

    def _definir_personagens(self, ligado):
        self.mostrar_personagens = ligado
        configuracao.definir_preferencia("mostrar_personagens", ligado)
        if ligado:
            self.personagens.habilitado = True
        else:
            self.personagens.desativar()

    def _definir_efeitos(self, ligado):
        self.mostrar_efeitos = ligado
        configuracao.definir_preferencia("animacoes_tematicas", ligado)
        if not ligado:
            for efeito in list(self.efeitos):
                efeito.destruir()
            self.efeitos.clear()

    def _aplicar_escala(self, escala):
        """Reconstrói a árvore em outra escala e persiste a preferência."""
        if escala not in ESCALAS or escala == self.escala:
            return
        for efeito in list(self.efeitos):
            efeito.destruir()
        self.efeitos.clear()

        self.escala = escala
        self.largura, self.altura = dimensoes(escala)
        self.cx = self.largura / 2
        self.logo_x = self.px(LOGO_CONFIG_BASE[0])
        self.cy_logo = self.px(LOGO_CONFIG_BASE[1])
        self.personagens.desativar()
        self.personagens = personagens_widget.AgendadorPersonagens(
            self.canvas, self.largura, self.altura, self.px, self.escala)
        self.personagens.habilitado = self.mostrar_personagens
        self.luzes = []
        self.flocos = []
        self.contagem_atual = None
        self.canvas.delete("all")
        self.canvas.config(width=self.largura, height=self.altura)
        self.imagem_arvore = tk.PhotoImage(data=dados_arvore(escala))
        self._posicionar()
        self._desenhar()
        self._forcar_efeito_debug()
        self._salvar_posicao()
        configuracao.definir_preferencia("escala", escala)
        self._log_debug("escala: {}".format(escala))

    # ------------------------------------------------- atualização periódica
    def _verificar_periodicamente(self):
        """Reagenda a checagem e consulta o GitHub sem bloquear a animação."""
        self._id_verificar = self.root.after(
            INTERVALO_VERIFICACAO_MS, self._verificar_periodicamente)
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
        for identificador in (self._id_animar, self._id_verificar):
            try:
                self.root.after_cancel(identificador)
            except (tk.TclError, AttributeError):
                pass
        self._salvar_posicao()
        self.root.destroy()

    # -------------------------------------------------------------- animação
    def _log_debug(self, mensagem):
        caminho = os.environ.get("NATAL_DEBUG_LOG")
        if not caminho:
            return
        try:
            with open(caminho, "a", encoding="utf-8") as arquivo:
                arquivo.write("{:.1f} {}\n".format(time.monotonic(), mensagem))
        except OSError:
            pass

    def _iniciar_efeito(self, nome):
        """Cria um efeito temporário se houver espaço para mais um."""
        if len(self.efeitos) >= MAX_EFEITOS:
            return None
        efeito = efeitos.criar_efeito(
            nome, self.canvas, self.largura, self.altura,
            px=self.px,
        )
        if efeito is not None:
            self.efeitos.append(efeito)
            self._log_debug("efeito: {}".format(nome))
        return efeito

    def _forcar_efeito_debug(self):
        """NATAL_DEBUG_EFEITO=nome cria um efeito imediatamente (teste)."""
        import os
        nome = os.environ.get("NATAL_DEBUG_EFEITO", "").strip().lower()
        if nome:
            self._iniciar_efeito(nome)

    def _atualizar_efeitos(self, dt):
        """Dispara efeitos aleatórios/de debug e remove os que terminaram."""
        agora = time.monotonic()
        forçado = os.environ.get("NATAL_DEBUG_EFEITO", "").strip().lower()
        if self.mostrar_efeitos and agora >= self._proximo_efeito:
            if forçado == "ciclo":
                nome = efeitos.NOMES[self._indice_ciclo % len(efeitos.NOMES)]
                self._indice_ciclo += 1
                self._iniciar_efeito(nome)
                self._proximo_efeito = agora + 2
            elif forçado in efeitos.NOMES:
                self._proximo_efeito = agora + random.uniform(
                    INTERVALO_EFEITO_MIN_S, INTERVALO_EFEITO_MAX_S)
            else:
                self._iniciar_efeito(random.choice(efeitos.NOMES))
                self._proximo_efeito = agora + random.uniform(
                    INTERVALO_EFEITO_MIN_S, INTERVALO_EFEITO_MAX_S)
        for efeito in list(self.efeitos):
            if not efeito.atualizar(dt):
                efeito.destruir()
                self.efeitos.remove(efeito)

    def _animar(self):
        dt = self.intervalo_ms / 1000.0
        self.tempo += dt

        for floco in self.flocos:
            floco.atualizar(dt, self.tempo, self.canvas)
        for luz in self.luzes:
            luz.atualizar(self.tempo, self.canvas)
        self._animar_logo()
        self._atualizar_efeitos(dt)
        self.personagens.atualizar(dt)

        segundo = int(self.tempo)
        if segundo != self._ultimo_segundo:
            self._ultimo_segundo = segundo
            self._atualizar_contagem()
            if self.aviso_atualizacao:
                cor = "#FF3D00" if segundo % 2 == 0 else "#FFCA28"
                self.canvas.itemconfig(self.id_badge, fill=cor)

        self._id_animar = self.root.after(self.intervalo_ms, self._animar)

    def _animar_logo(self):
        # Duas ondas lentas combinadas: pulsação natural, sem "piscar duro".
        t = self.tempo
        brilho = limitar(0.55 + 0.25 * math.sin(t * 0.9)
                         + 0.20 * math.sin(t * 0.37 + 1.1))
        passo = nivel(brilho)

        halo = cor_misturada("#1E7FBC", AZUL_CLARO, passo)
        raio = cor_misturada(AZUL_GUIMEPA, BRANCO, passo)
        raio_tamanho = self.px(20 + 1.5 * brilho)

        self.canvas.itemconfig(self.halo_logo, fill=halo, outline=halo)
        self.canvas.coords(
            self.halo_logo,
            self.logo_x - raio_tamanho, self.cy_logo - raio_tamanho,
            self.logo_x + raio_tamanho, self.cy_logo + raio_tamanho,
        )
        largura_raio = max(1, self.px(1 if brilho < 0.45 else 2))
        for item in self.raios:
            self.canvas.itemconfig(item, fill=raio, width=largura_raio)


def main(argv=None, ao_iniciar=None):
    """Fluxo completo: update, splash e árvore. `ao_iniciar` é gancho de debug."""
    argv = sys.argv if argv is None else argv
    # No autostart, deixa o Windows terminar de carregar antes de aparecer.
    esperar_inicializacao(argv)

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
                        return
                    avisar_falha_atualizacao(info)
        except Exception:
            pass  # sem rede não impede o uso

    # Splash só quando a mensagem ou o modo mudou desde a última exibição.
    try:
        SplashNatal = splash.SplashNatal
    except AttributeError:
        SplashNatal = None
    chave = chave_splash()
    if os.environ.get("NATAL_DEBUG_FORCAR_SPLASH") == "1":
        mostrar_splash = True
    elif os.environ.get("NATAL_DEBUG_PULAR_SPLASH") == "1":
        mostrar_splash = False
    else:
        mostrar_splash = deve_mostrar_splash(
            configuracao.preferencia("ultima_mensagem_hash"), chave)
    if SplashNatal is not None and mostrar_splash:
        SplashNatal().root.mainloop()
        configuracao.definir_preferencia(
            "ultima_mensagem_hash", chave)

    app = ArvoreDeNatal()
    if ao_iniciar is not None:
        ao_iniciar(app)
    if os.environ.get("NATAL_DEBUG_HUD") == "1":
        try:
            import hud_debug
            app._hud = hud_debug.instalar(app)
        except Exception:
            pass
    app.root.mainloop()


if __name__ == "__main__":
    main()
