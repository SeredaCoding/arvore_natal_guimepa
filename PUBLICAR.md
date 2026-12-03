# Como publicar uma versão

1. Rode `python construir.py`. Isso gera `dist/Natal_Guimepa.exe` e grava o
   `version.json` com a versão, a URL do asset e o SHA256 corretos.
2. Faça commit e push do `version.json` (e dos fontes alterados).
3. No site do GitHub, abra o repo → **Releases** → **Draft a new release**:
   - Tag: `v1.2.9` ( igual ao campo `versao` do `version.json` )
   - Título: `Natal Guimepa 1.2.9`
   - Anexe `dist_release/Natal_Guimepa.exe` como asset
     (o nome do asset precisa ser `Natal_Guimepa.exe`)
   - Publique o Release
4. Ao abrir o programa, a checagem verá a versão nova e atualizará
   automaticamente (a menos que o usuário tenha desativado isso no menu).

Para versões futuras: bump de `VERSAO` em `construir.py` e em
`atualizador.py` (`VERSAO_LOCAL`), gere o exe, atualize o `version.json` e
crie o Release com a tag correspondente.

Se o Release ainda não existir, a checagem falha silenciosamente e o
programa abre normalmente.

Variável de ambiente `NATAL_SEM_UPDATE=1` pula a checagem (diagnóstico).
