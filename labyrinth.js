// Генератор шахматных лабиринтов - перенос labyrinth.py на JavaScript.
// Логика та же: BFS по состояниям (поле фигуры, маска взятых), единственный кратчайший
// путь, лишние чёрные фигуры убираются. Листы - те же SVG в миллиметрах (A4).
// Номер листа (seed) воспроизводит лист только в веб-версии: генератор случайных
// чисел другой, чем в Python.
"use strict";

const FILES = "abcdefgh";
// Тексты листа - те же, что TEXTS в labyrinth.py.
const TEXTS = {
  "ru": {
    "letters": {
      "Q": "Ф",
      "R": "Л",
      "B": "С",
      "N": "К"
    },
    "names": {
      "Q": "Ферзь",
      "R": "Ладья",
      "B": "Слон",
      "N": "Конь"
    },
    "check": "{piece}: шах за {n} {moves}",
    "square": "{piece}: до кружка за {n} {moves}",
    "rules_cap": "Не вставай на поле, которое бьёт чёрная фигура. Брать можно только незащищённую фигуру.",
    "rules_nocap": "Не вставай на поле, которое бьёт чёрная фигура. Брать фигуры нельзя.",
    "name": "Имя",
    "moves_line": "Ходы",
    "answers": "Ответы",
    "title": "Шахматный лабиринт",
    "fail": "Не удалось построить задачу, попробуй другие параметры (у ферзя бывает не больше 3 ходов)"
  },
  "de": {
    "letters": {
      "Q": "D",
      "R": "T",
      "B": "L",
      "N": "S"
    },
    "names": {
      "Q": "Dame",
      "R": "Turm",
      "B": "Läufer",
      "N": "Springer"
    },
    "check": "{piece}: Schach in {n} {moves}",
    "square": "{piece}: zum Kreis in {n} {moves}",
    "rules_cap": "Zieh nie auf ein Feld, das eine schwarze Figur angreift. Schlagen darfst du nur ungedeckte Figuren.",
    "rules_nocap": "Zieh nie auf ein Feld, das eine schwarze Figur angreift. Schlagen ist verboten.",
    "name": "Name",
    "moves_line": "Züge",
    "answers": "Lösungen",
    "title": "Schachlabyrinth",
    "fail": "Keine Aufgabe gefunden, bitte andere Einstellungen wählen (die Dame schafft höchstens 3 Züge)"
  },
  "en": {
    "letters": {
      "Q": "Q",
      "R": "R",
      "B": "B",
      "N": "N"
    },
    "names": {
      "Q": "Queen",
      "R": "Rook",
      "B": "Bishop",
      "N": "Knight"
    },
    "check": "{piece}: check in {n} {moves}",
    "square": "{piece}: to the circle in {n} {moves}",
    "rules_cap": "Never move to a square attacked by a black piece. You may capture only unprotected pieces.",
    "rules_nocap": "Never move to a square attacked by a black piece. No captures allowed.",
    "name": "Name",
    "moves_line": "Moves",
    "answers": "Answers",
    "title": "Chess Maze",
    "fail": "Could not build a puzzle, try other settings (the queen manages at most 3 moves)"
  }
};
const ROOK_D = [[1, 0], [-1, 0], [0, 1], [0, -1]];
const BISHOP_D = [[1, 1], [1, -1], [-1, 1], [-1, -1]];
const KNIGHT_D = [[1, 2], [2, 1], [-1, 2], [-2, 1], [1, -2], [2, -1], [-1, -2], [-2, -1]];
const KING_D = ROOK_D.concat(BISHOP_D);
const FONT = 'font-family="DejaVu Sans, Arial, Helvetica, sans-serif"';

const sq = (f, r) => r * 8 + f;
const fr = (s) => [s % 8, Math.floor(s / 8)];
const sqName = (s) => FILES[s % 8] + (Math.floor(s / 8) + 1);

// Mulberry32: маленький генератор с seed, чтобы по номеру получить тот же лист.
function makeRng(seed) {
  let a = seed >>> 0;
  const next = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  return {
    random: next,
    randint: (lo, hi) => lo + Math.floor(next() * (hi - lo + 1)),
    choice: (seq) => seq[Math.floor(next() * seq.length)],
    shuffle(arr) {
      for (let i = arr.length - 1; i > 0; i--) {
        const j = Math.floor(next() * (i + 1));
        [arr[i], arr[j]] = [arr[j], arr[i]];
      }
      return arr;
    },
  };
}

