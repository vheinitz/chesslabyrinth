#!/usr/bin/env python3
"""
Окно для генератора шахматных лабиринтов (labyrinth.py).

Запуск:  python3 labyrinth_gui.py
Нужны те же пакеты, что и для labyrinth.py (chess, плюс pypdf + rsvg-convert или fpdf2).
На Windows rsvg-convert обычно нет - тогда PDF делает fpdf2 (pip install chess fpdf2).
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

PIECES = [("Вперемешку", "mix"), ("Ферзь", "Q"), ("Ладья", "R"), ("Слон", "B"), ("Конь", "N")]
GOALS = [("Шах королю", "check"), ("До кружка", "square")]


def open_file(path):
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606 - открыть готовый PDF в программе по умолчанию
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Шахматный лабиринт")
        self.resizable(False, False)
        self.events = queue.Queue()   # сообщения из рабочего потока
        self.worker = None

        self.piece = tk.StringVar(value=PIECES[0][0])
        self.moves_lo = tk.IntVar(value=3)
        self.moves_hi = tk.IntVar(value=5)
        self.enemies = tk.IntVar(value=6)
        self.count = tk.IntVar(value=12)
        self.goal = tk.StringVar(value=GOALS[0][0])
        self.captures = tk.BooleanVar(value=True)
        self.seed = tk.StringVar(value="")
        self.sheet_title = tk.StringVar(value="Шахматный лабиринт")
        self.out = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "labyrinth.pdf"))
        self.status = tk.StringVar(value="Готово к работе")

        f = ttk.Frame(self, padding=12)
        f.grid(sticky="nsew")
        row = 0

        def label(text):
            ttk.Label(f, text=text).grid(row=row, column=0, sticky="w", pady=3, padx=(0, 10))

        label("Фигура")
        ttk.Combobox(f, textvariable=self.piece, values=[p[0] for p in PIECES], state="readonly",
                     width=16).grid(row=row, column=1, columnspan=3, sticky="w")
        row += 1
        label("Число ходов")
        ttk.Label(f, text="от").grid(row=row, column=1, sticky="w")
        ttk.Spinbox(f, from_=1, to=8, textvariable=self.moves_lo, width=4).grid(row=row, column=1, sticky="e")
        ttk.Label(f, text="до").grid(row=row, column=2, sticky="w", padx=(10, 0))
        ttk.Spinbox(f, from_=1, to=8, textvariable=self.moves_hi, width=4).grid(row=row, column=3, sticky="w")
        row += 1
        label("Максимум чёрных фигур")
        ttk.Spinbox(f, from_=2, to=12, textvariable=self.enemies, width=4).grid(row=row, column=1, sticky="w")
        row += 1
        label("Количество задач")
        ttk.Spinbox(f, from_=1, to=60, textvariable=self.count, width=4).grid(row=row, column=1, sticky="w")
        row += 1
        label("Цель")
        ttk.Combobox(f, textvariable=self.goal, values=[g[0] for g in GOALS], state="readonly",
                     width=16).grid(row=row, column=1, columnspan=3, sticky="w")
        row += 1
        label("Брать фигуры")
        ttk.Checkbutton(f, text="можно брать незащищённые", variable=self.captures).grid(
            row=row, column=1, columnspan=3, sticky="w")
        row += 1
        label("Номер листа (seed)")
        ttk.Entry(f, textvariable=self.seed, width=10).grid(row=row, column=1, sticky="w")
        ttk.Label(f, text="пусто - случайный", foreground="#666").grid(row=row, column=2, columnspan=2,
                                                                      sticky="w", padx=(10, 0))
        row += 1
        label("Заголовок листа")
        ttk.Entry(f, textvariable=self.sheet_title, width=36).grid(row=row, column=1, columnspan=3, sticky="we")
        row += 1
        label("Сохранить PDF")
        ttk.Entry(f, textvariable=self.out, width=36).grid(row=row, column=1, columnspan=3, sticky="we")
        ttk.Button(f, text="…", width=3, command=self.choose_out).grid(row=row, column=4, padx=(4, 0))
        row += 1
        self.button = ttk.Button(f, text="Создать PDF", command=self.start)
        self.button.grid(row=row, column=0, columnspan=5, pady=(12, 6), sticky="we")
        row += 1
        self.bar = ttk.Progressbar(f, mode="determinate")
        self.bar.grid(row=row, column=0, columnspan=5, sticky="we")
        row += 1
        ttk.Label(f, textvariable=self.status, foreground="#333").grid(row=row, column=0, columnspan=5,
                                                                      sticky="w", pady=(6, 0))
        self.after(100, self.poll)

    def choose_out(self):
        path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                            initialfile=os.path.basename(self.out.get()),
                                            initialdir=os.path.dirname(self.out.get()) or None)
        if path:
            self.out.set(path)

    def params(self):
        lo, hi = int(self.moves_lo.get()), int(self.moves_hi.get())
        if lo < 1 or hi < lo:
            raise ValueError("Число ходов: «от» должно быть не больше «до»")
        seed = self.seed.get().strip()
        return dict(
            piece=dict(PIECES)[self.piece.get()],
            moves=(lo, hi),
            enemies=int(self.enemies.get()),
            count=int(self.count.get()),
            goal=dict(GOALS)[self.goal.get()],
            captures=bool(self.captures.get()),
            seed=int(seed) if seed else random.randrange(1, 1000000),  # номер, чтобы повторить лист
            title=self.sheet_title.get().strip() or "Шахматный лабиринт",
            out=self.out.get().strip(),
        )

    def start(self):
        try:
            p = self.params()
        except (ValueError, tk.TclError) as e:
            messagebox.showerror("Шахматный лабиринт", str(e))
            return
        if not p["out"]:
            messagebox.showerror("Шахматный лабиринт", "Укажи, куда сохранить PDF")
            return
        self.button.state(["disabled"])
        self.bar.configure(maximum=p["count"], value=0)
        self.status.set("Строю задачу 1 …")

        def progress(i, count, pz):
            self.events.put(("progress", i, count, L.notation(pz)))

        def run():
            try:
                L.make_sheet(progress=progress, **p)
                self.events.put(("done", p["out"], p["seed"]))
            except Exception as e:  # ошибку показываем в окне, а не в консоли
                self.events.put(("error", str(e)))

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                if ev[0] == "progress":
                    _, i, count, nota = ev
                    self.bar.configure(value=i)
                    self.status.set(f"Задача {i} из {count}: {nota}"
                                    + ("" if i < count else " - пишу PDF …"))
                elif ev[0] == "done":
                    self.button.state(["!disabled"])
                    self.status.set(f"Готово: {ev[1]}  (номер листа {ev[2]})")
                    try:
                        open_file(ev[1])
                    except OSError:
                        pass
                else:
                    self.button.state(["!disabled"])
                    self.status.set("Ошибка")
                    messagebox.showerror("Шахматный лабиринт", ev[1])
        except queue.Empty:
            pass
        self.after(100, self.poll)


if __name__ == "__main__":
    App().mainloop()
