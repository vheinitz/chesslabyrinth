#!/usr/bin/env python3
"""
Генератор шахматных лабиринтов (листы для печати, PDF).

Правила задачи:
  * У белых одна фигура: ферзь (Q), ладья (R), слон (B) или конь (N).
  * У чёрных король и несколько неподвижных фигур. Чёрные не ходят.
  * Цель: дать шах чёрному королю (или дойти до отмеченной клетки, --goal square).
  * Нельзя вставать на поле, которое бьёт чёрная фигура.
  * Брать можно, но только незащищённую фигуру. После взятия она исчезает.
    С --captures no брать нельзя: на клетки с чёрными фигурами вставать нельзя.
  * Минимальное число ходов задаётся (--moves), а путь такой длины единственный.
  * Каждая чёрная фигура нужна: лишние генератор убирает сам.

Пример:
  python3 labyrinth.py --piece N --moves 4 --enemies 6 --count 12 --out kon.pdf
  python3 labyrinth.py --piece mix --moves 3 --count 12
  python3 labyrinth.py --piece R --moves 3-5 --captures no
  python3 labyrinth.py --lang de --piece B --moves 3 --count 6

PDF: если есть утилита rsvg-convert (Linux), используется она, иначе пакет fpdf2
(pip install fpdf2) - так генератор работает и на Windows без отдельных утилит.
Окно для настройки: labyrinth_gui.py.
"""
import argparse
import os
import random
import shutil
import subprocess
import sys
import tempfile
from collections import deque

import chess.svg  # нужны только картинки фигур (набор cburnett, как на lichess)

FILES = "abcdefgh"

# Тексты листа на трёх языках (--lang ru|de|en). letters - буквы фигур в записи ходов.
LANGS = ("ru", "de", "en")
TEXTS = {
    "ru": dict(
        letters={"Q": "Ф", "R": "Л", "B": "С", "N": "К"},
        names={"Q": "Ферзь", "R": "Ладья", "B": "Слон", "N": "Конь"},
        check="{piece}: шах за {n} {moves}", square="{piece}: до кружка за {n} {moves}",
        rules_cap="Не вставай на поле, которое бьёт чёрная фигура. Брать можно только незащищённую фигуру.",
        rules_nocap="Не вставай на поле, которое бьёт чёрная фигура. Брать фигуры нельзя.",
        name="Имя", moves_line="Ходы", answers="Ответы", title="Шахматный лабиринт",
        fail="Не удалось построить задачу, попробуй другие параметры (у ферзя бывает не больше 3 ходов)",
    ),
    "de": dict(
        letters={"Q": "D", "R": "T", "B": "L", "N": "S"},
        names={"Q": "Dame", "R": "Turm", "B": "Läufer", "N": "Springer"},
        check="{piece}: Schach in {n} {moves}", square="{piece}: zum Kreis in {n} {moves}",
        rules_cap="Zieh nie auf ein Feld, das eine schwarze Figur angreift. Schlagen darfst du nur ungedeckte Figuren.",
        rules_nocap="Zieh nie auf ein Feld, das eine schwarze Figur angreift. Schlagen ist verboten.",
        name="Name", moves_line="Züge", answers="Lösungen", title="Schachlabyrinth",
        fail="Keine Aufgabe gefunden, bitte andere Einstellungen wählen (die Dame schafft höchstens 3 Züge)",
    ),
    "en": dict(
        letters={"Q": "Q", "R": "R", "B": "B", "N": "N"},
        names={"Q": "Queen", "R": "Rook", "B": "Bishop", "N": "Knight"},
        check="{piece}: check in {n} {moves}", square="{piece}: to the circle in {n} {moves}",
        rules_cap="Never move to a square attacked by a black piece. You may capture only unprotected pieces.",
        rules_nocap="Never move to a square attacked by a black piece. No captures allowed.",
        name="Name", moves_line="Moves", answers="Answers", title="Chess Maze",
        fail="Could not build a puzzle, try other settings (the queen manages at most 3 moves)",
    ),
}

