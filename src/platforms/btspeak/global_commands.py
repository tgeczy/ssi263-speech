"""The BT Speak's global commands with dot 7 or 8 (the time, the date, the battery, Blazie and desktop mode, ...),
passed on to BRLTTY while the unit has the keyboard.

The Braille Lite, the Braille 'n Speak and the Type 'n Speak had no dots 7 and 8, so no chord with one is the unit's.
Most of them are not passed on all the same: in Blazie mode BRLTTY types many into the terminal (dot 7 Backspace,
Space with dots 1 4 8 Ctrl+C), and that terminal is the emulator's own. Only what BRLTTY's prologue.kti runs a program
for in its default context goes on: the table every mode's keyboard table includes first, read here each time the
unit resumes, as panning.py reads the panning keys. Chords of dots 1-6 and Space stay the unit's even where BRLTTY
binds them (Space with H, its help), and M-chord and Z-chord with dot 7 stay the emulator's. The native route reads
the same table the same way (btkb_linux.c btkb_global_chords).

The rules are BRLTTY's (Programs/ktb_compile.c, datafile.c): an include's lines in a variable level of their own
under the including file's, its context put back after it; assignGlobal for every file, assign for the file and those
it includes; key names in any case.
"""

from pathlib import Path

from keymap import DEEP_ESCAPE, DOT7, DOT8, MENU, SPACE

TABLE = Path("/etc/xdg/brltty/prologue.kti")  # brltty-btspeak.conf's keyboard tables are beside it
KEYS = {"SPACE": SPACE, **{"DOT{0}".format(n): 1 << (n - 1) for n in range(1, 9)}}
DEPTH = 8  # includes within includes; BRLTTY's own tables go two deep


def global_chords(table: Path | None = None) -> frozenset[int]:
    """The chords (keymap.py's bits) BRLTTY runs a global command for, with Space and dot 7 or 8."""
    chords: set[int] = set()
    _read(TABLE if table is None else table, [{}], {}, chords, 0)
    return frozenset(chords - {MENU, DEEP_ESCAPE})


def _read(path: Path, scopes: list[dict[str, str]], everywhere: dict[str, str], chords: set[int], depth: int) -> None:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return
    scopes = scopes + [{}]
    context = "default"
    for line in lines:
        words = []
        for word in line.split():
            if word.startswith("#"):
                break
            words.append(word)
        if len(words) < 2:
            continue
        directive = words[0].lower()
        if directive == "include" and depth < DEPTH:
            _read(path.parent / words[1], scopes, everywhere, chords, depth + 1)
        elif directive == "context":
            context = words[1].lower()
        elif directive in ("assign", "assigndefault", "assignglobal"):
            value = words[2] if len(words) > 2 else ""
            if directive == "assignglobal":
                everywhere[words[1]] = value
            elif directive == "assign" or _value(words[1], scopes, everywhere) is None:
                scopes[-1][words[1]] = value
        elif directive == "run" and context == "default" and len(words) > 2:
            chord = _chord(words[1], scopes, everywhere)
            if chord and chord & SPACE and chord & (DOT7 | DOT8):
                chords.add(chord)


def _value(name: str, scopes: list[dict[str, str]], everywhere: dict[str, str]) -> str | None:
    for scope in reversed(scopes):
        if name in scope:
            return scope[name]
    return everywhere.get(name)


def _chord(keys: str, scopes: list[dict[str, str]], everywhere: dict[str, str]) -> int:
    """\\{chord}\\{t}+Dot8 as bits; 0 when a name is unknown or a key is not Space or a dot."""
    text = ""
    while "\\{" in keys:
        before, _brace, rest = keys.partition("\\{")
        name, closed, keys = rest.partition("}")
        value = _value(name, scopes, everywhere)
        if not closed or value is None:
            return 0
        text += before + value
    bits = 0
    for key in (text + keys).split("+"):
        if key:
            bit = KEYS.get(key.upper())
            if bit is None:
                return 0
            bits |= bit
    return bits
