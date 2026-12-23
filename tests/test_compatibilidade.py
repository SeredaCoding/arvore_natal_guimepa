"""Testes unitários de compatibilidade Windows 10 / Windows 11.

Executar: python -m unittest discover -s tests -v
"""

import ast
import base64
import hashlib
import io
import json
import os
import sys
import time
import types
from datetime import datetime, timedelta
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image
from unittest import mock
from urllib import error

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import arvore_layout  # noqa: E402
import atualizador  # noqa: E402
import compatibilidade  # noqa: E402
import debug as launcher_debug  # noqa: E402
import configuracao  # noqa: E402
import construir  # noqa: E402
import efeitos  # noqa: E402
import gerador_personagens  # noqa: E402
import personagens_widget  # noqa: E402
import gerenciador_personagens  # noqa: E402
import gerenciador_ui  # noqa: E402
import gerador_personagens as gerador  # noqa: E402
import gerenciador_personagens as gerenciador  # noqa: E402
import mensagem  # noqa: E402
import personagens_widget  # noqa: E402
import recursos  # noqa: E402
import splash_natal as splash  # noqa: E402
import sprites_externos  # noqa: E402
import comandos_remotos  # noqa: E402
import arvore_natal_guimepa as app  # noqa: E402


class RespostaFalsa(io.BytesIO):
    """Context manager mínimo para substituir urlopen."""

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()
        return False


def versao_relativa(delta):
    """Versão acima/abaixo/igual à embutida no exe, conforme o delta."""
    partes = atualizador.VERSAO_LOCAL.split(".")
    partes[-1] = str(max(0, int(partes[-1]) + delta))
    return ".".join(partes)


def manifesto(valor=None, url="https://github.com/x/y/releases/a.exe",
              sha="abc123"):
    return {
        "versao": valor or versao_relativa(1),
        "mensagem_hash": "abc123",
        "notas": "teste",
        "windows": {"url": url, "sha256": sha},
    }


class TestVersoes(unittest.TestCase):
    def test_parse_de_versao(self):
        self.assertEqual(atualizador.versao_como_tupla("v1.2.3"), (1, 2, 3))
        self.assertEqual(atualizador.versao_como_tupla("2.0"), (2, 0))
        self.assertEqual(atualizador.versao_como_tupla("lixo"), (0, 0, 0))
        self.assertEqual(atualizador.versao_como_tupla(None), (0, 0, 0))

    def test_comparacao_de_versoes(self):
        self.assertTrue(atualizador.nova_versao_disponivel(
            manifesto(versao_relativa(1))))
        self.assertTrue(atualizador.nova_versao_disponivel(
            manifesto("99.0.0")))
        self.assertFalse(atualizador.nova_versao_disponivel(
            manifesto(versao_relativa(0))))
        self.assertFalse(atualizador.nova_versao_disponivel(
            manifesto(versao_relativa(-1))))


class TestVerificacao(unittest.TestCase):
    def test_offline_nao_quebra(self):
        with mock.patch.object(atualizador, "_carregar_manifesto",
                               side_effect=error.URLError("sem rede")):
            self.assertIsNone(atualizador.verificar_atualizacao())

    def test_json_invalido(self):
        with mock.patch.object(atualizador, "_carregar_manifesto",
                               return_value="{ invalido"):
            self.assertIsNone(atualizador.verificar_atualizacao())

    def test_manifesto_valido(self):
        with mock.patch.object(atualizador, "_carregar_manifesto",
                               return_value=manifesto()):
            info = atualizador.verificar_atualizacao()
        self.assertEqual(info["versao"], versao_relativa(1))
        self.assertEqual(info["sha256"], "abc123")
        self.assertEqual(info["mensagem_hash"], "abc123")

    def test_url_http_e_rejeitada(self):
        with mock.patch.object(atualizador, "_carregar_manifesto",
                               return_value=manifesto(
                                   url="http://inseguro/x.exe")):
            self.assertIsNone(atualizador.verificar_atualizacao())

    def test_versao_igual_nao_gera_atualizacao(self):
        with mock.patch.object(atualizador, "_carregar_manifesto",
                               return_value=manifesto(versao_relativa(0))):
            self.assertIsNone(atualizador.verificar_atualizacao())

    def test_fonte_api_evita_cache_do_raw(self):
        self.assertIn("/contents/version.json", atualizador.URL_API_MANIFESTO)


class TestDownload(unittest.TestCase):
    def test_sha256_valido_e_invalido(self):
        conteudo = b"conteudo do executavel"
        sha = hashlib.sha256(conteudo).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "novo.exe"
            with mock.patch.object(
                atualizador.urllib.request, "urlopen",
                side_effect=lambda *_a, **_k: RespostaFalsa(conteudo),
            ):
                self.assertTrue(
                    atualizador.baixar("https://x/y", destino, sha)
                )
                self.assertEqual(destino.read_bytes(), conteudo)
                self.assertFalse(
                    atualizador.baixar("https://x/y", destino, "hash_errado")
                )

    def test_script_de_lancamento(self):
        texto = atualizador.gerar_script_lancamento(
            "C:/AppData/NatalGuimepa/Natal_Guimepa_1.2.1.exe",
            "C:/temp/novo.exe", "C:/temp/atualizar.vbs",
        )
        self.assertIn("WScript.Sleep 2500", texto)
        self.assertIn("Natal_Guimepa_1.2.1.exe", texto)
        self.assertIn("ws.Run", texto)
        self.assertNotIn("CopyFile", texto)

    def test_nova_versao_salva_em_pasta_propria(self):
        def falso_baixar(url, destino, sha, timeout=None):
            Path(destino).write_bytes(b"exe de teste")
            return True

        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "Natal_Guimepa_1.2.1.exe"
            with mock.patch.object(atualizador, "baixar",
                                   side_effect=falso_baixar), \
                 mock.patch.object(atualizador.subprocess, "Popen") as popen:
                ok = atualizador.aplicar_atualizacao(
                    {"url": "https://x/exe", "sha256": "abc",
                     "versao": "1.2.1"},
                    diretorio_temp=tmp, destino_final=destino,
                )
                self.assertTrue(ok)
                popen.assert_called_once()
            self.assertEqual(destino.read_bytes(), b"exe de teste")