ROOK_D = [(1, 0), (-1, 0), (0, 1), (0, -1)]
BISHOP_D = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
KNIGHT_D = [(1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)]
KING_D = ROOK_D + BISHOP_D


def sq(f, r):
    return r * 8 + f


def fr(s):
    return s % 8, s // 8


def name(s):
    f, r = fr(s)
    return f"{FILES[f]}{r + 1}"


def attacks_from(ptype, s, occ):
    """Поля, которые бьёт фигура ptype с поля s (occ - занятые поля, они блокируют)."""
    f, r = fr(s)
    out = set()
    p = ptype.upper()
    if p == "N":
        dirs, slide = KNIGHT_D, False
    elif p == "K":
        dirs, slide = KING_D, False
    elif p == "R":
        dirs, slide = ROOK_D, True
    elif p == "B":
        dirs, slide = BISHOP_D, True
    elif p == "Q":
        dirs, slide = KING_D, True
    elif p == "P":  # чёрная пешка бьёт вниз по диагонали
        for df in (-1, 1):
            nf, nr = f + df, r - 1
            if 0 <= nf < 8 and 0 <= nr < 8:
                out.add(sq(nf, nr))
        return out
    for df, dr in dirs:
        nf, nr = f + df, r + dr
        while 0 <= nf < 8 and 0 <= nr < 8:
            t = sq(nf, nr)
            out.add(t)
            if not slide or t in occ:
                break
            nf += df
            nr += dr
    return out


class Puzzle:
    def __init__(self, piece, start, king, enemies, goal="check", target=None, captures=True):
        self.piece = piece          # 'Q','R','B','N'
        self.start = start          # поле белой фигуры
        self.king = king            # поле чёрного короля
        self.enemies = list(enemies)  # [(тип, поле)] без короля
        self.goal = goal
        self.target = target
        self.captures = captures    # False: на клетки с чёрными фигурами вставать нельзя
        self._att = {}

    def alive(self, mask):
        return [(t, s) for i, (t, s) in enumerate(self.enemies) if not (mask >> i) & 1]

    def attacked(self, mask):
        if mask in self._att:
            return self._att[mask]
        al = self.alive(mask)
        occ = {s for _, s in al} | {self.king}
        a = set(attacks_from("K", self.king, occ))
        for t, s in al:
            a |= attacks_from(t, s, occ)
        self._att[mask] = (a, occ)
        return self._att[mask]

    def is_goal(self, s, mask):
        if self.goal == "square":
            return s == self.target
        _, occ = self.attacked(mask)
        return self.king in attacks_from(self.piece, s, occ - {s})

    def moves(self, s, mask):
        _, occ = self.attacked(mask)
        idx = {es: i for i, (_, es) in enumerate(self.enemies) if not (mask >> i) & 1}
        for t in attacks_from(self.piece, s, occ):
            if t == self.king or (t in idx and not self.captures):
                continue
            nmask = mask | (1 << idx[t]) if t in idx else mask
            att, _ = self.attacked(nmask)
            if t not in att:
                yield t, nmask

    def solve(self):
        """BFS. Возвращает (длина, число кратчайших путей, один путь) или None."""
        att, _ = self.attacked(0)
        if self.start in att or self.is_goal(self.start, 0):
            return None
        startst = (self.start, 0)
        dist = {startst: 0}
        cnt = {startst: 1}
        par = {startst: None}
        q = deque([startst])
        best = None
        goals = []
        while q:
            st = q.popleft()
            d = dist[st]
            if best is not None and d >= best:
                break
            for nst in self.moves(*st):
                if nst not in dist:
                    dist[nst] = d + 1
                    cnt[nst] = cnt[st]
                    par[nst] = st
                    if self.is_goal(*nst):
                        best = d + 1
                        goals.append(nst)
                    else:
                        q.append(nst)
                elif dist[nst] == d + 1:
                    cnt[nst] += cnt[st]
        if best is None:
            return None
        total = sum(cnt[g] for g in goals)
        path, st = [], goals[0]
        while st:
            path.append(st[0])
            st = par[st]
        return best, total, path[::-1]


