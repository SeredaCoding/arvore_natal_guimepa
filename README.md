# Natal Guimepa

Widget de Natal animado para Windows 10 e Windows 11, distribuído como **um único executável**.
Exibe uma animação de abertura temática, uma árvore flutuante sempre no topo e uma contagem
regressiva até o Natal — com atualização automática pelo GitHub.

---

## Visão geral

| Item | Detalhe |
| --- | --- |
| Versão atual | **1.2.10** |
| Plataformas | Windows 10 e Windows 11 (x64) |
| Executável | `Natal_Guimepa.exe` (arquivo único, ~11,6 MB) |
| Dependências no usuário | Nenhuma — Python, Tkinter e imagens estão embutidos |
| Atualização | Automática, via GitHub Releases + API do GitHub |
| Fuso horário | America/São Paulo (UTC−3, sem horário de verão) |

---

## Funcionalidades

- **Abertura temática**: animação "Feliz Natal Guimepa" ou contagem regressiva viva,
  dependendo da data. A mensagem viaja suavemente entre todos os monitores conectados.
- **Regra de exibição**: de **23 a 25 de dezembro** a mensagem é "Feliz Natal";
  nos demais dias aparece a contagem até o próximo dia 23. Após 25/12 o alvo passa
  automaticamente para o ano seguinte.
- **Hash da mensagem**: a introdução só é exibida quando seu conteúdo muda. Atualizações
  que alteram apenas código não repetem a animação.
- **Árvore flutuante**: sempre acima das outras janelas, com fundo transparente,
  luzes coloridas, neve, presentes e o logo Guimepa.
- **Contagem na árvore**: faixa legível abaixo dos presentes, atualizada a cada segundo,
  com opção para ocultar.
- **Reposicionável**: arraste com o botão esquerdo para qualquer monitor; a posição é
  lembrada entre execuções.
- **Início automático**: ativado por padrão no registro do usuário (`HKCU\Run`), sem
  exigir administrador, com opção de desativar no menu.
- **Atualização automática**: verificação na abertura e a cada 20 minutos. Se houver
  versão nova, o download é validado por SHA256 e a nova versão é lançada sem intervenção.
  O badge na engrenagem sinaliza falhas ou atualizações pendentes quando o modo automático
  está desativado.
- **Leveza**: animação a 10 fps, cores pré-calculadas em cache e imagens embutidas em base64.

---

## Instalação e uso

