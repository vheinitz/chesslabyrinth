#!/usr/bin/env python3
"""
Окно для генератора шахматных лабиринтов (labyrinth.py).

Запуск:  python3 labyrinth_gui.py
Нужны те же пакеты, что и для labyrinth.py (chess, плюс pypdf + rsvg-convert или fpdf2).
На Windows rsvg-convert обычно нет - тогда PDF делает fpdf2 (pip install chess fpdf2).
Язык окна и листа выбирается вверху (русский, Deutsch, English).
"""
import os
import queue
import random
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import labyrinth as L

LANG_NAMES = [("Русский", "ru"), ("Deutsch", "de"), ("English", "en")]
PIECE_CODES = ["mix", "Q", "R", "B", "N"]
GOAL_CODES = ["check", "square"]

UI = {
    "ru": dict(
        lang="Язык", piece="Фигура", pieces=["Вперемешку", "Ферзь", "Ладья", "Слон", "Конь"],
        moves="Число ходов", lo="от", hi="до", enemies="Максимум чёрных фигур", count="Количество задач",
        goal="Цель", goals=["Шах королю", "До кружка"], captures="Брать фигуры",
        captures_box="можно брать незащищённые", seed="Номер листа", seed_hint="пусто - случайный",
        title="Заголовок листа", out="Сохранить PDF", create="Создать PDF", ready="Готово к работе",
        building="Строю задачу 1 …", progress="Задача {i} из {n}: {nota}", writing=" - пишу PDF …",
        done="Готово: {out}  (номер листа {seed})", error="Ошибка",
        bad_moves="Число ходов: «от» должно быть не больше «до»", no_out="Укажи, куда сохранить PDF",
    ),
    "de": dict(
        lang="Sprache", piece="Figur", pieces=["Gemischt", "Dame", "Turm", "Läufer", "Springer"],
        moves="Anzahl Züge", lo="von", hi="bis", enemies="Max. schwarze Figuren", count="Anzahl Aufgaben",
        goal="Ziel", goals=["Schach dem König", "Zum Kreis"], captures="Schlagen",
        captures_box="ungedeckte Figuren dürfen geschlagen werden", seed="Blattnummer",
        seed_hint="leer = zufällig", title="Blatttitel", out="PDF speichern", create="PDF erstellen",
        ready="Bereit", building="Erzeuge Aufgabe 1 …", progress="Aufgabe {i} von {n}: {nota}",
        writing=" – schreibe PDF …", done="Fertig: {out}  (Blattnummer {seed})", error="Fehler",
        bad_moves="Anzahl Züge: „von“ darf nicht größer als „bis“ sein", no_out="Bitte Speicherort angeben",
    ),
    "en": dict(
        lang="Language", piece="Piece", pieces=["Mixed", "Queen", "Rook", "Bishop", "Knight"],
        moves="Number of moves", lo="from", hi="to", enemies="Max. black pieces", count="Number of puzzles",
        goal="Goal", goals=["Check the king", "Reach the circle"], captures="Captures",
        captures_box="unprotected pieces may be captured", seed="Sheet number", seed_hint="empty = random",
        title="Sheet title", out="Save PDF to", create="Create PDF", ready="Ready",
        building="Building puzzle 1 …", progress="Puzzle {i} of {n}: {nota}", writing=" – writing PDF …",
        done="Done: {out}  (sheet number {seed})", error="Error",
        bad_moves="Number of moves: “from” must not exceed “to”", no_out="Please choose where to save the PDF",
    ),
}
DEFAULT_TITLES = {L.TEXTS[k]["title"] for k in L.LANGS}


def open_file(path):
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606 - открыть готовый PDF в программе по умолчанию
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