/** Поля, которые бьёт фигура ptype с поля s (occ - Set занятых полей, они блокируют). */
function attacksFrom(ptype, s, occ) {
  const [f, r] = fr(s);
  const out = new Set();
  const p = ptype.toUpperCase();
  let dirs, slide;
  if (p === "N") [dirs, slide] = [KNIGHT_D, false];
  else if (p === "K") [dirs, slide] = [KING_D, false];
  else if (p === "R") [dirs, slide] = [ROOK_D, true];
  else if (p === "B") [dirs, slide] = [BISHOP_D, true];
  else if (p === "Q") [dirs, slide] = [KING_D, true];
  else if (p === "P") { // чёрная пешка бьёт вниз по диагонали
    for (const df of [-1, 1]) {
      const nf = f + df, nr = r - 1;
      if (nf >= 0 && nf < 8 && nr >= 0 && nr < 8) out.add(sq(nf, nr));
    }
    return out;
  }
  for (const [df, dr] of dirs) {
    let nf = f + df, nr = r + dr;
    while (nf >= 0 && nf < 8 && nr >= 0 && nr < 8) {
      const t = sq(nf, nr);
      out.add(t);
      if (!slide || occ.has(t)) break;
      nf += df; nr += dr;
    }
  }
  return out;
}

class Puzzle {
  constructor(piece, start, king, enemies, goal = "check", target = null, captures = true) {
    this.piece = piece;        // 'Q','R','B','N'
    this.start = start;        // поле белой фигуры
    this.king = king;          // поле чёрного короля
    this.enemies = enemies.slice(); // [[тип, поле]] без короля
    this.goal = goal;
    this.target = target;
    this.captures = captures;  // false: на клетки с чёрными фигурами вставать нельзя
    this.att = new Map();
  }

  alive(mask) {
    return this.enemies.filter((_, i) => !((mask >> i) & 1));
  }

  attacked(mask) {
    let v = this.att.get(mask);
    if (v) return v;
    const al = this.alive(mask);
    const occ = new Set(al.map((e) => e[1]));
    occ.add(this.king);
    const a = attacksFrom("K", this.king, occ);
    for (const [t, s] of al) for (const x of attacksFrom(t, s, occ)) a.add(x);
    v = [a, occ];
    this.att.set(mask, v);
    return v;
  }

  isGoal(s, mask) {
    if (this.goal === "square") return s === this.target;
    const occ = new Set(this.attacked(mask)[1]);
    occ.delete(s);
    return attacksFrom(this.piece, s, occ).has(this.king);
  }

  *moves(s, mask) {
    const occ = this.attacked(mask)[1];
    const idx = new Map();
    this.enemies.forEach(([, es], i) => { if (!((mask >> i) & 1)) idx.set(es, i); });
    for (const t of attacksFrom(this.piece, s, occ)) {
      if (t === this.king || (idx.has(t) && !this.captures)) continue;
      const nmask = idx.has(t) ? mask | (1 << idx.get(t)) : mask;
      if (!this.attacked(nmask)[0].has(t)) yield [t, nmask];
    }
  }

  /** BFS. Возвращает [длина, число кратчайших путей, путь] или null. */
  solve() {
    const att = this.attacked(0)[0];
    if (att.has(this.start) || this.isGoal(this.start, 0)) return null;
    const key = (s, m) => m * 64 + s;
    const k0 = key(this.start, 0);
    const dist = new Map([[k0, 0]]);
    const cnt = new Map([[k0, 1]]);
    const par = new Map([[k0, null]]);
    const q = [[this.start, 0]];
    let head = 0, best = null;
    const goals = [];
    while (head < q.length) {
      const st = q[head++];
      const ks = key(st[0], st[1]);
      const d = dist.get(ks);
      if (best !== null && d >= best) break;
      for (const nst of this.moves(st[0], st[1])) {
        const kn = key(nst[0], nst[1]);
        if (!dist.has(kn)) {
          dist.set(kn, d + 1);
          cnt.set(kn, cnt.get(ks));
          par.set(kn, ks);
          if (this.isGoal(nst[0], nst[1])) { best = d + 1; goals.push(kn); }
          else q.push(nst);
        } else if (dist.get(kn) === d + 1) {
          cnt.set(kn, cnt.get(kn) + cnt.get(ks));
        }
      }
    }
    if (best === null) return null;
    const total = goals.reduce((acc, g) => acc + cnt.get(g), 0);
    const path = [];
    for (let k = goals[0]; k !== null; k = par.get(k)) path.push(k % 64);
    return [best, total, path.reverse()];
  }
}