class TestAutostart(unittest.TestCase):
    def test_comando_contem_flags(self):
        comando = configuracao.comando_autostart(
            "C:/Program Files/Natal_Guimepa.exe"
        )
        self.assertIn("--autostart", comando)
        self.assertIn("Natal_Guimepa.exe", comando)

    def test_autostart_em_desenvolvimento_nao_usa_console(self):
        with mock.patch.object(configuracao.sys, "frozen", False, create=True):
            comando = configuracao.comando_autostart(
                "C:/Projetos/arvore_natal_guimepa.py")
        self.assertNotIn("python.exe", comando.lower())
        self.assertIn("pythonw.exe", comando.lower())

    def test_registro_hkcu_win10(self):
        wr = WinregFalso()
        with mock.patch.object(configuracao.sys, "platform", "win32"):
            self.assertTrue(configuracao.ativar(
                exe="C:/App/Natal_Guimepa.exe", winreg_mod=wr))
            self.assertTrue(configuracao.ativo(winreg_mod=wr))
            self.assertIn("--autostart", wr.dados[configuracao.NOME])
            self.assertTrue(configuracao.desativar(winreg_mod=wr))
            self.assertFalse(configuracao.ativo(winreg_mod=wr))

    def test_registro_win11_mesma_chave(self):
        wr = WinregFalso()
        with mock.patch.object(configuracao.sys, "platform", "win32"):
            configuracao.ativar(exe="C:/App/Natal_Guimepa.exe", winreg_mod=wr)
        self.assertIn("Windows\\CurrentVersion\\Run", configuracao.CHAVE_RUN)
        self.assertIn(configuracao.NOME, wr.dados)

    def test_falha_de_permissao_nao_quebra(self):
        wr = WinregFalso(falhar=True)
        with mock.patch.object(configuracao.sys, "platform", "win32"):
            self.assertFalse(configuracao.ativar(
                exe="C:/App/Natal_Guimepa.exe", winreg_mod=wr))
            self.assertFalse(configuracao.ativo(winreg_mod=wr))

    def test_delay_no_autostart(self):
        dormir = mock.Mock()
        app.esperar_inicializacao(["Natal_Guimepa.exe"], dormir=dormir)
        dormir.assert_not_called()
        app.esperar_inicializacao(
            ["Natal_Guimepa.exe", "--autostart"], dormir=dormir)
        dormir.assert_called_once_with(10)


class WinregFalso:
    HKEY_CURRENT_USER = 1
    REG_SZ = 2
    KEY_SET_VALUE = 3

    def __init__(self, falhar=False):
        self.dados = {}
        self.falhar = falhar

    def CreateKey(self, *_args):
        if self.falhar:
            raise OSError("negado")
        return ChaveFalsa()

    def OpenKey(self, *_args):
        if self.falhar:
            raise OSError("negado")
        return ChaveFalsa()

    def SetValueEx(self, _chave, nome, _reservado, _tipo, valor):
        self.dados[nome] = valor

    def QueryValueEx(self, _chave, nome):
        if nome not in self.dados:
            raise OSError("nao existe")
        return self.dados[nome], 0

    def DeleteValue(self, _chave, nome):
        del self.dados[nome]


class ChaveFalsa:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class TestCompatibilidadeWindows(unittest.TestCase):
    def test_win10(self):
        with mock.patch.object(compatibilidade.platform, "version",
                               return_value="10.0.19045"), \
             mock.patch.object(compatibilidade.sys, "platform", "win32"):
            self.assertTrue(compatibilidade.eh_windows_10_ou_11())
            self.assertFalse(compatibilidade.eh_windows_11())

    def test_win11(self):
        with mock.patch.object(compatibilidade.platform, "version",
                               return_value="10.0.22631"), \
             mock.patch.object(compatibilidade.sys, "platform", "win32"):
            self.assertTrue(compatibilidade.eh_windows_10_ou_11())
            self.assertTrue(compatibilidade.eh_windows_11())

    def test_sistema_antigo(self):
        with mock.patch.object(compatibilidade.platform, "version",
                               return_value="6.1.7601"), \
             mock.patch.object(compatibilidade.sys, "platform", "win32"):
            self.assertFalse(compatibilidade.eh_windows_10_ou_11())

    def test_apis_disponiveis_no_win10_e_11(self):
        esperadas = {
            "GetSystemMetrics", "EnumDisplayMonitors", "GetMonitorInfoW",
            "SetProcessDpiAwareness", "SetProcessDPIAware",
        }
        self.assertEqual(set(compatibilidade.APIS_SISTEMA), esperadas)
        self.assertTrue(all(
            dll in {"user32.dll", "shcore.dll"}
            for dll in compatibilidade.APIS_SISTEMA.values()
        ))


