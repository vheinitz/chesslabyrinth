# Шахматный лабиринт / Schachlabyrinth

Generator für druckbare Schachlabyrinth-Arbeitsblätter (A4; Russisch, Deutsch oder Englisch) für den
Kinderunterricht. Weiß hat eine Figur (Dame, Turm, Läufer oder Springer), Schwarz einen König
und unbewegliche Figuren. Ziel ist Schach oder ein markiertes Feld. Felder, die Schwarz angreift,
sind tabu. Der kürzeste Weg ist immer eindeutig.

Ursprung (2026-12-05): Code und Aufgaben stammen aus dem claude.ai-Chat
„Генератор шахматных лабиринтов“. Dort wurden drei Folgeaufgaben für Claude Code festgelegt:
Option „Schlagen ja/nein“, ein kleines Fenster und eine Web-App für GitHub Pages
(„чтобы такой вариант с битием фигур и вариант без бития фигур“, „интерфейс небольшой“,
„как веб-ап и потом в GitHub Pages … опубликовать“).

## Dateien

| Datei | Zweck |
| --- | --- |
| `labyrinth.py` | Generator, Kommandozeile |
| `labyrinth_gui.py` | Fenster (tkinter) für denselben Generator |
| `web/` | Web-App, läuft ohne Server im Browser (für GitHub Pages) |
| `Schachlabyrinth.pdf` | Beispielblatt aus dem claude.ai-Chat (12 Aufgaben) |

## Python

```sh
pip install -r requirements.txt
python3 labyrinth.py --piece N --moves 4 --count 12
python3 labyrinth.py --piece R --moves 3-5 --captures no --out turm.pdf
python3 labyrinth_gui.py
```

Optionen: `--piece Q|R|B|N|mix`, `--moves 3` oder `2-4`, `--enemies` (max. schwarze Figuren),
`--count`, `--goal check|square`, `--captures yes|no`, `--seed`, `--title`, `--out`,
`--backend auto|rsvg|fpdf`, `--lang ru|de|en` (Sprache des Blatts, Standard `ru`). Im Fenster
wählt man die Sprache oben; sie gilt für Fenster und Blatt.

Das PDF erzeugt `rsvg-convert`, falls vorhanden (Linux), sonst `fpdf2` (reines pip-Paket). Unter
Windows genügt deshalb `pip install chess fpdf2`. Als Schrift dient DejaVu Sans oder Arial.

Die Dame findet ab 4 Zügen keine Aufgaben mit eindeutigem Weg; dann bricht der Generator
nach 200 000 Versuchen mit einer Meldung ab.

## Web-App (GitHub Pages)

`web/index.html` öffnen oder lokal starten: `python3 -m http.server -d web 8000`, dann
<http://localhost:8000>. Die Sprache wählt man oben im Formular; ohne Angabe gilt die Browsersprache
(ru/de, sonst Englisch). Die Einstellungen stehen in der Adresse (`#lang=de&seed=…`), ein Link liefert
also dasselbe Blatt. Ein PDF entsteht über den Druckdialog des Browsers: „Als PDF speichern“,
A4, Ränder „Keine“, Skalierung 100 %. Die Blattnummer (Seed) gilt nur innerhalb der Web-App,
denn Python verwendet einen anderen Zufallsgenerator.

### Veröffentlichen

Live: <https://vheinitz.github.io/chesslabyrinth/>. GitHub Pages zeigt den Branch `gh-pages`, der nur
den Inhalt von `web/` enthält. Nach Änderungen an `web/` aktualisieren:

```sh
git subtree push --prefix web origin gh-pages
```

## Lizenzen

Figurengrafiken: **cburnett** von Colin M.L. Burnett, Lizenz
[CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), übernommen aus python-chess
(`chess.svg.PIECES`, in `web/pieces.js` abgelegt). Die Lizenz verlangt die Nennung des Autors
auf der Seite und hier.