const samePath = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);

function tryMake(rng, piece, moves, maxEnemies, goal, captures) {
  const squares = rng.shuffle([...Array(64).keys()]);
  const king = squares.pop();
  const start = squares.pop();
  const target = goal === "square" ? squares.pop() : null;
  const n = rng.randint(Math.max(2, maxEnemies - 2), maxEnemies);
  const pool = "QRRBBNNPPPP";
  const enemies = [];
  for (const s of squares) {
    if (enemies.length >= n) break;
    const t = rng.choice(pool);
    const r = Math.floor(s / 8);
    if (t === "P" && (r === 0 || r === 7)) continue;
    enemies.push([t, s]);
  }
  let pz = new Puzzle(piece, start, king, enemies, goal, target, captures);
  const res = pz.solve();
  if (!res || res[0] !== moves || res[1] !== 1) return null;
  const path = res[2];
  // убираем лишние фигуры: если без неё задача та же (та же длина, единственный тот же путь)
  let changed = true;
  while (changed) {
    changed = false;
    for (let i = 0; i < pz.enemies.length; i++) {
      const rest = pz.enemies.slice(0, i).concat(pz.enemies.slice(i + 1));
      const trial = new Puzzle(piece, start, king, rest, goal, target, captures);
      const r2 = trial.solve();
      if (r2 && r2[0] === moves && r2[1] === 1 && samePath(r2[2], path)) {
        pz = trial; changed = true; break;
      }
    }
  }
  if (pz.enemies.length < 2) return null;
  pz.solution = path;
  return pz;
}

/** Ищет одну задачу; каждые 400 попыток отдаёт управление браузеру. */
async function generate(piece, moves, maxEnemies, goal, rng, captures, lang = "ru", tries = 200000) {
  for (let i = 0; i < tries; i++) {
    const p = piece !== "mix" ? piece : rng.choice("QRBN");
    const pz = tryMake(rng, p, moves, maxEnemies, goal, captures);
    if (pz) return pz;
    if (i % 400 === 399) await new Promise((r) => setTimeout(r, 0));
  }
  throw new Error(TEXTS[lang].fail);
}

function notation(pz, lang = "ru") {
  const parts = pz.solution.map(sqName);
  const caps = new Set(pz.enemies.map((e) => e[1]));
  let out = TEXTS[lang].letters[pz.piece] + parts[0];
  for (let i = 1; i < parts.length; i++) out += (caps.has(pz.solution[i]) ? "x" : "–") + parts[i];
  if (pz.goal === "check") out += "+";
  return out;
}

// ---------------------------------------------------------------- рисование

const PIECE_ID = {
  K: "white-king", Q: "white-queen", R: "white-rook", B: "white-bishop", N: "white-knight", P: "white-pawn",
  k: "black-king", q: "black-queen", r: "black-rook", b: "black-bishop", n: "black-knight", p: "black-pawn",
};
const HATCH_STEP = 0.9 * Math.SQRT2;
const f2 = (x) => x.toFixed(2);
const f3 = (x) => x.toFixed(3);

/** Штриховка «/» клетки отрезками x+y=const, константы в координатах страницы. */
function hatchPath(x0, y0, c, xOff, yOff) {
  let out = "";
  const lo = x0 + y0 + xOff + yOff;
  for (let k = Math.floor(lo / HATCH_STEP) + 1; k * HATCH_STEP < lo + 2 * c; k++) {
    const t = k * HATCH_STEP - xOff - yOff;
    const xa = Math.max(x0, t - (y0 + c)), xb = Math.min(x0 + c, t - y0);
    if (xb - xa > 1e-6) out += `M${f3(xa)} ${f3(t - xa)}L${f3(xb)} ${f3(t - xb)}`;
  }
  return out;
}