class TestHorarioDeBrasilia(unittest.TestCase):
    def test_fuso_utc_menos_tres(self):
        self.assertEqual(
            splash.FUSO_BRASILIA.utcoffset(datetime(2026, 12, 1)),
            timedelta(hours=-3),
        )

    def test_mensagem_apenas_23_a_25(self):
        fuso = splash.FUSO_BRASILIA
        self.assertFalse(
            splash.eh_epoca_natal(datetime(2026, 12, 22, 23, 59, tzinfo=fuso)))
        self.assertTrue(
            splash.eh_epoca_natal(datetime(2026, 12, 23, 0, 0, tzinfo=fuso)))
        self.assertTrue(
            splash.eh_epoca_natal(datetime(2026, 12, 25, 23, 0, tzinfo=fuso)))
        self.assertFalse(
            splash.eh_epoca_natal(datetime(2026, 12, 26, 0, 0, tzinfo=fuso)))
        self.assertFalse(
            splash.eh_epoca_natal(datetime(2026, 12, 31, 23, 0, tzinfo=fuso)))
        self.assertFalse(
            splash.eh_epoca_natal(datetime(2027, 1, 1, 0, 0, tzinfo=fuso)))

    def test_formato_da_contagem(self):
        fuso = splash.FUSO_BRASILIA
        self.assertEqual(
            splash.formatar_contagem(datetime(2026, 12, 1, 12, 0, tzinfo=fuso)),
            "21d 12h 00m 00s",
        )
        self.assertEqual(
            splash.formatar_contagem(
                datetime(2026, 12, 22, 23, 59, 59, tzinfo=fuso)),
            "00d 00h 00m 01s",
        )
        self.assertEqual(
            splash.formatar_contagem(datetime(2026, 12, 23, 0, 0, tzinfo=fuso)),
            "00d 00h 00m 00s",
        )

    def test_rollover_do_ano(self):
        fuso = splash.FUSO_BRASILIA
        alvo = splash.alvo_natal(datetime(2026, 12, 26, 0, 0, tzinfo=fuso))
        self.assertEqual((alvo.year, alvo.month, alvo.day), (2027, 12, 23))
        alvo = splash.alvo_natal(datetime(2027, 1, 5, tzinfo=fuso))
        self.assertEqual((alvo.year, alvo.month, alvo.day), (2027, 12, 23))
        self.assertEqual(
            splash.formatar_contagem(
                datetime(2026, 12, 26, 0, 0, tzinfo=fuso)),
            "362d 00h 00m 00s",
        )

    def test_alvo_futuro_para_arvore(self):
        fuso = splash.FUSO_BRASILIA
        alvo = splash.alvo_contagem_futura(
            datetime(2026, 12, 24, 10, 0, tzinfo=fuso))
        self.assertEqual((alvo.year, alvo.month, alvo.day), (2027, 12, 23))
        texto = splash.formatar_contagem(
            datetime(2026, 12, 24, 10, 0, tzinfo=fuso), futura=True)
        self.assertTrue(texto.startswith("363d"))

    def test_texto_da_arvore_no_periodo_natalino(self):
        fuso = splash.FUSO_BRASILIA
        with mock.patch.dict(os.environ, {"NATAL_DEBUG_MODO_NATAL": "0"}):
            self.assertEqual(
                splash.texto_contagem_arvore(
                    datetime(2026, 12, 22, 23, 59, 59, tzinfo=fuso)),
                "00d 00h 00m 01s",
            )
            self.assertEqual(
                splash.texto_contagem_arvore(
                    datetime(2026, 12, 23, 0, 0, tzinfo=fuso)),
                "FELIZ NATAL!",
            )
            self.assertEqual(
                splash.texto_contagem_arvore(
                    datetime(2026, 12, 25, 23, 59, 59, tzinfo=fuso)),
                "FELIZ NATAL!",
            )
            self.assertEqual(
                splash.texto_contagem_arvore(
                    datetime(2026, 12, 26, 0, 0, tzinfo=fuso)),
                "362d 00h 00m 00s",
            )

    def test_override_debug_do_modo_natal(self):
        fuso = splash.FUSO_BRASILIA
        antes = datetime(2026, 12, 22, 12, 0, tzinfo=fuso)
        with mock.patch.dict(os.environ, {"NATAL_DEBUG_MODO_NATAL": "1"}):
            self.assertTrue(splash.modo_natal_ativo(antes))
            self.assertEqual(
                splash.texto_contagem_arvore(antes), "FELIZ NATAL!")
        with mock.patch.dict(os.environ, {"NATAL_DEBUG_MODO_NATAL": "0"}):
            self.assertFalse(splash.modo_natal_ativo(antes))
            self.assertEqual(
                splash.texto_contagem_arvore(antes), "00d 12h 00m 00s")

    def test_janela_da_arvore_tem_espaco_para_contagem(self):
        self.assertEqual(app.dimensoes(1.0), (140, 235))


class TestPreferencias(unittest.TestCase):
    def setUp(self):
        self.temporario = tempfile.TemporaryDirectory()
        self.arquivo = Path(self.temporario.name) / "config.json"
        substituto = mock.patch.object(
            configuracao, "arquivo_preferencias", return_value=self.arquivo
        )
        substituto.start()
        self.addCleanup(substituto.stop)
        self.addCleanup(self.temporario.cleanup)

    def test_padroes_e_persistencia(self):
        self.assertTrue(configuracao.preferencia("autostart"))
        self.assertTrue(configuracao.preferencia("mostrar_contagem"))
        configuracao.definir_preferencia("autostart", False)
        configuracao.definir_preferencia("mostrar_contagem", False)
        self.assertFalse(configuracao.preferencia("autostart"))
        self.assertFalse(configuracao.preferencia("mostrar_contagem"))

    def test_primeira_execucao_liga_autostart(self):
        with mock.patch.object(configuracao, "ativar",
                               return_value=True) as ativar:
            configuracao.garantir_autostart_inicial(
                exe="C:/App/Natal_Guimepa.exe")
            ativar.assert_called_once()
        self.assertTrue(configuracao.preferencia("autostart"))

    def test_preferencia_desativada_nao_reativa(self):
        configuracao.definir_preferencia("autostart", False)
        with mock.patch.object(configuracao, "ativar",
                               return_value=True) as ativar:
            configuracao.garantir_autostart_inicial(
                exe="C:/App/Natal_Guimepa.exe")
            ativar.assert_not_called()

    def test_comando_em_desenvolvimento(self):
        with mock.patch.object(configuracao.sys, "argv",
                               ["C:/repo/arvore.py"]):
            comando = configuracao.comando_autostart()
        self.assertIn("--autostart", comando)
        self.assertIn("arvore.py", comando)

    def test_sincronizar_autostart_respeita_desativado(self):
        configuracao.definir_preferencia("autostart", False)
        with mock.patch.object(configuracao, "ativar") as ativar:
            configuracao.sincronizar_autostart()
            ativar.assert_not_called()
        configuracao.definir_preferencia("autostart", True)
        with mock.patch.object(configuracao, "ativar") as ativar:
            configuracao.sincronizar_autostart()
            ativar.assert_called_once()

    def test_url_do_release(self):
        self.assertIn("v1.2.1", atualizador.url_release("1.2.1"))


class TestFalhaDeAtualizacao(unittest.TestCase):
    def test_erro_http_e_reportado(self):
        falha = error.HTTPError("https://x", 404, "Not Found", None, None)
        with mock.patch.object(atualizador.urllib.request, "urlopen",
                               side_effect=falha):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertFalse(atualizador.baixar(
                    "https://x", Path(tmp) / "x.exe", "sha"))
        self.assertIn("HTTP 404", atualizador.ULTIMO_ERRO)

    def test_download_falho_retorna_false(self):
        with mock.patch.object(atualizador, "baixar", return_value=False):
            with tempfile.TemporaryDirectory() as tmp:
                resultado = atualizador.aplicar_atualizacao(
                    {"url": "https://x/exe", "sha256": "abc"},
                    exe_atual="C:/App/x.exe", diretorio_temp=tmp,
                )
        self.assertFalse(resultado)


