# Árvore de Natal Guimepa

Widget de Natal animado para Windows 10/11, em arquivo único executável.

## Executar

Dê duplo clique em `Natal_Guimepa.exe` (em `dist/`). Ele:

1. verifica atualizações no GitHub (sem rede, segue normalmente);
2. mostra a animação "Feliz Natal Guimepa" nos dois monitores;
3. abre a árvore no canto inferior direito, sempre na frente das janelas.

A árvore pode ser **arrastada** para qualquer monitor. Botões:

- **×** (canto superior direito): fechar
- **engrenagem** (canto superior esquerdo): menu com
  - Iniciar com o Windows (liga/desliga)
  - Verificar atualizações agora
  - Fechar

Atalhos: `ESC` ou botão direito fecham a árvore.

## Gerar o executável

Requer Python 3.13 e PyInstaller:

```
python -m pip install pyinstaller
python construir.py
```

O script gera `dist/Natal_Guimepa.exe`, calcula o SHA256 e atualiza o
`version.json`. O exe contém Python, Tkinter e as imagens — não exige
instalação alguma no computador do usuário.

## Testes de compatibilidade (Win 10 / Win 11)

```
python -m unittest discover -s tests -v
```

Cobrem: comparação de versões, manifesto/download com SHA256, registro
`HKCU\Run` (Win 10 e 11), atraso no autostart, APIs do sistema usadas e
ausência de dependências de terceiros no runtime.

## Publicar uma versão

Veja [PUBLICAR.md](PUBLICAR.md).