function boardSvg(pz, x, y, size, showPath = false, coords = true) {
  const c = size / 8;
  const g = [`<g transform="translate(${f2(x)},${f2(y)})">`,
    `<rect x="0" y="0" width="${f2(size)}" height="${f2(size)}" fill="#fff"/>`];
  let hatch = "";
  for (let r = 0; r < 8; r++)
    for (let f = 0; f < 8; f++)
      if ((f + r) % 2 === 0) hatch += hatchPath(f * c, (7 - r) * c, c, x, y); // a1 тёмное
  g.push(`<path d="${hatch}" fill="none" stroke="#8a8a8a" stroke-width="0.42"/>`);
  g.push(`<rect x="0" y="0" width="${f2(size)}" height="${f2(size)}" fill="none" stroke="#000" ` +
    `stroke-width="${f3(size / 180)}"/>`);
  if (coords) {
    const fs = c * 0.32;
    for (let i = 0; i < 8; i++) {
      g.push(`<text x="${f2((i + 0.5) * c)}" y="${f2(size + fs * 1.15)}" font-size="${f2(fs)}" ` +
        `text-anchor="middle" ${FONT}>${FILES[i]}</text>`);
      g.push(`<text x="${f2(-fs * 0.55)}" y="${f2((7 - i + 0.5) * c + fs * 0.35)}" font-size="${f2(fs)}" ` +
        `text-anchor="middle" ${FONT}>${i + 1}</text>`);
    }
  }
  const put = (sym, s) => {
    const [f, r] = fr(s);
    g.push(`<use href="#${PIECE_ID[sym]}" transform="translate(${f3(f * c)},${f3((7 - r) * c)}) ` +
      `scale(${(c / 45).toFixed(4)})"/>`);
  };
  const center = (s) => { const [f, r] = fr(s); return [(f + 0.5) * c, (7 - r + 0.5) * c]; };
  if (pz.goal === "square") {
    const [cx, cy] = center(pz.target);
    g.push(`<circle cx="${f2(cx)}" cy="${f2(cy)}" r="${f2(c * 0.38)}" fill="#fff" stroke="#000" ` +
      `stroke-width="${f2(c * 0.07)}"/>`);
    g.push(`<circle cx="${f2(cx)}" cy="${f2(cy)}" r="${f2(c * 0.12)}" fill="#000"/>`);
  }
  put("k", pz.king);
  for (const [t, s] of pz.enemies) put(t.toLowerCase(), s);
  put(pz.piece, pz.start);
  if (showPath) {
    const pts = pz.solution.map(center);
    const d = pts.map(([px, py]) => `${f2(px)},${f2(py)}`).join(" ");
    g.push(`<polyline points="${d}" fill="none" stroke="#fff" stroke-width="${f2(c * 0.16)}" ` +
      `stroke-linejoin="round" stroke-linecap="round"/>`);
    g.push(`<polyline points="${d}" fill="none" stroke="#000" stroke-width="${f2(c * 0.07)}" ` +
      `stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="${f2(c * 0.18)},${f2(c * 0.1)}"/>`);
    pts.slice(1).forEach(([px, py], i) => {
      g.push(`<circle cx="${f2(px)}" cy="${f2(py)}" r="${f2(c * 0.24)}" fill="#000" stroke="#fff" ` +
        `stroke-width="${f2(c * 0.05)}"/>`);
      g.push(`<text x="${f2(px)}" y="${f2(py + c * 0.11)}" font-size="${f2(c * 0.32)}" fill="#fff" ` +
        `font-weight="bold" text-anchor="middle" ${FONT}>${i + 1}</text>`);
    });
  }
  g.push("</g>");
  return g.join("\n");
}

