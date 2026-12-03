"""Interface Tkinter do gerenciador de personagens natalinos."""

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

import gerador_personagens as gerador
import gerenciador_personagens as gerenciador

RAIZ = Path(__file__).resolve().parent


class GerenciadorUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Gerenciador de Personagens - Natal Guimepa")
        self.root.geometry("980x640")
        self.selecionado = None
        self.fila = []
        self._construir()
        self.atualizar_lista()

    def _construir(self):
        principal = ttk.Frame(self.root, padding=8)
        principal.pack(fill="both", expand=True)

        colunas = ("id", "nome", "status", "aprovado")
        self.arvore = ttk.Treeview(
            principal, columns=colunas, show="headings", height=16)
        for coluna, titulo, largura in (
            ("id", "ID", 80), ("nome", "Nome", 300),
            ("status", "Status", 180), ("aprovado", "Aprovado", 90),
        ):
            self.arvore.heading(coluna, text=titulo)
            self.arvore.column(coluna, width=largura)
        self.arvore.pack(side="left", fill="both", expand=True)
        self.arvore.bind("<<TreeviewSelect>>", self._ao_selecionar)

        painel = ttk.Frame(principal, padding=8)
        painel.pack(side="right", fill="both")

        self.preview_foto = ttk.Label(painel, text="Sem foto", anchor="center")
        self.preview_foto.pack(fill="both", pady=4)

        self.rotulo_previa = ttk.Label(painel, text="Prévia", anchor="center")
        self.rotulo_previa.pack(fill="x")

        self.preview = ttk.Label(painel, text="Sem prévia", anchor="center")
        self.preview.pack(fill="both", pady=4)

        formulario = ttk.LabelFrame(painel, text="Traços do personagem", padding=8)
        formulario.pack(fill="x", pady=6)
        self.campos = {}
        linhas = (
            ("Nome", "nome", "entry"),
            ("Pele", "pele", "cor"),
            ("Cabelo", "cabelo", "cor"),
            ("Estilo cabelo", "estilo_cabelo", gerador.ESTILOS_CABELO),
            ("Barba", "barba", gerador.BARBAS),
            ("Óculos", "oculos", "bool"),
            ("Acessório", "acessorio", gerador.ACESSORIOS),
            ("Camisa", "camisa", "cor"),
            ("Gorro", "gorro", "cor"),
        )
        for indice, (rotulo, chave, tipo) in enumerate(linhas):
            ttk.Label(formulario, text=rotulo).grid(row=indice, column=0,
                                                    sticky="w", pady=2)
            if isinstance(tipo, tuple):
                widget = ttk.Combobox(formulario, values=tipo, state="readonly")
                widget.set(tipo[0])
            elif tipo == "bool":
                widget = ttk.Combobox(formulario, values=("False", "True"),
                                      state="readonly")
                widget.set("False")
            else:
                widget = ttk.Entry(formulario)
                widget.insert(0, gerador.TRAIT_PADRAO.get(chave, ""))
            widget.grid(row=indice, column=1, sticky="ew", pady=2)
            self.campos[chave] = widget
        formulario.columnconfigure(1, weight=1)

        botoes = ttk.Frame(painel)
        botoes.pack(fill="x", pady=6)
        acoes = (
            ("Importar fotos", self.importar_fotos),
            ("Salvar traços", self.salvar_tracos),
            ("Gerar personagem", self.gerar_personagem),
            ("Gerar da foto", self.gerar_da_foto),
            ("Aprovar", lambda: self.aprovar(True)),
            ("Rejeitar", lambda: self.aprovar(False)),
            ("Gerar animações", self.gerar_animacoes),
            ("Abrir pasta", self.abrir_pasta),
            ("Atualizar", self.atualizar_tudo),
            ("Sincronizar assets", self.sincronizar_assets),
        )
        for indice, (texto, comando) in enumerate(acoes):
            ttk.Button(botoes, text=texto, command=comando).grid(
                row=indice // 2, column=indice % 2,
                sticky="ew", padx=2, pady=2)
        botoes.columnconfigure(0, weight=1)
        botoes.columnconfigure(1, weight=1)

        self.status = ttk.Label(self.root, text="Pronto", anchor="w")
        self.status.pack(fill="x", side="bottom")

    def _ocupado(self, funcao, ao_concluir=None):
        def executar():
            try:
                resultado = funcao()
            except Exception as exc:  # noqa: BLE001 - interface de ferramenta
                resultado = exc

            def finalizar():
                if isinstance(resultado, Exception):
                    messagebox.showerror("Erro", str(resultado))
                elif ao_concluir:
                    ao_concluir(resultado)
                self.status.config(text="Pronto")

            self.root.after(0, finalizar)

        self.status.config(text="Processando...")
        threading.Thread(target=executar, daemon=True).start()

    def atualizar_lista(self, manter=None):
        self.arvore.delete(*self.arvore.get_children())
        for employee_id, dados in sorted(gerenciador.carregar_manifesto().items()):
            self.arvore.insert("", "end", iid=employee_id, values=(
                employee_id, dados.get("nome", ""), dados.get("status", ""),
                "Sim" if dados.get("aprovado") else "Não",
            ))
        if manter and self.arvore.exists(manter):
            self.arvore.selection_set(manter)

    def sincronizar_assets(self):
        caminho = gerenciador.sincronizar_assets(forcar=True)
        self.atualizar_tudo()
        messagebox.showinfo(
            "Assets", "Assets sincronizados em:\n{}".format(caminho))

    def atualizar_tudo(self):
        """Recarrega lista, campos e prévia sem fechar a janela."""
        self.atualizar_lista(self.selecionado)
        if self.selecionado:
            self._ao_selecionar()
        self.status.config(text="Lista e prévia atualizadas")

    def _ao_selecionar(self, _evento=None):
        selecao = self.arvore.selection()
        if not selecao:
            return
        self.selecionado = selecao[0]
        dados = gerenciador.obter(self.selecionado)
        if not dados:
            return
        traicos = dados.get("traicos", {})
        for chave, widget in self.campos.items():
            valor = dados.get("nome", "") if chave == "nome" else traicos.get(chave, "")
            if isinstance(widget, ttk.Combobox):
                widget.set(str(valor))
            else:
                widget.delete(0, "end")
                widget.insert(0, str(valor))
        relativo, rotulo = self.previa_do_personagem(dados)
        self.rotulo_previa.config(text=rotulo)
        self.mostrar_previa(relativo)
        self.mostrar_foto(self.selecionado)

    def previa_do_personagem(self, dados):
        """Prefere o frame gerado da foto ao personagem-base procedural."""
        animacoes = dados.get("animacoes") or {}
        if dados.get("origem_face") == "foto" and "idle" in animacoes:
            diretorio = animacoes["idle"].get("diretorio")
            if diretorio:
                return (str(Path(diretorio) / "frame_00.png"),
                        "Prévia da foto")
        return dados.get("personagem_base"), "Prévia base (procedural)"

    def mostrar_previa(self, relativo):
        if not relativo:
            self.preview.config(text="Sem prévia", image="")
            return
        caminho = gerenciador.raiz_assets() / relativo
        if not caminho.exists():
            self.preview.config(text="Prévia não encontrada", image="")
            return
        imagem = Image.open(caminho).convert("RGBA")
        imagem.thumbnail((220, 220))
        copia = ImageTk.PhotoImage(imagem)
        self.preview.config(image=copia, text="")
        self.preview.image = copia

    def tracos_do_formulario(self):
        resultado = {}
        for chave, widget in self.campos.items():
            if chave == "nome":
                continue
            valor = widget.get()
            resultado[chave] = (valor == "True") if chave == "oculos" else valor
        return resultado

    def importar_fotos(self):
        pasta = filedialog.askdirectory(
            title="Pasta de fotografias",
            initialdir=str(gerenciador.ORIGEM_FOTOS),
        )
        if not pasta:
            return

        def trabalho():
            fotos = gerenciador.listar_fotos(pasta)
            grupos = gerenciador.agrupar_por_id(fotos)
            for employee_id, itens in grupos.items():
                if employee_id == "sem_id":
                    continue
                gerenciador.cadastrar(
                    employee_id, itens[0]["nome"],
                    [f["arquivo"] for f in itens],
                )
            return len(grupos)

        self._ocupado(trabalho,
                      lambda total: (self.atualizar_lista(),
                                     messagebox.showinfo(
                                         "Importação",
                                         "{} funcionário(s) processado(s).".format(total))))

    def salvar_tracos(self):
        if not self.selecionado:
            messagebox.showwarning("Atenção", "Selecione um funcionário.")
            return
        gerenciador.atualizar_traicos(self.selecionado,
                                      self.tracos_do_formulario())
        self.atualizar_lista(self.selecionado)

    def gerar_personagem(self):
        if not self.selecionado:
            messagebox.showwarning("Atenção", "Selecione um funcionário.")
            return
        gerenciador.atualizar_traicos(self.selecionado,
                                      self.tracos_do_formulario())

        def trabalho():
            return gerenciador.gerar_base(self.selecionado)

        def concluido(caminho):
            self.atualizar_lista(self.selecionado)
            self.mostrar_previa(str(caminho.relative_to(
                gerenciador.raiz_assets())).replace("\\", "/"))

        self._ocupado(trabalho, concluido)

    def mostrar_foto(self, employee_id):
        dados = gerenciador.obter(employee_id) or {}
        fotos = dados.get("fotos") or []
        if not fotos:
            self.preview_foto.config(text="Sem foto", image="")
            return
        caminho = (
            gerenciador.raiz_assets() / str(employee_id) / "fotos" / fotos[0]
        )
        if not caminho.exists():
            self.preview_foto.config(text="Foto não encontrada", image="")
            return
        imagem = Image.open(caminho).convert("RGB")
        imagem.thumbnail((220, 130))
        copia = ImageTk.PhotoImage(imagem)
        self.preview_foto.config(image=copia, text="")
        self.preview_foto.image = copia

    def gerar_da_foto(self):
        if not self.selecionado:
            messagebox.showwarning("Atenção", "Selecione um funcionário.")
            return

        def trabalho():
            return gerenciador.gerar_a_partir_foto(self.selecionado)

        def concluido(registro):
            if not registro:
                messagebox.showinfo(
                    "Foto", "Nenhum rosto detectado nessa foto.")
                return
            self.atualizar_lista(self.selecionado)
            import sprites_externos
            sprites_externos.salvar(gerenciador.sprites_em_base64())
            dados = gerenciador.obter(self.selecionado) or {}
            relativo, rotulo = self.previa_do_personagem(dados)
            self.rotulo_previa.config(text=rotulo)
            self.mostrar_previa(relativo)

        self._ocupado(trabalho, concluido)

    def aprovar(self, aprovado):
        if not self.selecionado:
            messagebox.showwarning("Atenção", "Selecione um funcionário.")
            return
        gerenciador.aprovar(self.selecionado, aprovado)
        self.atualizar_lista(self.selecionado)

    def gerar_animacoes(self):
        if not self.selecionado:
            messagebox.showwarning("Atenção", "Selecione um funcionário.")
            return

        def trabalho():
            return gerenciador.gerar_animacoes(self.selecionado)

        def concluido(resultado):
            self.atualizar_lista(self.selecionado)
            if resultado:
                dados = gerenciador.obter(self.selecionado) or {}
                relativo, rotulo = self.previa_do_personagem(dados)
                self.rotulo_previa.config(text=rotulo)
                self.mostrar_previa(relativo)
            messagebox.showinfo(
                "Animações",
                "Animações geradas com sucesso." if resultado else
                "Aprove o personagem-base antes de gerar animações.")

        self._ocupado(trabalho, concluido)

    def abrir_pasta(self):
        if not self.selecionado:
            return
        pasta = gerenciador.pasta_funcionario(self.selecionado)
        pasta.mkdir(parents=True, exist_ok=True)
        import os
        os.startfile(str(pasta))


def main():
    root = tk.Tk()
    GerenciadorUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
