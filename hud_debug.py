"""Painel de estado para builds e execuções de debug (F9 mostra/oculta)."""

import os
import tkinter as tk

import atualizador
import mensagem


def instalar(app):
    """Cria o HUD sobre a janela da aplicação; retorna o Toplevel."""
    janela = tk.Toplevel(app.root)
    janela.title("Debug - Natal Guimepa")
    janela.attributes("-topmost", True)
    janela.geometry("270x130+20+20")

    valor = tk.StringVar()
    rotulo = tk.Label(
        janela, textvariable=valor, justify="left", anchor="nw",
        font=("Consolas", 9), bg="#0B1F33", fg="#8FD9FF", padx=8, pady=8,
    )
    rotulo.pack(fill="both", expand=True)

    visivel = [True]

    def alternar(_evento=None):
        visivel[0] = not visivel[0]
        if visivel[0]:
            janela.deiconify()
        else:
            janela.withdraw()

    app.root.bind("<F9>", alternar)
    janela.bind("<F9>", alternar)

    def atualizar():
        linhas = (
            "versao      {}".format(atualizador.VERSAO_LOCAL),
            "escala      {}".format(app.escala),
            "janela      {}x{}".format(app.largura, app.altura),
            "fps         {:.0f}".format(1000 / app.intervalo_ms),
            "efeitos     {} (ligados={})".format(
                len(app.efeitos), app.mostrar_efeitos),
            "contagem    {}".format(app.mostrar_contagem),
            "update      {}".format(
                "pendente" if app.aviso_atualizacao else "em dia"),
            "msg hash    {}".format(mensagem.MENSAGEM_HASH[:8]),
            "F9          mostrar/ocultar",
        )
        valor.set("\n".join(linhas))
        janela.after(500, atualizar)

    atualizar()
    return janela