def try_make(rng, piece, moves, max_enemies, goal, captures=True):
    squares = list(range(64))
    rng.shuffle(squares)
    king = squares.pop()
    start = squares.pop()
    target = squares.pop() if goal == "square" else None
    n = rng.randint(max(2, max_enemies - 2), max_enemies)
    pool = "QRRBBNNPPPP"
    enemies = []
    for s in squares:
        if len(enemies) >= n:
            break
        t = rng.choice(pool)
        f, r = fr(s)
        if t == "P" and r in (0, 7):
            continue
        enemies.append((t, s))
    pz = Puzzle(piece, start, king, enemies, goal, target, captures)
    res = pz.solve()
    if not res or res[0] != moves or res[1] != 1:
        return None
    path = res[2]
    # убираем лишние фигуры: если без неё задача та же (та же длина, единственный тот же путь)
    changed = True
    while changed:
        changed = False
        for i in range(len(pz.enemies)):
            trial = Puzzle(piece, start, king, pz.enemies[:i] + pz.enemies[i + 1:], goal, target,
                           captures)
            r2 = trial.solve()
            if r2 and r2[0] == moves and r2[1] == 1 and r2[2] == path:
                pz = trial
                changed = True
                break
    if len(pz.enemies) < 2:
        return None
    pz.solution = path
    return pz


def generate(piece, moves, max_enemies, goal, rng, captures=True, tries=200000, lang="ru"):
    for _ in range(tries):
        p = piece if piece != "mix" else rng.choice("QRBN")
        pz = try_make(rng, p, moves, max_enemies, goal, captures)
        if pz:
            return pz
    raise RuntimeError(TEXTS[lang]["fail"])


def notation(pz, lang="ru"):
    p = TEXTS[lang]["letters"][pz.piece]
    parts = [name(s) for s in pz.solution]
    caps = {s for _, s in pz.enemies}
    out = p + parts[0]
    for s, nm in zip(pz.solution[1:], parts[1:]):
        out += ("x" if s in caps else "–") + nm
    if pz.goal == "check":
        out += "+"
    return out


# ---------------------------------------------------------------- рисование

def piece_defs():
    return "\n".join(chess.svg.PIECES.values())


PIECE_ID = {
    "K": "white-king", "Q": "white-queen", "R": "white-rook", "B": "white-bishop",
    "N": "white-knight", "P": "white-pawn",
    "k": "black-king", "q": "black-queen", "r": "black-rook", "b": "black-bishop",
    "n": "black-knight", "p": "black-pawn",
}


HATCH_STEP = 0.9 * 2 ** 0.5   # шаг штриховки по x+y (расстояние между линиями 0.9 мм)


