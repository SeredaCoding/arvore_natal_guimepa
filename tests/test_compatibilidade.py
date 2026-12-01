"""Testes unitários de compatibilidade Windows 10 / Windows 11.

Executar: python -m unittest discover -s tests -v
"""

import ast
import base64
import hashlib
import io
import json
import sys
import time
import types
from datetime import datetime, timedelta
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib import error

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import atualizador  # noqa: E402
import compatibilidade  # noqa: E402
import configuracao  # noqa: E402
import construir  # noqa: E402
import mensagem  # noqa: E402
import recursos  # noqa: E402
import splash_natal as splash  # noqa: E402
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

    def test_janela_da_arvore_tem_espaco_para_contagem(self):
        self.assertEqual(app.ALTURA, 210)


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


class TestMensagemEAtualizacao(unittest.TestCase):
    def test_hash_da_mensagem_e_valido(self):
        self.assertEqual(len(mensagem.MENSAGEM_HASH), 64)
        self.assertEqual(
            mensagem.MENSAGEM_HASH, construir.calcular_hash_mensagem())

    def test_splash_so_quando_mensagem_muda(self):
        self.assertFalse(app.deve_mostrar_splash(mensagem.MENSAGEM_HASH))
        self.assertTrue(app.deve_mostrar_splash("hash-antigo"))
        self.assertTrue(app.deve_mostrar_splash(None))

    def test_atualizacao_automatica_padrao_ligada(self):
        with mock.patch.object(configuracao, "preferencia",
                               return_value=False):
            self.assertTrue(app.atualizacao_automatica())
        with mock.patch.object(configuracao, "preferencia",
                               return_value=True):
            self.assertFalse(app.atualizacao_automatica())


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
        self.assertNotIn('"--add-data"', texto)

    def test_engrenagem_fica_abaixo_do_fechar(self):
        texto = (RAIZ / "arvore_natal_guimepa.py").read_text(encoding="utf-8")
        self.assertIn("gx, gy = 128, 32", texto)
        self.assertIn("121, 5, 135, 19", texto)


class TestSomenteBibliotecaPadrao(unittest.TestCase):
    PERMITIDAS = {
        "json", "math", "random", "sys", "os", "shutil", "time", "threading",
        "base64", "recursos", "mensagem", "tkinter",
        "functools",
        "datetime",
        "pathlib", "hashlib", "subprocess", "tempfile", "urllib",
        "platform", "winreg", "ctypes", "re", "atualizador", "configuracao",
        "compatibilidade", "splash_natal", "unittest", "ast", "io",
        "webbrowser",
    }

    def test_imports_dos_modulos_de_execucao(self):
        arquivos = (
            "arvore_natal_guimepa.py", "splash_natal.py", "atualizador.py",
            "configuracao.py", "compatibilidade.py", "recursos.py",
            "mensagem.py",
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


if __name__ == "__main__":
    unittest.main()