class App(tk.Tk):
    def __init__(self, lang="ru"):
        super().__init__()
        self.resizable(False, False)
        self.events = queue.Queue()   # сообщения из рабочего потока
        self.worker = None
        self.lang = lang

        # значения хранятся как коды/индексы, чтобы переживать смену языка
        self.lang_name = tk.StringVar(value=dict((c, n) for n, c in LANG_NAMES)[lang])
        self.piece = tk.StringVar()
        self.moves_lo = tk.IntVar(value=3)
        self.moves_hi = tk.IntVar(value=5)
        self.enemies = tk.IntVar(value=6)
        self.count = tk.IntVar(value=12)
        self.goal = tk.StringVar()
        self.captures = tk.BooleanVar(value=True)
        self.seed = tk.StringVar(value="")
        self.sheet_title = tk.StringVar(value=L.TEXTS[lang]["title"])
        self.out = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "labyrinth.pdf"))
        self.status = tk.StringVar()
        self.frame = None
        self.build(piece_idx=0, goal_idx=0)
        self.after(100, self.poll)

    @property
    def t(self):
        return UI[self.lang]

    def build(self, piece_idx, goal_idx):
        t = self.t
        self.title(L.TEXTS[self.lang]["title"])
        if self.frame:
            self.frame.destroy()
        f = self.frame = ttk.Frame(self, padding=12)
        f.grid(sticky="nsew")
        self.piece.set(t["pieces"][piece_idx])
        self.goal.set(t["goals"][goal_idx])
        busy = self.worker is not None and self.worker.is_alive()
        if not busy:
            self.status.set(t["ready"])
        row = 0

        def label(text):
            ttk.Label(f, text=text).grid(row=row, column=0, sticky="w", pady=3, padx=(0, 10))

        label(t["lang"])
        cb = ttk.Combobox(f, textvariable=self.lang_name, values=[n for n, _ in LANG_NAMES],
                          state="readonly", width=16)
        cb.grid(row=row, column=1, columnspan=3, sticky="w")
        cb.bind("<<ComboboxSelected>>", self.change_lang)
        row += 1
        label(t["piece"])
        self.piece_cb = ttk.Combobox(f, textvariable=self.piece, values=t["pieces"], state="readonly", width=16)
        self.piece_cb.grid(row=row, column=1, columnspan=3, sticky="w")
        row += 1
        label(t["moves"])
        ttk.Label(f, text=t["lo"]).grid(row=row, column=1, sticky="w")
        ttk.Spinbox(f, from_=1, to=8, textvariable=self.moves_lo, width=4).grid(row=row, column=1, sticky="e")
        ttk.Label(f, text=t["hi"]).grid(row=row, column=2, sticky="w", padx=(10, 0))
        ttk.Spinbox(f, from_=1, to=8, textvariable=self.moves_hi, width=4).grid(row=row, column=3, sticky="w")
        row += 1
        label(t["enemies"])
        ttk.Spinbox(f, from_=2, to=12, textvariable=self.enemies, width=4).grid(row=row, column=1, sticky="w")
        row += 1
        label(t["count"])
        ttk.Spinbox(f, from_=1, to=60, textvariable=self.count, width=4).grid(row=row, column=1, sticky="w")
        row += 1
        label(t["goal"])
        self.goal_cb = ttk.Combobox(f, textvariable=self.goal, values=t["goals"], state="readonly", width=16)
        self.goal_cb.grid(row=row, column=1, columnspan=3, sticky="w")
        row += 1
        label(t["captures"])
        ttk.Checkbutton(f, text=t["captures_box"], variable=self.captures).grid(
            row=row, column=1, columnspan=4, sticky="w")
        row += 1
        label(t["seed"])
        ttk.Entry(f, textvariable=self.seed, width=10).grid(row=row, column=1, sticky="w")
        ttk.Label(f, text=t["seed_hint"], foreground="#666").grid(row=row, column=2, columnspan=3,
                                                                  sticky="w", padx=(10, 0))
        row += 1
        label(t["title"])
        ttk.Entry(f, textvariable=self.sheet_title, width=36).grid(row=row, column=1, columnspan=3, sticky="we")
        row += 1
        label(t["out"])
        ttk.Entry(f, textvariable=self.out, width=36).grid(row=row, column=1, columnspan=3, sticky="we")
        ttk.Button(f, text="…", width=3, command=self.choose_out).grid(row=row, column=4, padx=(4, 0))
        row += 1
        self.button = ttk.Button(f, text=t["create"], command=self.start)
        self.button.grid(row=row, column=0, columnspan=5, pady=(12, 6), sticky="we")
        if busy:
            self.button.state(["disabled"])
        row += 1
        self.bar = ttk.Progressbar(f, mode="determinate")
        self.bar.grid(row=row, column=0, columnspan=5, sticky="we")
        row += 1
        ttk.Label(f, textvariable=self.status, foreground="#333").grid(row=row, column=0, columnspan=5,
                                                                      sticky="w", pady=(6, 0))

    def change_lang(self, _event=None):
        new = dict(LANG_NAMES)[self.lang_name.get()]
        if new == self.lang:
            return
        piece_idx, goal_idx = self.piece_cb.current(), self.goal_cb.current()
        if self.sheet_title.get().strip() in DEFAULT_TITLES:   # свой заголовок не трогаем
            self.sheet_title.set(L.TEXTS[new]["title"])
        self.lang = new
        self.build(piece_idx, goal_idx)

    def choose_out(self):
        path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                            initialfile=os.path.basename(self.out.get()),
                                            initialdir=os.path.dirname(self.out.get()) or None)
        if path:
            self.out.set(path)

    def params(self):
        lo, hi = int(self.moves_lo.get()), int(self.moves_hi.get())
        if lo < 1 or hi < lo:
            raise ValueError(self.t["bad_moves"])
        seed = self.seed.get().strip()
        return dict(
            piece=PIECE_CODES[self.piece_cb.current()],
            moves=(lo, hi),
            enemies=int(self.enemies.get()),
            count=int(self.count.get()),
            goal=GOAL_CODES[self.goal_cb.current()],
            captures=bool(self.captures.get()),
            seed=int(seed) if seed else random.randrange(1, 1000000),  # номер, чтобы повторить лист
            title=self.sheet_title.get().strip() or L.TEXTS[self.lang]["title"],
            out=self.out.get().strip(),
            lang=self.lang,
        )

    def start(self):
        try:
            p = self.params()
        except (ValueError, tk.TclError) as e:
            messagebox.showerror(L.TEXTS[self.lang]["title"], str(e))
            return
        if not p["out"]:
            messagebox.showerror(L.TEXTS[self.lang]["title"], self.t["no_out"])
            return
        self.button.state(["disabled"])
        self.bar.configure(maximum=p["count"], value=0)
        self.status.set(self.t["building"])

        def progress(i, count, pz):
            self.events.put(("progress", i, count, L.notation(pz, p["lang"])))

        def run():
            try:
                L.make_sheet(progress=progress, **p)
                self.events.put(("done", p["out"], p["seed"]))
            except Exception as e:  # ошибку показываем в окне, а не в консоли
                self.events.put(("error", str(e)))

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def poll(self):
        t = self.t
        try:
            while True:
                ev = self.events.get_nowait()
                if ev[0] == "progress":
                    _, i, count, nota = ev
                    self.bar.configure(maximum=count, value=i)
                    self.status.set(t["progress"].format(i=i, n=count, nota=nota)
                                    + ("" if i < count else t["writing"]))
                elif ev[0] == "done":
                    self.button.state(["!disabled"])
                    self.status.set(t["done"].format(out=ev[1], seed=ev[2]))
                    try:
                        open_file(ev[1])
                    except OSError:
                        pass
                else:
                    self.button.state(["!disabled"])
                    self.status.set(t["error"])
                    messagebox.showerror(L.TEXTS[self.lang]["title"], ev[1])
        except queue.Empty:
            pass
        self.after(100, self.poll)


if __name__ == "__main__":
    App().mainloop()