def hatch_path(x0, y0, c, x_off, y_off):
    """Штриховка «/» одной клетки отрезками линий x+y=const. Константы считаются
    в координатах страницы (x_off, y_off - сдвиг доски), чтобы линии соседних
    клеток и досок шли в одной сетке, как раньше у <pattern>."""
    out = []
    lo = x0 + y0 + x_off + y_off
    k = int(lo // HATCH_STEP) + 1
    while k * HATCH_STEP < lo + 2 * c:
        t = k * HATCH_STEP - x_off - y_off          # x+y=t в координатах доски
        xa, xb = max(x0, t - (y0 + c)), min(x0 + c, t - y0)
        if xb - xa > 1e-6:
            out.append(f"M{xa:.3f} {t - xa:.3f}L{xb:.3f} {t - xb:.3f}")
        k += 1
    return "".join(out)


def board_svg(pz, x, y, size, show_path=False, coords=True):
    """Доска в координатах страницы (мм). Тёмные поля заштрихованы."""
    c = size / 8.0
    g = [f'<g transform="translate({x:.2f},{y:.2f})">']
    g.append(f'<rect x="0" y="0" width="{size:.2f}" height="{size:.2f}" fill="#fff"/>')
    hatch = []
    for r in range(8):
        for f in range(8):
            if (f + r) % 2 == 0:  # a1 тёмное
                hatch.append(hatch_path(f * c, (7 - r) * c, c, x, y))
    g.append(f'<path d="{"".join(hatch)}" fill="none" stroke="#8a8a8a" stroke-width="0.42"/>')
    g.append(f'<rect x="0" y="0" width="{size:.2f}" height="{size:.2f}" fill="none" '
             f'stroke="#000" stroke-width="{size / 180:.3f}"/>')
    if coords:
        fs = c * 0.32
        for i in range(8):
            g.append(f'<text x="{(i + 0.5) * c:.2f}" y="{size + fs * 1.15:.2f}" font-size="{fs:.2f}" '
                     f'text-anchor="middle" font-family="DejaVu Sans">{FILES[i]}</text>')
            g.append(f'<text x="{-fs * 0.55:.2f}" y="{(7 - i + 0.5) * c + fs * 0.35:.2f}" '
                     f'font-size="{fs:.2f}" text-anchor="middle" font-family="DejaVu Sans">{i + 1}</text>')

    def put(sym, s):
        f, r = fr(s)
        sc = c / 45.0
        g.append(f'<use href="#{PIECE_ID[sym]}" transform="translate({f * c:.3f},{(7 - r) * c:.3f}) '
                 f'scale({sc:.4f})"/>')

    def center(s):
        f, r = fr(s)
        return (f + 0.5) * c, (7 - r + 0.5) * c

    if pz.goal == "square":
        cx, cy = center(pz.target)
        g.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{c * 0.38:.2f}" fill="#fff" '
                 f'stroke="#000" stroke-width="{c * 0.07:.2f}"/>')
        g.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{c * 0.12:.2f}" fill="#000"/>')
    put("k", pz.king)
    for t, s in pz.enemies:
        put(t.lower(), s)
    put(pz.piece, pz.start)

    if show_path:
        pts = [center(s) for s in pz.solution]
        d = " ".join(f"{px:.2f},{py:.2f}" for px, py in pts)
        g.append(f'<polyline points="{d}" fill="none" stroke="#fff" stroke-width="{c * 0.16:.2f}" '
                 f'stroke-linejoin="round" stroke-linecap="round"/>')
        g.append(f'<polyline points="{d}" fill="none" stroke="#000" stroke-width="{c * 0.07:.2f}" '
                 f'stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="{c * 0.18:.2f},{c * 0.1:.2f}"/>')
        for i, (px, py) in enumerate(pts[1:], 1):
            g.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{c * 0.24:.2f}" fill="#000" '
                     f'stroke="#fff" stroke-width="{c * 0.05:.2f}"/>')
            g.append(f'<text x="{px:.2f}" y="{py + c * 0.11:.2f}" font-size="{c * 0.32:.2f}" fill="#fff" '
                     f'font-weight="bold" text-anchor="middle" font-family="DejaVu Sans">{i}</text>')
    g.append("</g>")
    return "\n".join(g)


def page_svg(body):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
 width="210mm" height="297mm" viewBox="0 0 210 297">