class TestVerificacaoPeriodica(unittest.TestCase):
    class Stub:
        _verificar_periodicamente = app.ArvoreDeNatal._verificar_periodicamente
        _checar_em_secundario = app.ArvoreDeNatal._checar_em_secundario
        _sinalizar_atualizacao = app.ArvoreDeNatal._sinalizar_atualizacao
        _limpar_aviso = app.ArvoreDeNatal._limpar_aviso
        _oferecer_atualizacao = app.ArvoreDeNatal._oferecer_atualizacao

        def __init__(self):
            self.root = types.SimpleNamespace(after=mock.Mock())
            self.canvas = types.SimpleNamespace(itemconfig=mock.Mock())
            self.id_badge = 1
            self._dialogo_aberto = False
            self._verificando = False
            self._proxima_verificacao = 0
            self._info_atualizacao = None
            self.aviso_atualizacao = False
            self.fechar = mock.Mock()

    def test_intervalo_e_de_20_minutos(self):
        self.assertEqual(app.INTERVALO_VERIFICACAO_MS, 20 * 60 * 1000)

    def test_agenda_e_inicia_thread(self):
        alvo = self.Stub()
        with mock.patch.object(app.threading, "Thread") as thread:
            alvo._verificar_periodicamente()
            thread.assert_called_once()
            kwargs = thread.call_args.kwargs
            self.assertTrue(kwargs["daemon"])
        alvo.root.after.assert_called_once_with(
            app.INTERVALO_VERIFICACAO_MS, alvo._verificar_periodicamente
        )

    def test_dialogo_aberto_nao_inicia_thread(self):
        alvo = self.Stub()
        alvo._dialogo_aberto = True
        with mock.patch.object(app.threading, "Thread") as thread:
            alvo._verificar_periodicamente()
            thread.assert_not_called()

    def test_emblema_pisca_e_limpa(self):
        alvo = self.Stub()
        alvo._sinalizar_atualizacao({"versao": "1.2.4"})
        self.assertTrue(alvo.aviso_atualizacao)
        alvo.canvas.itemconfig.assert_called_with(1, state="normal")
        alvo._limpar_aviso()
        self.assertFalse(alvo.aviso_atualizacao)
        self.assertIsNone(alvo._info_atualizacao)
        alvo.canvas.itemconfig.assert_called_with(1, state="hidden")

    def test_recusa_tambem_apaga_emblema(self):
        alvo = self.Stub()
        alvo.aviso_atualizacao = True
        alvo._info_atualizacao = {"versao": "1.2.4"}
        with mock.patch.object(atualizador, "confirmar_atualizacao",
                               return_value=False):
            alvo._oferecer_atualizacao(
                {"versao": "1.2.4"}, ignorar_pausa=True)
        self.assertFalse(alvo.aviso_atualizacao)

    def test_atualizacao_automatica_sem_dialogo(self):
        alvo = self.Stub()
        info = {"versao": "1.2.5", "url": "https://x/exe", "sha256": "a"}
        with mock.patch.object(atualizador, "verificar_atualizacao",
                               return_value=info), \
             mock.patch.object(app, "atualizacao_automatica",
                               return_value=True), \
             mock.patch.object(atualizador, "aplicar_atualizacao",
                               return_value=True) as aplicar, \
             mock.patch.object(atualizador, "confirmar_atualizacao") as confirmar:
            alvo._checar_em_secundario()
            aplicar.assert_called_once_with(info)
            confirmar.assert_not_called()
        self.assertFalse(alvo._verificando)

    def test_modo_manual_nao_baixa(self):
        alvo = self.Stub()
        info = {"versao": "1.2.5", "url": "https://x/exe", "sha256": "a"}
        with mock.patch.object(atualizador, "verificar_atualizacao",
                               return_value=info), \
             mock.patch.object(app, "atualizacao_automatica",
                               return_value=False), \
             mock.patch.object(atualizador, "aplicar_atualizacao") as aplicar:
            alvo._checar_em_secundario()
            aplicar.assert_not_called()
        alvo.root.after.assert_any_call(0, mock.ANY)

    def test_recusa_suspende_por_uma_hora(self):
        alvo = self.Stub()
        alvo._proxima_verificacao = time.monotonic() + 100
        with mock.patch.object(atualizador, "confirmar_atualizacao",
                               return_value=False) as confirmar:
            alvo._oferecer_atualizacao({"versao": "1.2.3"})
            confirmar.assert_not_called()
            alvo._oferecer_atualizacao(
                {"versao": "1.2.3"}, ignorar_pausa=True)
            confirmar.assert_called_once()


class TestLayoutSplash(unittest.TestCase):
    def test_folga_entre_contagem_e_legenda(self):
        pos = splash.posicoes_texto(540, 80)
        self.assertAlmostEqual(pos["y_texto"], 512.0)
        self.assertAlmostEqual(pos["y_segunda"], 588.0)
        self.assertAlmostEqual(pos["y_legenda"], 676.0)
        folga = pos["y_legenda"] - pos["y_segunda"]
        self.assertGreaterEqual(folga, pos["tam_segunda"] * 1.1)

    def test_fonte_da_contagem_tem_minimo(self):
        self.assertEqual(splash.posicoes_texto(540, 40)["tam_segunda"], 34)

    def test_imagens_da_splash_usam_root_proprio(self):
        texto = (RAIZ / "splash_natal.py").read_text(encoding="utf-8")
        self.assertEqual(texto.count("tk.PhotoImage("), 2)
        self.assertEqual(texto.count("master=self.root"), 2)
        self.assertIn("def __init__(self, master=None, modo_natal=None):",
                      texto)
        self.assertLess(
            texto.index('self.root.bind("<Escape>"'),
            texto.index("self._desenhar_fundo()"),
        )


class TestMensagemEAtualizacao(unittest.TestCase):
    def test_hash_da_mensagem_e_valido(self):
        self.assertEqual(len(mensagem.MENSAGEM_HASH), 64)
        self.assertEqual(
            mensagem.MENSAGEM_HASH, construir.calcular_hash_mensagem())

    def test_splash_so_quando_mensagem_muda(self):
        self.assertFalse(app.deve_mostrar_splash(mensagem.MENSAGEM_HASH))
        self.assertTrue(app.deve_mostrar_splash("hash-antigo"))
        self.assertTrue(app.deve_mostrar_splash(None))

    def test_chave_da_splash_distingue_contagem_e_natal(self):
        fuso = splash.FUSO_BRASILIA
        with mock.patch.dict(os.environ, {"NATAL_DEBUG_MODO_NATAL": "0"}):
            contagem = app.chave_splash(
                datetime(2026, 12, 22, 12, 0, tzinfo=fuso))
            natal = app.chave_splash(
                datetime(2026, 12, 24, 12, 0, tzinfo=fuso))
        self.assertNotEqual(contagem, natal)
        self.assertTrue(contagem.startswith(mensagem.MENSAGEM_HASH + ":"))
        self.assertTrue(contagem.endswith(":contagem"))
        self.assertTrue(natal.endswith(":natal"))
        self.assertFalse(app.deve_mostrar_splash(contagem, contagem))
        self.assertTrue(app.deve_mostrar_splash(contagem, natal))

    def test_atualizacao_automatica_padrao_ligada(self):
        with mock.patch.object(configuracao, "preferencia",
                               return_value=False):
            self.assertTrue(app.atualizacao_automatica())
        with mock.patch.object(configuracao, "preferencia",
                               return_value=True):
            self.assertFalse(app.atualizacao_automatica())


