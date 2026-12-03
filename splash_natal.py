"""
Tela de abertura Guimepa.

De 23/12 a 31/12 (hora de Brasília) mostra "FELIZ NATAL"; antes disso,
mostra uma contagem regressiva viva até 23/12. Cobre todos os monitores,
com neve, gradiente e a mensagem viajando de um monitor para o outro.
Pula com clique, Enter ou ESC.
"""

import math
import random
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import recursos

DURACAO_MS = 5200        # tempo total da animação
QUADRO_MS = 70           # ~14 fps: transição mais suave, ainda leve
FADE_ENTRADA_MS = 450    # 0 -> 450: aparece
VIAGEM_INICIO_MS = 900   # 450 -> 900: pausa no monitor principal
VIAGEM_FIM_MS = 3400     # 900 -> 3400: travessia até o outro monitor
FADE_SAIDA_MS = 1050     # 4150 -> 5200: some depois da pausa no destino
QUANTIDADE_NEVE = 35
QUANTIDADE_BRILHOS = 14

ARQUIVO_LOGO = "guimepa-logo-160.png"
AZUL_GUIMEPA = "#4BBDF3"
AZUL_CLARO = "#8FD9FF"
BRANCO = "#FFFFFF"

# Brasília não tem horário de verão desde 2019: sempre UTC-3.
FUSO_BRASILIA = timezone(timedelta(hours=-3), "BRT")
DIA_FELIZ_NATAL = (12, 23)


def agora_brasilia():
    """Data/hora atual no fuso de Brasília."""
    return datetime.now(FUSO_BRASILIA)


def eh_epoca_natal(agora=None):
    """True somente de 23 a 25/12 (hora de Brasília)."""
    agora = agora or agora_brasilia()
    return (12, 23) <= (agora.month, agora.day) <= (12, 25)


def alvo_natal(agora=None):
    """Meia-noite de 23/12; após 25/12 passa para o ano seguinte."""
    agora = agora or agora_brasilia()
    if (agora.month, agora.day) > (12, 25):
        ano = agora.year + 1
    else:
        ano = agora.year
    return datetime(
        ano, DIA_FELIZ_NATAL[0], DIA_FELIZ_NATAL[1],
        tzinfo=FUSO_BRASILIA,
    )


def alvo_contagem_futura(agora=None):
    """Próximo 23/12 ainda no futuro (usado pela contagem da árvore)."""
    agora = agora or agora_brasilia()
    alvo = alvo_natal(agora)
    if alvo <= agora:
        alvo = datetime(
            agora.year + 1, DIA_FELIZ_NATAL[0], DIA_FELIZ_NATAL[1],
            tzinfo=FUSO_BRASILIA,
        )
    return alvo


def formatar_contagem(agora=None, alvo=None, futura=False):
    """Contagem regressiva até 23/12: '21d 12h 00m 00s'."""
    agora = agora or agora_brasilia()
    if alvo is None:
        alvo = alvo_contagem_futura(agora) if futura else alvo_natal(agora)
    restante = alvo - agora
    if restante.total_seconds() <= 0:
        return "00d 00h 00m 00s"
    horas, segundos = divmod(restante.seconds, 3600)
    minutos, segundos = divmod(segundos, 60)
    return "{:02d}d {:02d}h {:02d}m {:02d}s".format(
        restante.days, horas, minutos, segundos
    )


def posicoes_texto(cy, tamanho):
    """Posições do bloco: conta com folga entre a contagem e a legenda."""
    return {
        "y_texto": cy - tamanho * 0.35,
        "y_segunda": cy + tamanho * 0.60,
        "y_legenda": cy + tamanho * 1.70,
        "tam_titulo": tamanho,
        "tam_segunda": max(34, tamanho - 12),
    }


