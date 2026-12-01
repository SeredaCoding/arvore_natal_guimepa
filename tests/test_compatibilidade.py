"""Testes unitários de compatibilidade Windows 10 / Windows 11.

Executar: python -m unittest discover -s tests -v
"""

import ast
import hashlib
import io
import json
import sys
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
        with mock.patch.object(atualizador.urllib.request, "urlopen",
                               side_effect=error.URLError("sem rede")):
            self.assertIsNone(atualizador.verificar_atualizacao())

    def test_json_invalido(self):
        with mock.patch.object(atualizador.urllib.request, "urlopen",
                               return_value=RespostaFalsa(b"{ invalido")):
            self.assertIsNone(atualizador.verificar_atualizacao())

    def test_manifesto_valido(self):
        dados = json.dumps(manifesto(), ensure_ascii=False).encode("utf-8")
        with mock.patch.object(atualizador.urllib.request, "urlopen",
                               return_value=RespostaFalsa(dados)):
            info = atualizador.verificar_atualizacao()
        self.assertEqual(info["versao"], versao_relativa(1))
        self.assertEqual(info["sha256"], "abc123")

    def test_url_http_e_rejeitada(self):
        dados = json.dumps(manifesto(url="http://inseguro/x.exe")).encode()
        with mock.patch.object(atualizador.urllib.request, "urlopen",
                               return_value=RespostaFalsa(dados)):
            self.assertIsNone(atualizador.verificar_atualizacao())

    def test_versao_igual_nao_gera_atualizacao(self):
        dados = json.dumps(manifesto(versao_relativa(0))).encode()
        with mock.patch.object(atualizador.urllib.request, "urlopen",
                               return_value=RespostaFalsa(dados)):
            self.assertIsNone(atualizador.verificar_atualizacao())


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

    def test_script_do_atualizador(self):
        texto = atualizador.gerar_script_atualizador(
            "C:/temp/novo.exe", "C:/App/Natal_Guimepa.exe",
            "C:/temp/atualizar.vbs",
        )
        self.assertIn("WScript.Sleep 1500", texto)
        self.assertIn("C:/temp/novo.exe", texto)
        self.assertIn("C:/App/Natal_Guimepa.exe", texto)
        self.assertIn("fso.CopyFile", texto)
        self.assertIn("ws.Run", texto)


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

    def test_mensagem_so_no_dia_23(self):
        fuso = splash.FUSO_BRASILIA
        self.assertFalse(
            splash.eh_epoca_natal(datetime(2026, 12, 22, 23, 59, tzinfo=fuso)))
        self.assertTrue(
            splash.eh_epoca_natal(datetime(2026, 12, 23, 0, 0, tzinfo=fuso)))
        self.assertTrue(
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

    def test_alvo_ano_seguinte(self):
        alvo = splash.alvo_natal(datetime(2027, 1, 5, tzinfo=splash.FUSO_BRASILIA))
        self.assertEqual((alvo.year, alvo.month, alvo.day), (2027, 12, 23))


class TestSomenteBibliotecaPadrao(unittest.TestCase):
    PERMITIDAS = {
        "json", "math", "random", "sys", "os", "time", "tkinter", "functools",
        "datetime",
        "pathlib", "hashlib", "subprocess", "tempfile", "urllib",
        "platform", "winreg", "ctypes", "re", "atualizador", "configuracao",
        "compatibilidade", "splash_natal", "unittest", "ast", "io",
    }

    def test_imports_dos_modulos_de_execucao(self):
        arquivos = (
            "arvore_natal_guimepa.py", "splash_natal.py", "atualizador.py",
            "configuracao.py", "compatibilidade.py",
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