class TestEscalaEEfeitos(unittest.TestCase):
    def test_visual_da_arvore_referencia(self):
        self.assertEqual(len(app.GUIRLANDAS), 3)
        self.assertEqual(app.LOGO_CONFIG_BASE, (116, 64))
        self.assertGreaterEqual(len(arvore_layout.BOLAS_BASE), 10)
        self.assertAlmostEqual(
            arvore_layout.ESTRELA_CENTRO_BASE[0], 70, delta=3)
        self.assertAlmostEqual(
            arvore_layout.ESTRELA_CENTRO_BASE[1], 23, delta=3)
        self.assertIn(app.AZUL_GUIMEPA, app.PALETA_LUZES)
        for escala, chave in app.CHAVES_ARVORE.items():
            dados = base64.b64decode(
                getattr(recursos, "ARVORE_{}".format(chave)))
            self.assertEqual(dados[:8], b"\x89PNG\r\n\x1a\n")
        texto = (RAIZ / "arvore_natal_guimepa.py").read_text(encoding="utf-8")
        self.assertIn("id_arte", texto)

    def test_dimensoes_por_escala(self):
        self.assertEqual(app.dimensoes(0.75), (105, 176))
        self.assertEqual(app.dimensoes(1.0), (140, 235))
        self.assertEqual(app.dimensoes(1.25), (175, 294))
        self.assertEqual(app.dimensoes(1.5), (210, 352))
        self.assertEqual(app.ESCALAS, (0.75, 1.0, 1.25, 1.5))

    def test_efeitos_criam_e_removem_itens(self):
        canvas = types.SimpleNamespace(
            create_image=mock.Mock(return_value=1),
            create_oval=mock.Mock(return_value=2),
            create_line=mock.Mock(return_value=3),
            coords=mock.Mock(), itemconfig=mock.Mock(),
            tag_lower=mock.Mock(), delete=mock.Mock(),
        )
        for nome in efeitos.NOMES:
            with self.subTest(efeito=nome):
                efeito = efeitos.criar_efeito(
                    nome, canvas, 140, 210,
                    imagem_factory=lambda _dados: object(),
                )
                self.assertIsNotNone(efeito)
                self.assertTrue(efeito.atualizar(0.1))
                efeito.destruir()
                canvas.delete.assert_called()
        self.assertIsNone(efeitos.criar_efeito(
            "inexistente", canvas, 140, 210,
            imagem_factory=lambda _dados: object(),
        ))

    def test_estrela_cai_rapido(self):
        canvas = types.SimpleNamespace(
            create_image=mock.Mock(return_value=1),
            create_line=mock.Mock(return_value=2),
            coords=mock.Mock(), tag_lower=mock.Mock(), delete=mock.Mock(),
        )
        estrela = efeitos.Estrela(
            canvas, 140, 210, imagem_factory=lambda _d: object())
        self.assertLessEqual(estrela.duracao, 2.0)

    def test_intervalo_dos_efeitos(self):
        self.assertEqual(app.INTERVALO_EFEITO_MIN_S, 45)
        self.assertEqual(app.INTERVALO_EFEITO_MAX_S, 90)
        self.assertEqual(app.MAX_EFEITOS, 2)