function pageSvg(body, pieceDefs) {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297" class="page">
<defs>
${pieceDefs}
</defs>
<rect width="210" height="297" fill="#fff"/>
${body}
</svg>`;
}

function movesWord(n, lang = "ru") {
  if (lang === "de") return n === 1 ? "Zug" : "Zügen";
  if (lang === "en") return n === 1 ? "move" : "moves";
  if (n % 10 === 1 && n % 100 !== 11) return "ход";
  if ([2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100)) return "хода";
  return "ходов";
}

function taskText(pz, lang = "ru") {
  const n = pz.solution.length - 1;
  const t = TEXTS[lang];
  return t[pz.goal].replace("{piece}", t.names[pz.piece]).replace("{n}", n).replace("{moves}", movesWord(n, lang));
}

const rulesText = (captures, lang = "ru") => TEXTS[lang][captures ? "rules_cap" : "rules_nocap"];

/** Размер шрифта, чтобы жирная строка влезла в maxW мм (DejaVu Sans Bold ~0.63 em на знак). */
const fitFs = (text, fs, maxW) => Math.min(fs, maxW / (0.63 * Math.max(1, text.length)));

const esc = (t) => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;");

function buildPages(puzzles, title, pieceDefs, lang = "ru") {
  const t = TEXTS[lang];
  const pages = [];
  const captures = puzzles.every((pz) => pz.captures);
  let per = 6; // листы с задачами: 6 на странице (2 x 3)
  for (let p0 = 0; p0 < puzzles.length; p0 += per) {
    const body = [
      `<text x="105" y="15" font-size="6" text-anchor="middle" font-weight="bold" ${FONT}>${esc(title)}</text>`,
      `<text x="105" y="22" font-size="3.4" text-anchor="middle" ${FONT}>${rulesText(captures, lang)}</text>`,
      `<text x="18" y="29" font-size="3.4" ${FONT}>${t.name}: ______________________</text>`];
    puzzles.slice(p0, p0 + per).forEach((pz, k) => {
      const n = p0 + k + 1, col = k % 2, row = Math.floor(k / 2);
      const bx = 26 + col * 92, by = 40 + row * 86, size = 66;
      const head = `${n}. ${taskText(pz, lang)}`;
      body.push(`<text x="${bx}" y="${by - 3}" font-size="${f2(fitFs(head, 4, 88))}" font-weight="bold" ${FONT}>${esc(head)}</text>`);
      body.push(boardSvg(pz, bx, by, size));
      body.push(`<text x="${bx}" y="${by + size + 8.5}" font-size="3.4" ${FONT}>${t.moves_line}: _____________________________</text>`);
    });
    pages.push(pageSvg(body.join("\n"), pieceDefs));
  }
  per = 12; // ответы: 12 на странице (3 x 4), доски поменьше, путь нарисован
  for (let p0 = 0; p0 < puzzles.length; p0 += per) {
    const body = [`<text x="105" y="15" font-size="5.5" text-anchor="middle" font-weight="bold" ${FONT}>` +
      `${t.answers} — ${esc(title)}</text>`];
    puzzles.slice(p0, p0 + per).forEach((pz, k) => {
      const n = p0 + k + 1, col = k % 3, row = Math.floor(k / 3);
      const size = 50, bx = 18 + col * 64, by = 28 + row * 67;
      const head = `${n}. ${taskText(pz, lang)}`;
      body.push(`<text x="${bx}" y="${by - 2.5}" font-size="${f2(fitFs(head, 3.3, 61))}" font-weight="bold" ${FONT}>${esc(head)}</text>`);
      body.push(boardSvg(pz, bx, by, size, true));
      body.push(`<text x="${bx}" y="${by + size + 7}" font-size="3.4" ${FONT}>${esc(notation(pz, lang))}</text>`);
    });
    pages.push(pageSvg(body.join("\n"), pieceDefs));
  }
  return pages;
}

/** Все задачи листа: от лёгких к трудным, progress(i, count, pz) после каждой. */
async function makeSheet({ piece = "mix", lo = 3, hi = 3, enemies = 6, count = 12, goal = "check",
  captures = true, seed = 1, lang = "ru" }, progress) {
  const rng = makeRng(seed);
  const puzzles = [];
  for (let i = 0; i < count; i++) {
    const m = lo + Math.floor(((hi - lo) * i) / Math.max(1, count - 1));
    const pz = await generate(piece, m, enemies, goal, rng, captures, lang);
    puzzles.push(pz);
    if (progress) progress(i + 1, count, pz);
  }
  return puzzles;
}

if (typeof module !== "undefined") {
  module.exports = { TEXTS, Puzzle, attacksFrom, makeRng, generate, makeSheet, notation, buildPages, taskText };
}
