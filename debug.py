"""
Launcher de debug para o Natal Guimepa.

Uso:
    python debug.py --efeito noel --escala 1.5 --hud --sem-update
    python debug.py --sprites
    python debug.py --modo-natal --forcar-splash --hud

As opções são convertidas em variáveis NATAL_DEBUG_* e a aplicação é
iniciada exatamente pelo mesmo fluxo da versão normal.
"""

import argparse
import base64
import io
import os
import sys
from pathlib import Path

import recursos

RAIZ = Path(__file__).resolve().parent
EFEITOS = ("noel", "boneco", "estrela", "bola", "ciclo", "todos")
ESCALAS = ("0.75", "1", "1.25", "1.5")
ACOES_COMANDO = ("tema", "luzes", "efeito", "mensagem", "personagem", "pausa")
SPRITES = (
    ("noel", recursos.SPRITE_NOEL),
    ("boneco", recursos.SPRITE_BONECO),
    ("estrela", recursos.SPRITE_ESTRELA),
    ("bola", recursos.SPRITE_BOLA),
)


def _posicao(texto):
    partes = texto.split(",")
    if len(partes) != 2:
        raise argparse.ArgumentTypeError("use X,Y")
    try:
        return "{},{}".format(int(partes[0]), int(partes[1]))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("X e Y devem ser inteiros") from exc


def parse_argumentos(argv=None):
    """Analisa as opções do launcher."""
    analisador = argparse.ArgumentParser(
        description="Launcher de debug do Natal Guimepa"
    )
    analisador.add_argument("--efeito", choices=EFEITOS,
                            help="efeito inicial; ciclo/todos alternam entre todos")
    analisador.add_argument("--escala", choices=ESCALAS,
                            help="tamanho da árvore na abertura")
    analisador.add_argument("--posicao", type=_posicao,
                            help="posição inicial X,Y")
    analisador.add_argument("--monitor", type=int, choices=(0, 1),
                            help="monitor inicial (0=principal, 1=segundo)")
    analisador.add_argument("--sem-update", action="store_true",
                            help="pula a checagem de atualização")
    analisador.add_argument("--forcar-splash", action="store_true",
                            help="mostra a splash mesmo com hash igual")
    analisador.add_argument("--pular-splash", action="store_true",
                            help="não mostra a splash")
    analisador.add_argument("--modo-natal", action="store_true",
                            help="força o modo Natal na splash e na árvore")
    analisador.add_argument("--fps", type=float,
                            help="substitui a taxa de animação")
    analisador.add_argument("--hud", action="store_true",
                            help="mostra painel de estado (F9 oculta)")
    analisador.add_argument("--log", metavar="ARQUIVO",
                            help="grava eventos de debug no arquivo")
    analisador.add_argument("--sprites", action="store_true",
                            help="imprime os sprites em ASCII e sai")
    analisador.add_argument("--publicar-comando", nargs=2,
                            metavar=("ACAO", "VALOR"),
                            help="publica um comando remoto e sai "
                                 "(tema, luzes, efeito, mensagem, personagem, pausa)")
    analisador.add_argument("--topico-comando", action="store_true",
                            help="mostra o tópico do canal de comandos e sai")
    return analisador.parse_args(argv)


def posicao_monitor(indice):
    """Canto superior esquerdo de um monitor, em coordenadas virtuais."""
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
                encontrados.append((rect.contents.left, rect.contents.top))
                return True

            ctypes.windll.user32.EnumDisplayMonitors(
                None, None, Callback(coletar), 0)
            if 0 <= indice < len(encontrados):
                esq, topo = encontrados[indice]
                return "{},{}".format(esq + 16, topo + 16)
        except Exception:
            pass
    return "16,16"


def configurar_ambiente(args):
    """Converte as opções em variáveis lidas pela aplicação."""
    os.environ["NATAL_DEBUG"] = "1"
    if args.efeito:
        valor = "ciclo" if args.efeito in ("ciclo", "todos") else args.efeito
        os.environ["NATAL_DEBUG_EFEITO"] = valor
    if args.escala:
        os.environ["NATAL_DEBUG_ESCALA"] = (
            "1.0" if args.escala == "1" else args.escala
        )
    if args.posicao:
        os.environ["NATAL_DEBUG_POSICAO"] = args.posicao
    elif args.monitor is not None:
        os.environ["NATAL_DEBUG_POSICAO"] = posicao_monitor(args.monitor)
    if args.sem_update:
        os.environ["NATAL_SEM_UPDATE"] = "1"
    if args.forcar_splash:
        os.environ["NATAL_DEBUG_FORCAR_SPLASH"] = "1"
    if args.pular_splash:
        os.environ["NATAL_DEBUG_PULAR_SPLASH"] = "1"
    if args.modo_natal:
        os.environ["NATAL_DEBUG_MODO_NATAL"] = "1"
    if args.fps and args.fps > 0:
        os.environ["NATAL_DEBUG_FPS"] = str(args.fps)
    if args.hud:
        os.environ["NATAL_DEBUG_HUD"] = "1"
    if args.log:
        os.environ["NATAL_DEBUG_LOG"] = str(Path(args.log).resolve())


def sprite_em_ascii(dados, largura=44):
    """Converte um sprite em linhas de caracteres para o terminal."""
    from PIL import Image

    imagem = Image.open(io.BytesIO(base64.b64decode(dados))).convert("RGBA")
    altura = max(1, round(imagem.height * largura / imagem.width / 2))
    imagem = imagem.resize((largura, altura))
    linhas = []
    for y in range(altura):
        linha = []
        for x in range(largura):
            r, g, b, a = imagem.getpixel((x, y))
            if a < 64:
                linha.append(" ")
            elif r > 180 and g < 120:
                linha.append("#")
            elif r > 180 and g > 180 and b < 120:
                linha.append("*")
            elif r > 200 and g > 200 and b > 200:
                linha.append("O")
            elif b > 150 and r < 150:
                linha.append("+")
            elif g > 120 and r < 150:
                linha.append("v")
            else:
                linha.append(".")
        linhas.append("".join(linha))
    return linhas


def imprimir_sprites():
    for nome, dados in SPRITES:
        print("\n=== {} ===".format(nome))
        for linha in sprite_em_ascii(dados):
            print(linha)


def main(argv=None):
    args = parse_argumentos(argv)
    if args.sprites:
        imprimir_sprites()
        return

    if args.publicar_comando or args.topico_comando:
        import comandos_remotos

        if args.topico_comando and not args.publicar_comando:
            print("Tópico MQTT:", comandos_remotos.topico())
            return

        acao, valor = args.publicar_comando
        if acao not in ACOES_COMANDO:
            print("Ação inválida: {}".format(acao))
            print("Use uma de: {}".format(", ".join(ACOES_COMANDO)))
            raise SystemExit(2)
        dados = comandos_remotos.publicar(acao, valor)
        print("Comando publicado:", dados["id"])
        print("Tópico MQTT:", comandos_remotos.topico())
        return

    configurar_ambiente(args)
    if str(RAIZ) not in sys.path:
        sys.path.insert(0, str(RAIZ))
    import arvore_natal_guimepa as aplicacao
    aplicacao.main(argv=[])


if __name__ == "__main__":
    main()