class TestPersonagensPorFoto(unittest.TestCase):
    def _face_sintetica(self):
        face = np.full((100, 100, 3), 180, dtype=np.uint8)
        face[5:30, 25:75] = (35, 35, 35)     # cabelo escuro em BGR
        face[45:65, 20:45] = (110, 150, 210)  # pele
        return face

    def test_cartoon_e_tracos_sao_locais(self):
        face = self._face_sintetica()
        cartoon = gerador.cartoonizar(face)
        self.assertIsInstance(cartoon, Image.Image)
        tracos = gerador.extrair_tracos(face)
        self.assertIn("pele", tracos)
        self.assertIn("cabelo", tracos)
        self.assertIn("barba", tracos)
        self.assertRegex(tracos["pele"], r"^#[0-9a-f]{6}$")

    def test_foto_muda_o_desenho_do_rosto(self):
        base = dict(gerador.TRAIT_PADRAO)
        procedural = gerador.desenhar_personagem(base)
        com_foto = dict(base)
        com_foto["_foto_rosto"] = Image.new(
            "RGBA", (64, 64), (10, 120, 200, 255))
        self.assertNotEqual(
            procedural.tobytes(),
            gerador.desenhar_personagem(com_foto).tobytes(),
        )

    def test_grupo_de_personagens_nunca_e_um(self):
        agendador = personagens_widget.AgendadorPersonagens(
            mock.Mock(), 140, 210, lambda valor: valor)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {
                    "NATAL_DEBUG_PERSONAGEM": "1077",
                    "LOCALAPPDATA": tmp}):
                grupo = agendador._escolher_grupo()
        self.assertEqual(len(grupo), 1)
        self.assertEqual(grupo[0], "1077")

    def test_ciclo_sem_repeticao_ate_esgotar(self):
        disponiveis = {str(i): {} for i in range(1, 7)}
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp}):
                agendador = personagens_widget.AgendadorPersonagens(
                    mock.Mock(), 140, 210, lambda valor: valor)
                with mock.patch.object(agendador, "personagens_disponiveis",
                                       return_value=disponiveis):
                    grupo1 = agendador._escolher_grupo()
                    grupo2 = agendador._escolher_grupo()
                    grupo3 = agendador._escolher_grupo()
                self.assertEqual(len(grupo1), 3)
                self.assertFalse(set(grupo1) & set(grupo2))
                self.assertEqual(len(grupo3), 3)

    def test_exibicao_no_chao_e_maior(self):
        self.assertEqual(personagens_widget.GRUPO_MAX, 3)
        self.assertGreaterEqual(personagens_widget.DURACAO_EXIBICAO_S, 6)
        self.assertEqual(personagens_widget.TAMANHO_SPRITE_BASE, 64)
        self.assertGreaterEqual(personagens_widget.LINHA_PISO_BASE, 170)

    def test_personagens_caminham_da_esquerda(self):
        self.assertGreater(personagens_widget.VELOCIDADE_CAMINHADA, 0)
        self.assertGreater(personagens_widget.ATRASO_ENTRE_PERSONAGENS, 0)
        self.assertEqual(personagens_widget.INTERVALO_MIN_S, 40)
        self.assertEqual(personagens_widget.INTERVALO_MAX_S, 80)

    def test_personagens_ficam_acima_das_luzes(self):
        texto = (RAIZ / "personagens_widget.py").read_text(encoding="utf-8")
        self.assertIn("tag_raise(self.item)", texto)
        self.assertIn('tag_lower(self.item, "controle")', texto)
        self.assertIn('canvas.tag_lower("luz", "personagem")', texto)
        self.assertIn('canvas.tag_raise("controle")', texto)

    def test_redesenhar_luzes_devolve_personagens_para_a_frente(self):
        alvo = types.SimpleNamespace(
            canvas=mock.Mock(),
            luzes=[1, 2, 3],
            _desenhar_luzes=mock.Mock(),
            _reposicionar_personagens=mock.Mock(),
        )
        app.ArvoreDeNatal._redesenhar_luzes(alvo)
        alvo.canvas.delete.assert_called_with("luz")
        alvo._desenhar_luzes.assert_called_once()
        alvo._reposicionar_personagens.assert_called_once_with()

    def test_reposicionar_personagens_ordena_o_canvas(self):
        canvas = mock.Mock()
        canvas.find_withtag.return_value = (7,)
        personagens_widget.reposicionar_personagens(canvas)
        canvas.tag_raise.assert_any_call("personagem")
        canvas.tag_lower.assert_called_once_with("luz", "personagem")
        canvas.tag_raise.assert_any_call("controle")

    def test_reposicionar_personagens_ignora_erro_do_canvas(self):
        canvas = mock.Mock()
        canvas.find_withtag.side_effect = __import__("tkinter").TclError("x")
        personagens_widget.reposicionar_personagens(canvas)

    def test_personagens_tem_pernas_nos_frames(self):
        imagem = gerador.desenhar_personagem(
            dict(gerador.TRAIT_PADRAO), "andando", 0)
        pixels = np.array(imagem.convert("RGB"))
        botas = np.all(pixels == np.array([38, 50, 56]), axis=2)
        self.assertTrue(botas.any())

    def test_configuracao_do_pisca_pisca(self):
        self.assertEqual(len(app.PADROES_LUZES), 5)
        self.assertNotIn("rena", efeitos.NOMES)
        self.assertEqual(set(app.VELOCIDADES_LUZES), {"lenta", "normal", "rapida"})
        self.assertEqual(set(app.PALETAS_LUZES),
                         {"natalina", "guimepa", "multicolorida"})
        self.assertEqual(set(app.INTENSIDADES_LUZES),
                         {"fraca", "normal", "forte"})
        self.assertGreater(app.VELOCIDADES_LUZES["rapida"],
                           app.VELOCIDADES_LUZES["lenta"] * 3)
        self.assertGreater(app.INTENSIDADES_LUZES["forte"],
                           app.INTENSIDADES_LUZES["fraca"])

    def test_nenhum_personagem_tem_cachecol(self):
        cadastros = gerenciador_personagens.carregar_manifesto()
        self.assertTrue(cadastros)
        for dados in cadastros.values():
            self.assertEqual(dados["traicos"].get("acessorio"), "none")

    def test_previa_do_gerenciador_usa_foto(self):
        dados = {
            "origem_face": "foto",
            "personagem_base": "antigo/personagem_v1.png",
            "animacoes": {"idle": {"diretorio": "1077/sprites/idle/"}},
        }
        relativo, rotulo = gerenciador_ui.GerenciadorUI.previa_do_personagem(
            None, dados)
        self.assertIn("frame_00.png", str(relativo))
        self.assertEqual(rotulo, "Prévia da foto")

    def test_sprites_externos_persistem(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp}):
                sprites_externos.salvar({"1077": {"idle": ["abc"]}})
                disponiveis = sprites_externos.disponiveis({"1": {}})
                self.assertIn("1077", disponiveis)
                self.assertEqual(disponiveis["1077"]["idle"], ["abc"])

    def test_tracos_da_foto_sem_rosto(self):
        with mock.patch.object(gerador, "extrair_face", return_value=None):
            self.assertIsNone(gerador.tracos_da_foto("foto.jpg"))


