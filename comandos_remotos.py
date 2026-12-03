"""
Canal de comandos ao vivo para a distribuição de debug (MQTT público WSS).

Nenhum código é executado a partir do comando: apenas uma whitelist de ações.
O transporte pode ser trocado depois (Supabase) mantendo a mesma interface.
"""

import json
import os
import secrets
import time
from pathlib import Path

import paho.mqtt.client as mqtt

BROKER = "broker.emqx.io"
PORTA = 8084
CAMINHO_WSS = "/mqtt"
ACOES = ("tema", "luzes", "efeito", "mensagem", "personagem", "pausa")


def _pasta():
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path.home() / "AppData" / "Local"
    return base / "NatalGuimepa"


def topico():
    """Tópico com token aleatório persistido no perfil do usuário."""
    caminho = _pasta() / "comandos_token.txt"
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if not caminho.exists():
        caminho.write_text(secrets.token_hex(8), encoding="utf-8")
    return "natal-guimepa/{}/comandos".format(
        caminho.read_text(encoding="utf-8").strip())


def ultimo_id():
    caminho = _pasta() / "ultimo_comando.txt"
    try:
        return caminho.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def marcar_id(identificador):
    caminho = _pasta() / "ultimo_comando.txt"
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(str(identificador), encoding="utf-8")


def validar(texto):
    """Valida o JSON recebido; retorna None se inválido, expirado ou repetido."""
    try:
        dados = json.loads(texto)
    except (TypeError, ValueError):
        return None
    if not isinstance(dados, dict):
        return None

    identificador = str(dados.get("id", ""))
    acao = str(dados.get("acao", ""))
    valor = dados.get("valor", "")
    if not identificador or acao not in ACOES:
        return None
    if identificador == ultimo_id():
        return None

    expira = dados.get("expira_em")
    if expira is not None:
        try:
            if float(expira) < time.time():
                return None
        except (TypeError, ValueError):
            return None

    return {
        "id": identificador,
        "acao": acao,
        "valor": str(valor)[:200],
        "criado_em": dados.get("criado_em"),
    }


def acoes_disponiveis():
    """Ações aceitas (leitura sem rede, para menus e testes)."""
    return ACOES


def novo_cliente():
    cliente = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, transport="websockets")
    cliente.tls_set()
    cliente.ws_set_options(path=CAMINHO_WSS)
    return cliente


def escutar(aplicar, reconectar=True):
    """Assina o tópico e encaminha comandos válidos para `aplicar(acao, valor)`."""
    cliente = novo_cliente()

    def ao_conectar(_cliente, _userdata, _flags, _reason, _properties=None):
        cliente.subscribe(topico())

    def ao_mensagem(_cliente, _userdata, mensagem):
        comando = validar(mensagem.payload.decode("utf-8", errors="replace"))
        if comando is None:
            return
        marcar_id(comando["id"])
        aplicar(comando["acao"], comando["valor"])

    cliente.on_connect = ao_conectar
    cliente.on_message = ao_mensagem
    while True:
        try:
            cliente.connect(BROKER, PORTA, 60)
            cliente.loop_forever()
        except Exception:
            if not reconectar:
                return
        if not reconectar:
            return
        time.sleep(5)


def publicar(acao, valor=""):
    """Publica um comando no tópico configurado (usado pelo painel/CLI)."""
    if acao not in ACOES:
        raise ValueError("ação inválida: {}".format(acao))
    dados = {
        "id": "{}-{}".format(int(time.time() * 1000), secrets.token_hex(3)),
        "acao": acao,
        "valor": str(valor)[:200],
        "criado_em": time.time(),
        "expira_em": time.time() + 120,
    }
    cliente = novo_cliente()
    cliente.connect(BROKER, PORTA, 60)
    cliente.loop_start()
    cliente.publish(topico(), json.dumps(dados), qos=1)
    time.sleep(0.5)
    cliente.loop_stop()
    cliente.disconnect()
    return dados