1. Baixe `Natal_Guimepa.exe` na seção
   [Releases](https://github.com/SeredaCoding/arvore_natal_guimepa/releases/latest).
2. Execute o arquivo. Não é necessário instalar Python nem bibliotecas adicionais.
3. Na primeira execução, o Windows pode exibir o aviso do SmartScreen por se tratar de
   um executável ainda sem assinatura digital. Em **Mais informações → Executar assim mesmo**
   para liberar o programa.

### Controles

| Ação | Como fazer |
| --- | --- |
| Fechar | Botão **×** no canto superior direito, `ESC` ou botão direito do mouse |
| Mover | Arraste com o botão esquerdo em qualquer área livre |
| Configurações | Botão de **engrenagem** abaixo do × |
| Verificar atualização | Engrenagem → "Verificar atualizações agora" |

### Menu de configurações

- Iniciar com o Windows
- Mostrar contagem abaixo da árvore
- Desativar atualização automática (desmarcado por padrão)
- Atualização disponível (quando houver)
- Verificar atualizações agora
- Fechar

As preferências ficam em `%USERPROFILE%\.natal_guimepa_config.json`.

---

## Atualizações

O aplicativo consulta `version.json` pela **API do GitHub** (com `Cache-Control: no-cache`),
usando o conteúdo bruto apenas como fallback. Isso evita atrasos do CDN do GitHub.

O manifesto contém:

```json
{
  "versao": "1.2.10",
  "mensagem_hash": "<sha256 do conteúdo da mensagem inicial>",
  "notas": "...",
  "windows": {
    "url": "https://github.com/.../releases/download/v1.2.10/Natal_Guimepa.exe",
    "sha256": "<sha256 do executável>"
  }
}
```

O download só é aplicado quando o SHA256 confere. Se falhar, a versão atual permanece
em execução e o badge de atualização é acionado.

---

## Compilação

Requisitos: Python 3.13 e PyInstaller.

```powershell
python -m pip install pyinstaller
python construir.py dist_v126
```

O script:

- gera `Natal_Guimepa.exe` com `--onefile --noconsole --noupx`;
- embute as logos em base64 (`recursos.py`) e o hash da mensagem (`mensagem.py`);
- grava metadados de versão no executável (produto, empresa e `FileVersion`);
- calcula o SHA256 e atualiza `version.json`.

Para publicar, consulte [PUBLICAR.md](PUBLICAR.md). O versionamento segue incremento
de patch (`1.2.9` → `1.2.10`).

---

## Testes

```powershell
python -m unittest discover -s tests -v
```

A suíte cobre compatibilidade Windows 10/11, registro de inicialização, preferências,
fuso de Brasília e virada de ano, formatação da contagem, layout da splash, hash da
mensagem, atualização automática, validação SHA256 e uso exclusivo da biblioteca padrão.

### Teste em modo debug

```powershell
python debug.py --modo-natal --forcar-splash --hud --sem-update
```

Fora de época, `--modo-natal` força a splash e a faixa da árvore em modo Natal.
O menu **Depurar → Forçar splash natalino** reabre a splash de Natal sem reiniciar
o aplicativo; **Depurar → Forçar splash** usa o modo da data atual.

Para gerar o executável de debug (não altera o `version.json`):

```powershell
python construir.py --debug
.\dist_debug\Natal_Guimepa_DEBUG.exe
```

---

## Estrutura

| Arquivo | Responsabilidade |
| --- | --- |
| `arvore_natal_guimepa.py` | Árvore, interface, preferências e ciclo de vida |
| `splash_natal.py` | Animação de abertura e contagem regressiva |
| `atualizador.py` | Checagem, download, SHA256 e lançamento da nova versão |
| `configuracao.py` | Autostart e preferências do usuário |
| `compatibilidade.py` | Detecção de Windows 10/11 e APIs do sistema |
| `recursos.py` | Logos embutidas em base64 |
| `mensagem.py` | Hash do conteúdo da mensagem inicial |
| `construir.py` | Geração do executável e do `version.json` |
| `tests/` | Testes unitários de compatibilidade e comportamento |

---

## Gerenciador de personagens (procedural)

Os personagens são desenhados **por código**, com Pillow — sem provedores de IA,
sem custos externos e sem envio de fotografias.

```powershell
python gerenciador_ui.py
```

Fluxo: importar fotografias da pasta configurada → cadastrar funcionário →
preencher traços (cabelo, barba, óculos, acessórios, cores) → gerar personagem-base
→ aprovar → gerar animações (`idle`, `acenando`, `andando`, `comemorando`) → o
manifesto é atualizado automaticamente.

- `assets/personagens/manifest.json`: cadastro central.
- Fotografias e PNGs gerados ficam em pastas ignoradas pelo Git.
- Na compilação, os sprites aprovados viram base64 em `recursos_personagens.py`.
- O widget exibe personagens aprovados ocasionalmente; a opção
  "Mostrar personagens aprovados" no menu da engrenagem liga/desliga.
- Para testar no widget: `NATAL_DEBUG_PERSONAGEM=<id>`.

Fontes e detalhes: [PUBLICAR.md](PUBLICAR.md).

## Segurança

O executável é distribuído sem assinatura digital. O aviso do SmartScreen é esperado
até que o arquivo ganhe reputação ou seja assinado com certificado Authenticode.
Nenhuma credencial é embutida no binário; a comunicação usa apenas HTTPS com o repositório
oficial `SeredaCoding/arvore_natal_guimepa`.