class TestLauncherDebug(unittest.TestCase):
    def test_opcoes_do_launcher(self):
        args = launcher_debug.parse_argumentos([
            "--efeito", "noel", "--escala", "1.5",
            "--posicao", "120,340", "--hud", "--sem-update", "--fps", "30",
            "--modo-natal",
        ])
        self.assertEqual(args.efeito, "noel")
        self.assertEqual(args.escala, "1.5")
        self.assertEqual(args.posicao, "120,340")
        self.assertTrue(args.hud)
        self.assertTrue(args.sem_update)
        self.assertEqual(args.fps, 30.0)
        self.assertTrue(args.modo_natal)

    def test_ambiente_e_configurado(self):
        args = launcher_debug.parse_argumentos([
            "--efeito", "todos", "--escala", "1", "--hud",
            "--forcar-splash", "--modo-natal", "--log", "C:/tmp/debug.log",
        ])
        with mock.patch.dict(os.environ, {}, clear=True):
            launcher_debug.configurar_ambiente(args)
            self.assertEqual(os.environ["NATAL_DEBUG_EFEITO"], "ciclo")
            self.assertEqual(os.environ["NATAL_DEBUG_ESCALA"], "1.0")
            self.assertEqual(os.environ["NATAL_DEBUG_HUD"], "1")
            self.assertEqual(os.environ["NATAL_DEBUG_FORCAR_SPLASH"], "1")
            self.assertEqual(os.environ["NATAL_DEBUG_MODO_NATAL"], "1")
            self.assertIn("debug.log", os.environ["NATAL_DEBUG_LOG"])

    def test_sprites_em_ascii(self):
        linhas = launcher_debug.sprite_em_ascii(recursos.SPRITE_NOEL)
        self.assertGreater(len(linhas), 5)
        self.assertTrue(all(isinstance(linha, str) for linha in linhas))
        self.assertTrue(any("#" in linha for linha in linhas))

    def test_menu_debug_apenas_no_modo_debug(self):
        with mock.patch.object(app.build_info, "DEBUG", False):
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertFalse(app.modo_debug())
                os.environ["NATAL_DEBUG"] = "1"
                self.assertTrue(app.modo_debug())
        with mock.patch.object(app.build_info, "DEBUG", True):
            self.assertTrue(app.modo_debug())

    def test_forcar_splash_usa_toplevel_da_arvore(self):
        alvo = types.SimpleNamespace(root=mock.Mock())
        with mock.patch.object(splash, "SplashNatal") as classe, \
                mock.patch.object(configuracao, "definir_preferencia") as salvar:
            app.ArvoreDeNatal._debug_forcar_splash(alvo)
        classe.assert_called_once_with(master=alvo.root)
        salvar.assert_called_once()
        self.assertIn("_splash_debug", vars(alvo))

    def test_forcar_splash_natalino_forca_modo_natal(self):
        alvo = types.SimpleNamespace(root=mock.Mock())
        with mock.patch.object(splash, "SplashNatal") as classe, \
                mock.patch.object(configuracao, "definir_preferencia"):
            app.ArvoreDeNatal._debug_forcar_splash(alvo, natal=True)
        classe.assert_called_once_with(master=alvo.root, modo_natal=True)

    def test_splash_aceita_modo_natal_explicito(self):
        texto = (RAIZ / "splash_natal.py").read_text(encoding="utf-8")
        self.assertIn("def __init__(self, master=None, modo_natal=None):",
                      texto)
        self.assertIn("modo_natal_ativo() if modo_natal is None",
                      texto)

    def test_assets_no_exe_sao_persistentes(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(gerenciador_personagens.sys, "frozen",
                                   True, create=True), \
                 mock.patch.object(gerenciador_personagens.sys, "_MEIPASS",
                                   str(RAIZ), create=True), \
                 mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp}):
                antigo = (Path(tmp) / "NatalGuimepa" / "assets"
                          / "personagens")
                antigo.mkdir(parents=True, exist_ok=True)
                (antigo / "manifest.json").write_text("{}", encoding="utf-8")
                (antigo / "seed_version.txt").write_text(
                    "antigo", encoding="utf-8")

                destino = gerenciador_personagens.raiz_assets()
                self.assertTrue((destino / "manifest.json").exists())
                cadastros = gerenciador_personagens.carregar_manifesto()
                self.assertEqual(len(cadastros), 34)
                self.assertTrue(
                    all(v.get("aprovado") for v in cadastros.values()))
                # Todo funcionário ativo com foto no ERP precisa de personagem.
                for employee_id in ("1099", "1040", "1135"):
                    self.assertIn(employee_id, cadastros)

    def test_splash_tem_botao_e_watchdog(self):
        texto = (RAIZ / "splash_natal.py").read_text(encoding="utf-8")
        self.assertIn("fechar_splash", texto)
        self.assertIn("after(15000", texto)
        self.assertIn("focus_force", texto)

    def test_menu_depurar_inclui_personagens(self):
        texto = (RAIZ / "arvore_natal_guimepa.py").read_text(encoding="utf-8")
        self.assertIn('label="Personagens"', texto)
        self.assertIn("_debug_abrir_gerenciador", texto)
        self.assertIn("_debug_forcar_personagem", texto)

    def test_build_debug_nao_toca_version_json(self):
        texto = (RAIZ / "construir.py").read_text(encoding="utf-8")
        self.assertIn('"--debug"', texto)
        self.assertIn("Natal_Guimepa_DEBUG.exe", texto)
        self.assertIn('"dist_debug"', texto)


