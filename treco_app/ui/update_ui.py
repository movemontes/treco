"""Aviso de versão nova e a troca do app."""
import threading
import webbrowser

from ..core.log import log_error
from ..modules import updater
from ..version import VERSION
from .pixel import AMBER, BLUE, DARK, INK, RED
from .tool_dialogs import ToolDialog
from .welcome import wrap


def short_notes(body):
    """Só a parte do idioma do app (entre <!-- pt --> e <!-- /pt -->), sem os símbolos de formatação."""
    import re
    from ..core.i18n import english
    lang = "en" if english() else "pt"
    match = re.search(rf"<!--\s*{lang}\s*-->(.*?)<!--\s*/{lang}\s*-->", body, re.S)
    text = match.group(1) if match else re.sub(r"<!--.*?-->", "", body, flags=re.S)
    text = re.sub(r"[*#`>]", "", text)
    return re.sub(r"(^|\n)\s*-\s+", r"\1• ", text).strip()


class UpdateDialog(ToolDialog):
    def __init__(self, app, info, state="offer"):
        super().__init__(app, "Atualização", 300, 150)
        self.info = info or {}
        self.state, self.progress, self.error = state, 0.0, None
        self.host.frame()

    def found(self, info):
        """Resposta do GitHub chegou (procura feita pelo menu)."""
        if info:
            self.info, self.state = info, "offer"
        else:
            self.state = "latest"
        self.host.invalidate()

    def body(self, ui):
        g = ui.g
        x, y = 16, 26
        if self.state in ("checking", "latest", "offline"):  # procura pelo menu: sempre mostra uma resposta
            title = {"checking": "Procurando versão nova…", "latest": "Você já tem a versão mais nova",
                     "offline": "Não consegui ver se tem versão nova"}[self.state]
            g.text(x, y, title, RED if self.state == "offline" else BLUE, True, 1.1)
            g.text(x, y + 20, f"Você tem a versão {VERSION}.", DARK)
            if self.state == "offline":
                for i, part in enumerate(wrap("Confira a internet. Se tiver um firewall (como o LuLu), libere o Treco nele.",
                                              self.dw - 2 * x)[:3]):
                    g.text(x, y + 38 + i * 12, part, DARK)
            if self.state != "checking":
                ui.button("ok", self.dw - 86, self.dh - 30, 70, 17, "OK", on=self.close, tone=BLUE, bold=True)
            return
        g.text(x, y, f"Treco {self.info['version']} saiu!", BLUE, True, 1.25)
        y += 20
        g.text(x, y, f"Você tem a versão {VERSION}.", DARK)
        y += 16
        notes = " ".join(short_notes(self.info.get("notes", "")).split())[:160]
        for part in wrap(notes, self.dw - 2 * x)[:3]:
            g.text(x, y, part, DARK)
            y += 12
        by = self.dh - 30
        right = self.dw - 126, by, 108, 17
        if self.state == "downloading":
            g.rect(x, by + 4, self.dw - 2 * x, 9, line=INK)
            g.rect(x + 1, by + 5, int((self.dw - 2 * x - 2) * self.progress), 7, fill=BLUE)
            g.text(x, by - 14, "Baixando… o Treco vai fechar e abrir de novo sozinho.", DARK)
            return
        if self.state == "error":
            g.text(x, by - 14, self.error or "Não deu certo", RED)
        ui.button("later", x, by, 90, 17, "Agora não", on=self.close)
        if updater.can_install() and self.info.get("download"):
            ui.button("go", *right, "Atualizar", on=self.start, tone=AMBER, bold=True)
        else:
            ui.button("go", *right, "Baixar", on=self.open_page, tone=AMBER, bold=True)

    def open_page(self):
        webbrowser.open(self.info.get("download") or self.info.get("page"))
        self.close()

    def start(self):
        self.state = "downloading"
        self.host.invalidate()

        def work():
            try:
                dmg = updater.download(self.info["download"], lambda v: self.ui_call(setattr, self, "progress", v))
                updater.install(dmg)
                self.ui_call(self.app.quit)
            except Exception as error:
                log_error("atualizar", error)
                self.ui_call(self.failed, str(error))
        threading.Thread(target=work, daemon=True).start()

    def failed(self, message):
        self.state, self.error = "error", ("Não consegui atualizar: " + message)[:60]


def check(app, manual=False):
    """Confere em segundo plano. manual=True avisa também quando não há nada novo."""
    if not updater.configured():
        if manual:
            app.say("Atualização ainda não configurada")
        return

    # pelo menu: a janela abre na hora ("Procurando…") e mostra a resposta, mesmo com o Treco escondido
    dialog = UpdateDialog(app, None, "checking") if manual else None

    def answer(info, failed=False):
        if dialog is None:
            if info:
                UpdateDialog(app, info)
            return
        try:
            if failed:
                dialog.state = "offline"
                dialog.host.invalidate()
            else:
                dialog.found(info)
        except Exception:
            pass  # a pessoa já fechou a janela

    def work():
        try:
            info = updater.latest()
            updater.mark_checked()
        except Exception as error:
            log_error("procurar atualização", error)
            app.root.after(0, lambda: answer(None, True))
            return
        app.root.after(0, lambda: answer(info))
    threading.Thread(target=work, daemon=True).start()


def check_later(app):
    """Ao abrir: confere uma vez por dia, sem atrapalhar."""
    if updater.due():
        app.root.after(6000, lambda: check(app))