<defs>
{piece_defs()}
</defs>
<rect width="210" height="297" fill="#fff"/>
{body}
</svg>'''


def moves_word(n, lang="ru"):
    if lang == "de":
        return "Zug" if n == 1 else "Zügen"
    if lang == "en":
        return "move" if n == 1 else "moves"
    if n % 10 == 1 and n % 100 != 11:
        return "ход"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "хода"
    return "ходов"


def task_text(pz, lang="ru"):
    n = len(pz.solution) - 1
    t = TEXTS[lang]
    return t[pz.goal].format(piece=t["names"][pz.piece], n=n, moves=moves_word(n, lang))


def fit_fs(text, fs, max_w):
    """Размер шрифта, чтобы жирная строка влезла в max_w мм (DejaVu Sans Bold ~0.63 em на знак)."""
    return min(fs, max_w / (0.63 * max(1, len(text))))


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;")


def rules_text(captures, lang="ru"):
    return TEXTS[lang]["rules_cap" if captures else "rules_nocap"]


def build_pages(puzzles, title, lang="ru"):
    t = TEXTS[lang]
    pages = []
    captures = all(pz.captures for pz in puzzles)
    # листы с задачами: 6 на странице (2 x 3)
    per = 6
    for p0 in range(0, len(puzzles), per):
        body = [f'<text x="105" y="15" font-size="6" text-anchor="middle" font-weight="bold" '
                f'font-family="DejaVu Sans">{esc(title)}</text>',
                '<text x="105" y="22" font-size="3.4" text-anchor="middle" font-family="DejaVu Sans">'
                f'{rules_text(captures, lang)}</text>',
                f'<text x="18" y="29" font-size="3.4" font-family="DejaVu Sans">{t["name"]}: ______________________</text>']
        for k, pz in enumerate(puzzles[p0:p0 + per]):
            n = p0 + k + 1
            col, row = k % 2, k // 2
            bx = 26 + col * 92
            by = 40 + row * 86
            size = 66
            head = f"{n}. {task_text(pz, lang)}"
            body.append(f'<text x="{bx}" y="{by - 3}" font-size="{fit_fs(head, 4, 88):.2f}" font-weight="bold" '
                        f'font-family="DejaVu Sans">{esc(head)}</text>')
            body.append(board_svg(pz, bx, by, size))
            body.append(f'<text x="{bx}" y="{by + size + 8.5}" font-size="3.4" '
                        f'font-family="DejaVu Sans">{t["moves_line"]}: _____________________________</text>')
        pages.append(page_svg("\n".join(body)))
    # ответы: 12 на странице (3 x 4), доски поменьше, путь нарисован
    per = 12
    for p0 in range(0, len(puzzles), per):
        body = [f'<text x="105" y="15" font-size="5.5" text-anchor="middle" font-weight="bold" '
                f'font-family="DejaVu Sans">{t["answers"]} — {esc(title)}</text>']
        for k, pz in enumerate(puzzles[p0:p0 + per]):
            n = p0 + k + 1
            col, row = k % 3, k // 3
            size = 50
            bx = 18 + col * 64
            by = 28 + row * 67
            head = f"{n}. {task_text(pz, lang)}"
            body.append(f'<text x="{bx}" y="{by - 2.5}" font-size="{fit_fs(head, 3.3, 61):.2f}" font-weight="bold" '
                        f'font-family="DejaVu Sans">{esc(head)}</text>')
            body.append(board_svg(pz, bx, by, size, show_path=True))
            body.append(f'<text x="{bx}" y="{by + size + 7}" font-size="3.4" '
                        f'font-family="DejaVu Sans">{esc(notation(pz, lang))}</text>')
        pages.append(page_svg("\n".join(body)))
    return pages


def write_pdf_rsvg(pages, out):
    from pypdf import PdfWriter
    tmp = tempfile.mkdtemp()
    writer = PdfWriter()
    for i, svg in enumerate(pages):
        sp = os.path.join(tmp, f"p{i}.svg")
        pp = os.path.join(tmp, f"p{i}.pdf")
        with open(sp, "w", encoding="utf-8") as fh:
            fh.write(svg)
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", pp, sp], check=True)
        writer.append(pp)
    with open(out, "wb") as fh:
        writer.write(fh)


# Шрифты с кириллицей для fpdf2: (обычный, жирный). Берётся первая найденная пара.
FONT_CANDIDATES = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
    (r"C:\Windows\Fonts\DejaVuSans.ttf", r"C:\Windows\Fonts\DejaVuSans-Bold.ttf"),
    (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
]


def write_pdf_fpdf(pages, out):
    """Без внешних утилит: только pip-пакет fpdf2 (нужен на Windows, где нет rsvg-convert)."""
    import logging
    from fpdf import FPDF
    from fpdf.svg import SVGObject
    logging.getLogger("fpdf.svg").setLevel(logging.ERROR)
    fonts = next((f for f in FONT_CANDIDATES if all(os.path.exists(x) for x in f)), None)
    if not fonts:
        raise RuntimeError("Не найден шрифт с кириллицей (DejaVu Sans или Arial)")
    pdf = FPDF(unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    pdf.add_font("DejaVu Sans", fname=fonts[0])
    pdf.add_font("DejaVu Sans", style="B", fname=fonts[1])
    pdf.set_font("DejaVu Sans")
    for svg in pages:
        pdf.add_page()
        SVGObject(svg).draw_to_page(pdf, 0, 0)
    pdf.output(out)


def write_pdf(pages, out, backend="auto"):
    """backend: auto (rsvg-convert, если есть, иначе fpdf2), rsvg или fpdf."""
    if backend == "auto":
        backend = "rsvg" if shutil.which("rsvg-convert") else "fpdf"
    (write_pdf_rsvg if backend == "rsvg" else write_pdf_fpdf)(pages, out)


def parse_moves(text):
    """'3' -> (3, 3), '2-4' -> (2, 4)."""
    lo, _, hi = str(text).partition("-")
    lo, hi = int(lo), int(hi or lo)
    if lo < 1 or hi < lo:
        raise ValueError("Число ходов: например 3 или 2-4")
    return lo, hi


def make_sheet(piece="mix", moves=(3, 3), enemies=6, count=12, goal="check", captures=True,
               seed=None, title=None, out="labyrinth.pdf", backend="auto",
               progress=None, lang="ru"):
    """Строит задачи и пишет PDF. progress(i, count, pz) вызывается после каждой задачи."""
    lo, hi = moves
    rng = random.Random(seed)
    puzzles = []
    for i in range(count):
        m = lo + (hi - lo) * i // max(1, count - 1)   # от лёгких к трудным
        pz = generate(piece, m, enemies, goal, rng, captures, lang=lang)
        puzzles.append(pz)
        if progress:
            progress(i + 1, count, pz)
    write_pdf(build_pages(puzzles, title or TEXTS[lang]["title"], lang), out, backend)
    return puzzles


def main():
    ap = argparse.ArgumentParser(description="Шахматные лабиринты для печати")
    ap.add_argument("--piece", default="mix", help="Q, R, B, N или mix (вперемешку)")
    ap.add_argument("--moves", default="3", help="число ходов, например 3 или диапазон 2-4")
    ap.add_argument("--enemies", type=int, default=6, help="максимум чёрных фигур (без короля)")
    ap.add_argument("--count", type=int, default=12, help="сколько задач")
    ap.add_argument("--goal", default="check", choices=["check", "square"])
    ap.add_argument("--captures", default="yes", choices=["yes", "no"],
                    help="можно ли брать незащищённые фигуры (no: чёрные фигуры - просто стены)")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--title", default=None, help="заголовок листа (по умолчанию - на выбранном языке)")
    ap.add_argument("--lang", default="ru", choices=LANGS, help="язык листа: ru, de, en")
    ap.add_argument("--out", default="labyrinth.pdf")
    ap.add_argument("--backend", default="auto", choices=["auto", "rsvg", "fpdf"],
                    help="чем делать PDF: auto - rsvg-convert, если есть, иначе fpdf2")
    a = ap.parse_args()

    piece = a.piece.upper() if a.piece.lower() != "mix" else "mix"
    if piece not in ("Q", "R", "B", "N", "mix"):
        sys.exit("Фигура: Q, R, B, N или mix")
    try:
        moves = parse_moves(a.moves)
    except ValueError as e:
        sys.exit(str(e))

    def report(i, count, pz):
        print(f"{i:2d}. {notation(pz, a.lang):30s} чёрных фигур: {len(pz.enemies)}", file=sys.stderr)

    make_sheet(piece, moves, a.enemies, a.count, a.goal, a.captures == "yes", a.seed,
               a.title, a.out, a.backend, report, a.lang)
    print(f"Готово: {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