class TestPersonagensProcedurais(unittest.TestCase):
    def test_geracao_deterministica_e_transparente(self):
        traicos = dict(gerador.TRAIT_PADRAO)
        traicos["_id"] = "1198"
        traicos["oculos"] = True
        imagem = gerador.desenhar_personagem(traicos, "idle", 0)
        self.assertEqual(imagem.mode, "RGBA")
        self.assertEqual(imagem.size, (128, 128))
        self.assertEqual(imagem.getpixel((0, 0))[3], 0)
        segunda = gerador.desenhar_personagem(traicos, "idle", 0)
        self.assertEqual(imagem.tobytes(), segunda.tobytes())

    def test_animacoes_e_quadros(self):
        traicos = dict(gerador.TRAIT_PADRAO)
        traicos["_id"] = "215"
        animacoes = gerador.gerar_animacoes("215", traicos)
        self.assertEqual(
            {nome: len(q) for nome, q in animacoes.items()},
            {"idle": 4, "acenando": 6, "andando": 6, "comemorando": 6},
        )

    def test_interpretacao_de_nome_de_arquivo(self):
        employee_id, nome = gerenciador.interpretar_nome(
            "1198_MATEUS_SEREDA_CUTAS.jpg")
        self.assertEqual(employee_id, "1198")
        self.assertEqual(nome, "Mateus Sereda Cutas")
        self.assertEqual(gerenciador.interpretar_nome("sem_id.jpg")[0], None)

    def test_importacao_nao_altera_originais(self):
        with tempfile.TemporaryDirectory() as tmp:
            origem = Path(tmp) / "fotos"
            origem.mkdir()
            arquivo = origem / "9999_TESTE_FUNcionario.jpg"
            arquivo.write_bytes(b"conteudo falso")
            antes = arquivo.read_bytes()
            fotos = gerenciador.listar_fotos(origem)
            self.assertEqual(len(fotos), 1)
            self.assertEqual(fotos[0]["employee_id"], "9999")
            self.assertEqual(arquivo.read_bytes(), antes)

    def test_ciclo_de_aprovacao_com_assets_temporarios(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with mock.patch.object(gerenciador, "ASSETS", base), \
                 mock.patch.object(gerenciador, "MANIFESTO",
                                   base / "manifest.json"):
                foto = base / "origem.jpg"
                foto.write_bytes(b"x")
                gerenciador.cadastrar("9999", "Teste", [foto])
                gerenciador.atualizar_traicos("9999", {"oculos": True})
                gerenciador.gerar_base("9999")
                self.assertFalse(gerenciador.obter("9999")["aprovado"])
                self.assertIsNone(gerenciador.gerar_animacoes("9999"))
                gerenciador.aprovar("9999", True)
                animacoes = gerenciador.gerar_animacoes("9999")
                self.assertEqual(set(animacoes), set(gerador.ANIMACOES))
                self.assertTrue(gerenciador.aprovados())

    def test_agendador_sem_personagens(self):
        canvas = types.SimpleNamespace(
            create_image=mock.Mock(return_value=1),
            itemconfig=mock.Mock(), delete=mock.Mock(),
            tag_lower=mock.Mock(),
        )
        agendador = personagens_widget.AgendadorPersonagens(
            canvas, 140, 210, lambda v: v)
        agendador.atualizar(0.1)
        self.assertEqual(agendador.ativos, [])


class TestEmbalagem(unittest.TestCase):
    def test_logos_embutidas_sao_png(self):
        self.assertEqual(
            base64.b64decode(recursos.LOGO_40)[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(
            base64.b64decode(recursos.LOGO_160)[:8], b"\x89PNG\r\n\x1a\n")

    def test_build_sem_upx_e_com_metadados(self):
        texto = (RAIZ / "construir.py").read_text(encoding="utf-8")
        self.assertIn('"--noupx"', texto)
        self.assertIn('"--version-file"', texto)
        posicao = texto.index('if debug and (PASTA / "assets").exists():')
        self.assertIn('"--add-data"', texto[posicao:])

    def test_engrenagem_fica_abaixo_do_fechar(self):
        texto = (RAIZ / "arvore_natal_guimepa.py").read_text(encoding="utf-8")
        self.assertIn("gx, gy = p(128), p(32)", texto)
        self.assertIn("p(121), p(5), p(135), p(19)", texto)


class TestSomenteBibliotecaPadrao(unittest.TestCase):
    PERMITIDAS = {
        "json", "math", "random", "sys", "os", "shutil", "time", "threading",
        "ssl", "certifi",
        "base64", "recursos", "mensagem", "efeitos", "hud_debug",
        "personagens_widget", "sprites_externos", "arvore_layout", "build_info",
        "gerenciador_personagens",
        "gerenciador_ui", "recursos_personagens", "construir", "importlib",
        "tkinter",
        "functools",
        "datetime",
        "pathlib", "hashlib", "subprocess", "tempfile", "urllib",
        "platform", "winreg", "ctypes", "re", "atualizador", "configuracao",
        "compatibilidade", "splash_natal", "unittest", "ast", "io",
        "webbrowser", "comandos_remotos", "paho",
    }

    def test_imports_dos_modulos_de_execucao(self):
        arquivos = (
            "arvore_natal_guimepa.py", "splash_natal.py", "atualizador.py",
            "configuracao.py", "compatibilidade.py", "recursos.py",
            "mensagem.py", "efeitos.py",
        )
        for nome in arquivos:
            with self.subTest(arquivo=nome):
                arvore = ast.parse((RAIZ / nome).read_text(encoding="utf-8"))
                for no in ast.walk(arvore):
                    if isinstance(no, ast.Import):
                        modulos = [a.name for a in no.names]
                    elif isinstance(no, ast.ImportFrom) and no.level == 0:
                        modulos = [no.module or ""]
                    else:
                        continue
                    for modulo in modulos:
                        raiz = modulo.split(".")[0]
                        self.assertIn(raiz, self.PERMITIDAS)


class TestComandosRemotos(unittest.TestCase):
    """Canal de comandos ao vivo (debug), testado sem rede."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._env = mock.patch.dict(os.environ, {"LOCALAPPDATA": self._tmp.name})
        self._env.start()
        self.addCleanup(self._env.stop)
        self.addCleanup(self._tmp.cleanup)

    def test_acao_invalida_e_rejeitada(self):
        self.assertIsNone(comandos_remotos.validar(
            json.dumps({"id": "1", "acao": "apagar_tudo", "valor": "x"})))

    def test_json_invalido_e_rejeitado(self):
        self.assertIsNone(comandos_remotos.validar("isto nao e json"))
        self.assertIsNone(comandos_remotos.validar("[1, 2, 3]"))

    def test_comando_valido_e_aceito(self):
        comando = comandos_remotos.validar(json.dumps({
            "id": "abc-1", "acao": "mensagem", "valor": "Feliz Natal",
            "criado_em": time.time(),
        }))
        self.assertIsNotNone(comando)
        self.assertEqual(comando["acao"], "mensagem")
        self.assertEqual(comando["valor"], "Feliz Natal")

    def test_comando_expirado_e_rejeitado(self):
        self.assertIsNone(comandos_remotos.validar(json.dumps({
            "id": "abc-2", "acao": "mensagem", "valor": "x",
            "expira_em": time.time() - 10,
        })))

    def test_id_repetido_e_ignorado(self):
        comandos_remotos.marcar_id("abc-3")
        self.assertIsNone(comandos_remotos.validar(json.dumps({
            "id": "abc-3", "acao": "mensagem", "valor": "x",
        })))

    def test_topico_persiste_o_token(self):
        primeiro = comandos_remotos.topico()
        self.assertEqual(primeiro, comandos_remotos.topico())
        self.assertTrue(primeiro.endswith("/comandos"))

    def test_publicar_monta_payload_valido(self):
        cliente = mock.Mock()
        with mock.patch.object(comandos_remotos, "novo_cliente",
                               return_value=cliente), \
                mock.patch.object(comandos_remotos.time, "sleep"):
            dados = comandos_remotos.publicar("luzes", "corrido")
        self.assertEqual(dados["acao"], "luzes")
        self.assertEqual(dados["valor"], "corrido")
        self.assertGreater(dados["expira_em"], time.time())
        cliente.publish.assert_called_once()
        cliente.connect.assert_called_once()

    def test_publicar_rejeita_acao_desconhecida(self):
        with self.assertRaises(ValueError):
            comandos_remotos.publicar("apagar_tudo", "x")

    def test_escuta_aplica_apenas_comandos_validos(self):
        recebidos = []

        class MensagemFalsa:
            def __init__(self, payload):
                self.payload = payload

        class ClienteFalso:
            def __init__(self):
                self.on_connect = None
                self.on_message = None
                self.inscritos = []

            def connect(self, *_args, **_kwargs):
                return 0

            def subscribe(self, topico):
                self.inscritos.append(topico)

            def loop_forever(self):
                self.on_connect(self, None, None, 0, None)
                # comando válido, repetido e inválido
                self.on_message(self, None, MensagemFalsa(json.dumps({
                    "id": "cmd-1", "acao": "luzes", "valor": "corrido",
                }).encode("utf-8")))
                self.on_message(self, None, MensagemFalsa(json.dumps({
                    "id": "cmd-1", "acao": "luzes", "valor": "corrido",
                }).encode("utf-8")))
                self.on_message(self, None, MensagemFalsa(b"lixo"))

        cliente = ClienteFalso()
        with mock.patch.object(comandos_remotos, "novo_cliente",
                               return_value=cliente):
            comandos_remotos.escutar(
                lambda acao, valor: recebidos.append((acao, valor)),
                reconectar=False)
        self.assertEqual(recebidos, [("luzes", "corrido")])
        self.assertTrue(cliente.inscritos)

    def test_acoes_publicas_sao_conhecidas(self):
        self.assertEqual(
            tuple(launcher_debug.ACOES_COMANDO),
            tuple(comandos_remotos.acoes_disponiveis()))


if __name__ == "__main__":
    unittest.main()