def caminho_recurso(nome):
    """Encontra o arquivo ao lado do script ou dentro do pacote PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / nome
    return Path(__file__).resolve().parent / nome


def ativar_dpi():
    """No Windows, alinha coordenadas do Tk com os pixels físicos dos monitores."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # por monitor
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def monitores_sistema(root):
    """Lista de (esq, topo, dir, baixo, primario) para cada monitor.

    O monitor principal vem primeiro; os demais são ordenados da esquerda
    para a direita. Assim a mensagem começa na tela principal e viaja para
    as outras.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class RECT(ctypes.Structure):
                _fields_ = [
                    ("left", wintypes.LONG), ("top", wintypes.LONG),
                    ("right", wintypes.LONG), ("bottom", wintypes.LONG),
                ]

            class MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD), ("rcMonitor", RECT),
                    ("rcWork", RECT), ("dwFlags", wintypes.DWORD),
                ]

            encontrados = []
            Callback = ctypes.WINFUNCTYPE(
                wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                ctypes.POINTER(RECT), wintypes.LPARAM,
            )

            def coletar(hmon, _hdc, _rect, _dado):
                info = MONITORINFO()
                info.cbSize = ctypes.sizeof(MONITORINFO)
                if ctypes.windll.user32.GetMonitorInfoW(
                        hmon, ctypes.byref(info)):
                    encontrados.append((
                        info.rcMonitor.left, info.rcMonitor.top,
                        info.rcMonitor.right, info.rcMonitor.bottom,
                        1 if info.dwFlags & 1 else 0,
                    ))
                return True

            ctypes.windll.user32.EnumDisplayMonitors(
                None, None, Callback(coletar), 0,
            )
            if encontrados:
                return sorted(encontrados, key=lambda m: (-m[4], m[0], m[1]))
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
            encontrados = []
            for linha in saida.splitlines():
                if " connected" not in linha:
                    continue
                medida = re.search(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", linha)
                if not medida:
                    continue
                larg, alt = int(medida[1]), int(medida[2])
                x, y = int(medida[3]), int(medida[4])
                encontrados.append((x, y, x + larg, y + alt,
                                    1 if " primary" in linha else 0))
            if encontrados:
                return sorted(encontrados, key=lambda m: (-m[4], m[0], m[1]))
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    larg = root.winfo_screenwidth()
    alt = root.winfo_screenheight()
    return [(0, 0, larg, alt, 1)]


def limites_virtuais(monitores):
    """Área que cobre todos os monitores: (esq, topo, dir, baixo)."""
    return (
        min(m[0] for m in monitores),
        min(m[1] for m in monitores),
        max(m[2] for m in monitores),
        max(m[3] for m in monitores),
    )


def hex_para_rgb(cor):
    return tuple(int(cor[i:i + 2], 16) for i in (1, 3, 5))


def misturar(cor_a, cor_b, fator):
    """Mistura simples de duas cores '#RRGGBB'."""
    a, b = hex_para_rgb(cor_a), hex_para_rgb(cor_b)
    return "#{:02x}{:02x}{:02x}".format(
        *(round(x + (y - x) * fator) for x, y in zip(a, b))
    )


@lru_cache(maxsize=1)
def _familias_sistema():
    """Consulta de fontes do sistema (custo único)."""
    return set(tkfont.families())


def escolher_fonte(tamanho):
    """Usa uma fonte bold que exista no sistema."""
    familias = _familias_sistema()
    for nome in ("Segoe UI Black", "Segoe UI", "Arial", "DejaVu Sans",
                 "Liberation Sans", "Helvetica"):
        if nome in familias:
            return (nome, tamanho, "bold")
    return ("Helvetica", tamanho, "bold")


class Floco:
    """Floco de neve que desce e deriva devagar."""

    def __init__(self, canvas, largura, altura):
        self.x = random.uniform(0, largura)
        self.y = random.uniform(0, altura)
        self.velocidade = random.uniform(70, 190)   # pixels por segundo
        self.deriva = random.uniform(4, 16)
        self.fase = random.uniform(0, 2 * math.pi)
        self.raio = random.uniform(1.0, 2.8)
        cor = misturar("#9FC4D8", BRANCO, random.uniform(0.4, 1.0))
        self.id = canvas.create_oval(
            self.x - self.raio, self.y - self.raio,
            self.x + self.raio, self.y + self.raio,
            fill=cor, outline=cor,
        )

    def atualizar(self, dt, tempo, canvas, largura, altura):
        self.y += self.velocidade * dt
        if self.y > altura + 5:
            self.y = -5
            self.x = random.uniform(0, largura)
        x = self.x + self.deriva * math.sin(tempo * 0.8 + self.fase)
        canvas.coords(self.id,
                      x - self.raio, self.y - self.raio,
                      x + self.raio, self.y + self.raio)


class SplashNatal:
    def __init__(self):
        ativar_dpi()
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.config(bg="#061827")

        self.monitores = monitores_sistema(self.root)
        self.esq, self.topo, self.direita, self.baixo = limites_virtuais(
            self.monitores
        )
        self.largura = self.direita - self.esq
        self.altura = self.baixo - self.topo
        self.root.geometry("{}x{}+{}+{}".format(
            self.largura, self.altura, self.esq, self.topo,
        ))

        # Centros de cada monitor em coordenadas do canvas (locais à janela).
        self.centros = [
            ((m[0] + m[2]) / 2 - self.esq, (m[1] + m[3]) / 2 - self.topo)
            for m in self.monitores
        ]

        self.canvas = tk.Canvas(
            self.root, width=self.largura, height=self.altura,
            bg="#061827", highlightthickness=0, bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self._ativo = True
        self._id = None
        self._watchdog = None
        self._alpha = -1.0
        self.flocos = []
        self.brilhos = []
        self.mensagem = []
        self.pos_mensagem = self.centros[0]
        self.modo_natal = eh_epoca_natal()
        self.texto_dinamico = None
        self.texto_contagem_atual = None

        self._desenhar_fundo()
        self._desenhar_mensagem()
        self._desenhar_neve()
        self._desenhar_botao_fechar()

        self.root.bind("<Button-1>", self.encerrar)
        self.root.bind("<Return>", self.encerrar)
        self.root.bind("<Escape>", self.encerrar)
        self.root.bind("<space>", self.encerrar)
        try:
            self.root.focus_force()
        except tk.TclError:
            pass
        # Só agora, depois de montar a tela, começa a contagem da animação.
        self.inicio = time.monotonic()
        self._id = self.root.after(QUADRO_MS, self._animar)
        # Rede de segurança: se a animação travar, a splash fecha em 15 s.
        self._watchdog = self.root.after(15000, self.encerrar)

    # --------------------------------------------------------------- desenho
    def _desenhar_botao_fechar(self):
        """Botão × sempre visível no canto superior direito do monitor principal."""
        esq, topo, direita, _baixo, _primario = self.monitores[0]
        x, y = direita - 34 - esq, 24 + topo
        self.canvas.create_oval(
            x - 14, y - 14, x + 14, y + 14,
            fill="#C62828", outline="#7F0000", width=2,
            tags="fechar_splash",
        )
        self.canvas.create_line(
            x - 6, y - 6, x + 6, y + 6,
            fill=BRANCO, width=2, tags="fechar_splash",
        )
        self.canvas.create_line(
            x + 6, y - 6, x - 6, y + 6,
            fill=BRANCO, width=2, tags="fechar_splash",
        )
        self.canvas.tag_bind("fechar_splash", "<Button-1>", self.encerrar)

    def _desenhar_fundo(self):
        """Gradiente vertical com retângulos: 64 faixas, custo único."""
        faixas = 64
        for i in range(faixas):
            cor = misturar("#144F78", "#061827", i / (faixas - 1))
            y0 = round(i * self.altura / faixas)
            y1 = round((i + 1) * self.altura / faixas)
            self.canvas.create_rectangle(
                0, y0, self.largura, y1, fill=cor, outline="",
            )

    def _desenhar_mensagem(self):
        """Monta o conjunto de itens que vai viajar entre os monitores."""
        cx, cy = self.centros[0]
        tamanho = max(56, min(104, self.largura // len(self.monitores) // 24))
        em_natal = self.modo_natal

        titulo = "FELIZ NATAL" if em_natal else "NATAL GUIMEPA EM"
        segunda = "Guimepa" if em_natal else formatar_contagem()
        legenda = ("Um Natal iluminado para todos" if em_natal
                   else "Chega em 23 de dezembro - horário de Brasília")
        pos = posicoes_texto(cy, tamanho)
        tam_titulo = (tamanho if em_natal
                      else max(40, pos["tam_titulo"] - 14))
        tam_segunda = (max(28, tamanho // 2) if em_natal
                       else pos["tam_segunda"])
        fonte_titulo = escolher_fonte(tam_titulo)

        try:
            self.logo = tk.PhotoImage(data=recursos.LOGO_160)
        except tk.TclError:
            self.logo = None
        y_logo = cy - tamanho * 1.9
        if self.logo is not None:
            self.mensagem.append(
                self.canvas.create_image(cx, y_logo, image=self.logo)
            )
        else:
            raio = tamanho * 0.78
            self.mensagem.extend((
                self.canvas.create_oval(
                    cx - raio, y_logo - raio, cx + raio, y_logo + raio,
                    fill=AZUL_GUIMEPA, outline=AZUL_CLARO,
                ),
                self.canvas.create_text(
                    cx, y_logo, text="GUIMEPA",
                    font=escolher_fonte(max(20, tamanho // 4)), fill=BRANCO,
                ),
            ))

        y_texto = pos["y_texto"]
        self.id_titulo = self.canvas.create_text(
            cx, y_texto, text=titulo, font=fonte_titulo, fill=BRANCO,
        )
        id_segunda = self.canvas.create_text(
            cx, pos["y_segunda"], text=segunda,
            font=escolher_fonte(tam_segunda),
            fill=AZUL_GUIMEPA if em_natal else BRANCO,
        )
        self.mensagem.extend((
            self.id_titulo,
            id_segunda,
            self.canvas.create_text(
                cx, pos["y_legenda"],
                text=legenda,
                font=(fonte_titulo[0], max(14, tamanho // 5), "normal"),
                fill=AZUL_CLARO,
            ),
        ))
        if not em_natal:
            self.texto_dinamico = id_segunda
            self.texto_contagem_atual = segunda
        self._desenhar_brilhos(cx, cy)

    def _desenhar_neve(self):
        for _ in range(QUANTIDADE_NEVE):
            self.flocos.append(Floco(self.canvas, self.largura, self.altura))

    def _desenhar_brilhos(self, cx, cy):
        """Pequenas estrelas em cruz ao redor do texto."""
        espalhamento_x = min(self.largura / len(self.monitores) * 0.34, 520)
        espalhamento_y = min(self.altura * 0.30, 190)
        for i in range(QUANTIDADE_BRILHOS):
            angulo = 2 * math.pi * i / QUANTIDADE_BRILHOS
            x = cx + espalhamento_x * math.cos(angulo)
            y = cy + espalhamento_y * math.sin(angulo) * 0.8
            tamanho = random.uniform(3, 7)
            linhas = (
                self.canvas.create_line(
                    x - tamanho, y, x + tamanho, y, fill=AZUL_CLARO, width=2,
                ),
                self.canvas.create_line(
                    x, y - tamanho, x, y + tamanho, fill=AZUL_CLARO, width=2,
                ),
            )
            self.mensagem.extend(linhas)
            self.brilhos.append((linhas, random.uniform(0, 2 * math.pi)))

    # --------------------------------------------------------------- animação
    def _posicao_no_caminho(self, progresso):
        """Interpola entre os centros dos monitores (um por trecho)."""
        if len(self.centros) == 1:
            return self.centros[0]
        posicao = progresso * (len(self.centros) - 1)
        indice = min(int(posicao), len(self.centros) - 2)
        fator = posicao - indice
        fator = fator * fator * (3 - 2 * fator)  # suavização
        a, b = self.centros[indice], self.centros[indice + 1]
        return (a[0] + (b[0] - a[0]) * fator,
                a[1] + (b[1] - a[1]) * fator)

    def _mover_mensagem(self, progresso):
        alvo = self._posicao_no_caminho(progresso)
        dx = alvo[0] - self.pos_mensagem[0]
        dy = alvo[1] - self.pos_mensagem[1]
        if abs(dx) > 0.1 or abs(dy) > 0.1:
            for item in self.mensagem:
                self.canvas.move(item, dx, dy)
            self.pos_mensagem = alvo

    def _animar(self):
        decorrido = (time.monotonic() - self.inicio) * 1000
        if decorrido >= DURACAO_MS:
            self.encerrar()
            return

        # Fade suave na entrada e na saída (a saída só começa após a pausa).
        inicio_fade_saida = DURACAO_MS - FADE_SAIDA_MS
        if decorrido < FADE_ENTRADA_MS:
            alpha = decorrido / FADE_ENTRADA_MS
        elif decorrido > inicio_fade_saida:
            alpha = (DURACAO_MS - decorrido) / FADE_SAIDA_MS
        else:
            alpha = 1.0
        alpha = max(0.0, min(1.0, alpha))
        if abs(alpha - self._alpha) > 0.02:
            self.root.attributes("-alpha", alpha)
            self._alpha = alpha

        # Travessia: termina exatamente no centro do último monitor e
        # permanece lá durante a pausa final, antes do fade-out.
        progresso = max(
            0.0,
            min(1.0, (decorrido - VIAGEM_INICIO_MS)
                / (VIAGEM_FIM_MS - VIAGEM_INICIO_MS)),
        )
        self._mover_mensagem(progresso)

        dt = QUADRO_MS / 1000.0
        tempo = decorrido / 1000.0
        for floco in self.flocos:
            floco.atualizar(dt, tempo, self.canvas, self.largura, self.altura)

        pulso = 0.5 + 0.5 * math.sin(tempo * 2.4)
        cor_titulo = misturar(AZUL_CLARO, BRANCO, pulso)
        self.canvas.itemconfig(self.id_titulo, fill=cor_titulo)
        for linhas, fase in self.brilhos:
            brilho = 0.5 + 0.5 * math.sin(tempo * 3.1 + fase)
            cor = misturar("#1E6FA8", BRANCO, brilho)
            for item in linhas:
                self.canvas.itemconfig(item, fill=cor)

        if self.texto_dinamico is not None:
            novo_texto = formatar_contagem()
            if novo_texto != self.texto_contagem_atual:
                self.canvas.itemconfig(self.texto_dinamico, text=novo_texto)
                self.texto_contagem_atual = novo_texto

        self._id = self.root.after(QUADRO_MS, self._animar)

    def encerrar(self, _evento=None):
        """Fecha imediatamente (também usado para pular a animação)."""
        if not self._ativo:
            return
        self._ativo = False
        if self._id is not None:
            try:
                self.root.after_cancel(self._id)
            except tk.TclError:
                pass
        if self._watchdog is not None:
            try:
                self.root.after_cancel(self._watchdog)
            except tk.TclError:
                pass
        self.root.destroy()


if __name__ == "__main__":
    SplashNatal().root.mainloop()
