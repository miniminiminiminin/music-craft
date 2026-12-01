"""Pitch names, chord symbols, scales and voicings.

Everything here is mechanics: it spells what the composer decided. Choosing the
chords, the melody and the voicing style stays with the composer.
"""
from __future__ import annotations

import re

NOTE_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
PC_NAME_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
PC_NAME_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]


def pc_of(name: str) -> int:
    """'Bb' -> 10, 'F#' -> 6."""
    m = re.fullmatch(r"([A-Ga-g])([#b]*)", name.strip())
    if not m:
        raise ValueError(f"bad pitch class: {name!r}")
    pc = NOTE_PC[m.group(1).upper()]
    for ch in m.group(2):
        pc += 1 if ch == "#" else -1
    return pc % 12


def midi(name) -> int:
    """'C4' -> 60, 'Bb2' -> 46, 60 -> 60. Middle C is C4."""
    if isinstance(name, (int, float)):
        return int(name)
    m = re.fullmatch(r"([A-Ga-g][#b]*)(-?\d+)", str(name).strip())
    if not m:
        raise ValueError(f"bad note name: {name!r}")
    letter_acc, octave = m.group(1), int(m.group(2))
    base = NOTE_PC[letter_acc[0].upper()]
    acc = sum(1 if c == "#" else -1 for c in letter_acc[1:])
    return 12 * (octave + 1) + base + acc


def name(m: int, flats: bool = True) -> str:
    table = PC_NAME_FLAT if flats else PC_NAME_SHARP
    return f"{table[m % 12]}{m // 12 - 1}"


def hz(m: float, a4: float = 440.0) -> float:
    return a4 * 2.0 ** ((m - 69) / 12.0)


# ---------------------------------------------------------------- chord symbols
# Each quality maps to semitones above the root. Extensions above the octave are
# written as 14 (9), 17 (11), 21 (13) so voicing code knows they are tensions.
QUALITIES = {
    "": [0, 4, 7], "maj": [0, 4, 7], "M": [0, 4, 7],
    "m": [0, 3, 7], "min": [0, 3, 7], "-": [0, 3, 7],
    "dim": [0, 3, 6], "o": [0, 3, 6], "aug": [0, 4, 8], "+": [0, 4, 8],
    "sus4": [0, 5, 7], "sus2": [0, 2, 7], "sus": [0, 5, 7],
    "5": [0, 7],
    "6": [0, 4, 7, 9], "m6": [0, 3, 7, 9], "-6": [0, 3, 7, 9],
    "69": [0, 4, 7, 9, 14], "m69": [0, 3, 7, 9, 14],
    "maj7": [0, 4, 7, 11], "M7": [0, 4, 7, 11], "^7": [0, 4, 7, 11], "^": [0, 4, 7, 11],
    "maj9": [0, 4, 7, 11, 14], "M9": [0, 4, 7, 11, 14], "^9": [0, 4, 7, 11, 14],
    "maj7#11": [0, 4, 7, 11, 18], "^7#11": [0, 4, 7, 11, 18],
    "maj13": [0, 4, 7, 11, 14, 21],
    "m7": [0, 3, 7, 10], "-7": [0, 3, 7, 10], "min7": [0, 3, 7, 10],
    "m9": [0, 3, 7, 10, 14], "-9": [0, 3, 7, 10, 14],
    "m11": [0, 3, 7, 10, 14, 17], "-11": [0, 3, 7, 10, 14, 17],
    "mMaj7": [0, 3, 7, 11], "m^7": [0, 3, 7, 11], "-^7": [0, 3, 7, 11],
    "m7b5": [0, 3, 6, 10], "-7b5": [0, 3, 6, 10], "ø": [0, 3, 6, 10], "ø7": [0, 3, 6, 10],
    "dim7": [0, 3, 6, 9], "o7": [0, 3, 6, 9],
    "7": [0, 4, 7, 10], "9": [0, 4, 7, 10, 14], "11": [0, 7, 10, 14, 17],
    "13": [0, 4, 7, 10, 14, 21],
    "7sus4": [0, 5, 7, 10], "7sus": [0, 5, 7, 10], "9sus4": [0, 5, 7, 10, 14], "13sus4": [0, 5, 10, 14, 21],
    "7b9": [0, 4, 7, 10, 13], "7#9": [0, 4, 7, 10, 15], "7#11": [0, 4, 7, 10, 18],
    "7b13": [0, 4, 7, 10, 20], "7#5": [0, 4, 8, 10], "7b5": [0, 4, 6, 10],
    "9#11": [0, 4, 7, 10, 14, 18], "13#11": [0, 4, 7, 10, 14, 18, 21], "13b9": [0, 4, 10, 13, 21],
    "7b9b13": [0, 4, 10, 13, 20], "7#9b13": [0, 4, 10, 15, 20],
    "7alt": [0, 4, 10, 13, 15, 18, 20], "alt": [0, 4, 10, 13, 15, 18, 20],
}

CHORD_RE = re.compile(r"^([A-G][#b]?)(.*?)(?:/([A-G][#b]?))?$")


def parse_chord(sym: str) -> dict:
    """'Bb7#11/D' -> {'root': 10, 'quality': '7#11', 'intervals': [...], 'bass': 2}."""
    s = sym.strip().replace("Δ", "^").replace("°", "o")
    m = CHORD_RE.match(s)
    if not m:
        raise ValueError(f"bad chord symbol: {sym!r}")
    root, qual, bass = m.group(1), m.group(2), m.group(3)
    if qual not in QUALITIES:
        # tolerate stacked alterations such as 7(b9,#11)
        q2 = qual.replace("(", "").replace(")", "").replace(",", "")
        if q2 in QUALITIES:
            qual = q2
        else:
            raise ValueError(f"unknown chord quality {qual!r} in {sym!r}")
    return {
        "symbol": sym,
        "root": pc_of(root),
        "quality": qual,
        "intervals": list(QUALITIES[qual]),
        "bass": pc_of(bass) if bass else pc_of(root),
    }


def chord_pcs(sym: str) -> set[int]:
    c = parse_chord(sym)
    return {(c["root"] + i) % 12 for i in c["intervals"]} | {c["bass"]}


def chord_role(sym: str) -> dict:
    """Guide tones and roles: {'root','third','seventh','fifth','tensions'} as pcs (or None)."""
    c = parse_chord(sym)
    r, iv = c["root"], c["intervals"]
    third = next(((r + i) % 12 for i in iv if i in (3, 4)), None)
    if third is None:
        third = next(((r + i) % 12 for i in iv if i in (5, 2)), None)  # sus
    seventh = next(((r + i) % 12 for i in iv if i in (10, 11)), None)
    if seventh is None:
        seventh = next(((r + i) % 12 for i in iv if i == 9), None)  # 6 chords, dim7
    fifth = next(((r + i) % 12 for i in iv if i in (6, 7, 8)), None)
    tensions = [(r + i) % 12 for i in iv if i > 12]
    return {"root": r, "third": third, "seventh": seventh, "fifth": fifth, "tensions": tensions}


# ---------------------------------------------------------------- scales
SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11], "ionian": [0, 2, 4, 5, 7, 9, 11],
    "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "lydian": [0, 2, 4, 6, 7, 9, 11], "mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "aeolian": [0, 2, 3, 5, 7, 8, 10], "minor": [0, 2, 3, 5, 7, 8, 10],
    "locrian": [0, 1, 3, 5, 6, 8, 10], "locrian#2": [0, 2, 3, 5, 6, 8, 10],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11], "melodic_minor": [0, 2, 3, 5, 7, 9, 11],
    "lydian_dominant": [0, 2, 4, 6, 7, 9, 10], "altered": [0, 1, 3, 4, 6, 8, 10],
    "mixolydian_b6": [0, 2, 4, 5, 7, 8, 10], "phrygian_dominant": [0, 1, 4, 5, 7, 8, 10],
    "half_whole": [0, 1, 3, 4, 6, 7, 9, 10], "whole_half": [0, 2, 3, 5, 6, 8, 9, 11],
    "whole_tone": [0, 2, 4, 6, 8, 10],
    "major_pentatonic": [0, 2, 4, 7, 9], "minor_pentatonic": [0, 3, 5, 7, 10],
    "blues": [0, 3, 5, 6, 7, 10], "major_blues": [0, 2, 3, 4, 7, 9],
    "bebop_dominant": [0, 2, 4, 5, 7, 9, 10, 11], "bebop_major": [0, 2, 4, 5, 7, 8, 9, 11],
}

# Default chord-scale per quality family (what a jazz player reaches for first).
CHORD_SCALE = {
    "maj7": "ionian", "6": "ionian", "maj9": "ionian", "69": "ionian", "maj13": "ionian",
    "maj7#11": "lydian", "m7": "dorian", "m9": "dorian", "m11": "dorian", "m6": "dorian",
    "mMaj7": "melodic_minor", "m7b5": "locrian#2", "dim7": "whole_half",
    "7": "mixolydian", "9": "mixolydian", "13": "mixolydian", "7sus4": "mixolydian",
    "7#11": "lydian_dominant", "9#11": "lydian_dominant", "13#11": "lydian_dominant",
    "7b9": "half_whole", "13b9": "half_whole", "7#9": "altered", "7alt": "altered",
    "7b13": "mixolydian_b6", "7b9b13": "phrygian_dominant", "7#5": "whole_tone",
}


def scale_pcs(root, scale: str) -> list[int]:
    r = pc_of(root) if isinstance(root, str) else int(root) % 12
    return [(r + s) % 12 for s in SCALES[scale]]


def chord_scale(sym: str) -> list[int]:
    c = parse_chord(sym)
    q = c["quality"]
    fam = q
    for k in (q, q.replace("M7", "maj7").replace("^7", "maj7").replace("-", "m")):
        if k in CHORD_SCALE:
            fam = k
            break
    sc = CHORD_SCALE.get(fam)
    if sc is None:
        iv = c["intervals"]
        sc = "dorian" if 3 in iv and 10 in iv else "mixolydian" if 10 in iv else "ionian"
    return scale_pcs(c["root"], sc)


# ---------------------------------------------------------------- voicings
def _place(pcs_ordered: list[int], low: int) -> list[int]:
    """Stack pitch classes upward from `low`, each above the previous."""
    out, cur = [], low - 1
    for pc in pcs_ordered:
        n = cur + 1
        while n % 12 != pc:
            n += 1
        out.append(n)
        cur = n
    return out


def _cost(a: list[int], b: list[int]) -> float:
    if not a:
        return 0.0
    # total movement between sorted voices, padded to equal length
    a, b = sorted(a), sorted(b)
    k = min(len(a), len(b))
    return sum(abs(x - y) for x, y in zip(a[:k], b[:k])) + 3 * abs(len(a) - len(b))


def voicing_options(sym: str, style: str = "rootless") -> list[list[int]]:
    """Pitch-class orders (bottom to top) for a voicing style."""
    c = parse_chord(sym)
    r, iv = c["root"], c["intervals"]
    role = chord_role(sym)
    t, s, f = role["third"], role["seventh"], role["fifth"]
    ten = role["tensions"]
    nine = next((p for p in ten if (p - r) % 12 in (1, 2, 3)), None)
    thirteen = next((p for p in ten if (p - r) % 12 in (8, 9)), None)
    eleven = next((p for p in ten if (p - r) % 12 in (5, 6)), None)
    color = nine if nine is not None else (thirteen if thirteen is not None else f)
    opts: list[list[int]] = []
    if style == "shell":
        if t is not None and s is not None:
            opts += [[r, t, s], [r, s, t]]
        else:
            opts += [[r, t if t is not None else f, f if f is not None else r]]
    elif style == "guide":  # two-note 3-7 / 7-3
        if t is not None and s is not None:
            opts += [[t, s], [s, t]]
    elif style == "rootless":  # A: 3-x-7-9, B: 7-9-3-x ; x = 13 on dominants, 5 elsewhere
        dom = 4 in iv and 10 in iv
        half_dim = 3 in iv and 6 in iv and 10 in iv
        # a pianist adds the default colour tones a plain symbol leaves out
        nine_c = nine if nine is not None else ((r + 5) % 12 if half_dim else (r + 2) % 12)
        if dom:
            x = next((p for p in ten if (p - r) % 12 == 8), None)          # b13 if written
            x = x if x is not None else next((p for p in ten if (p - r) % 12 == 6), None)  # #11
            x = x if x is not None else (f if 8 in iv else (r + 9) % 12)  # #5, else 13
        else:
            x = f if f is not None else (r + 9) % 12
        if t is not None and s is not None:
            opts += [[t, x, s, nine_c], [s, nine_c, t, x]]
        else:
            opts += [[(r + i) % 12 for i in iv]]
    elif style == "quartal":
        base = [r, (r + 5) % 12, (r + 10) % 12, (r + 3) % 12] if 3 in iv else [t, (t + 5) % 12, (t + 10) % 12] if t is not None else [r, (r + 5) % 12, (r + 10) % 12]
        opts += [base]
        if s is not None and t is not None:
            opts += [[s, (s + 5) % 12 if (s + 5) % 12 in chord_scale(sym) else t, (s + 10) % 12 if (s + 10) % 12 in chord_scale(sym) else (t + 5) % 12]]
    elif style == "drop2":
        close = [(r + i) % 12 for i in sorted(set(i % 12 for i in iv))][:4]
        if s is not None and len(close) < 4:
            close.append(s)
        for k in range(len(close)):
            inv = close[k:] + close[:k]
            if len(inv) >= 4:
                dropped = [inv[2]] + inv[:2] + inv[3:]
                opts.append(dropped)
    elif style == "close":
        close = [(r + i) % 12 for i in iv if i < 12] + [p for p in (nine,) if p is not None]
        for k in range(len(close)):
            opts.append(close[k:] + close[:k])
    elif style == "spread":  # orchestral: root low, fifth, then third and seventh above
        upper = [p for p in (s, t, color, f) if p is not None]
        opts.append([r, f if f is not None else r] + upper[:3])
    elif style == "upper_structure":  # triad a whole step above a dominant root over 3-7
        if t is not None and s is not None:
            ust = [(r + 2) % 12, (r + 6) % 12, (r + 9) % 12]
            opts.append([t, s] + ust)
    else:
        raise ValueError(f"unknown voicing style {style!r}")
    return [o for o in opts if o]


def voice(sym: str, style: str = "rootless", prev: list[int] | None = None,
          low: int = 48, high: int = 79, top: int | None = None, fallback: bool = True) -> list[int]:
    """Pick the voicing of `style` that moves least from `prev` and stays in [low, high].

    `top` forces the highest note when the voicing is meant to support a melody note.
    When nothing of `style` fits, it thins to a shell, then to guide tones (fallback=False raises).
    Low-interval limit: no interval smaller than a fourth below MIDI 52 except the root-fifth.
    """
    best, best_cost = None, 1e9
    for order in voicing_options(sym, style):
        for start in range(low, low + 12):
            if start % 12 != order[0] % 12:
                continue
            notes = _place(order, start)
            if notes[-1] > high:
                continue
            if top is not None and notes[-1] != top:
                continue
            mud = any(b - a < 5 and a < 52 for a, b in zip(notes, notes[1:]))
            cost = _cost(prev or [], notes) + (12 if mud else 0)
            if prev is None:
                cost += abs((notes[0] + notes[-1]) / 2 - (low + high) / 2) * 0.5
            if cost < best_cost:
                best, best_cost = notes, cost
    if best is None:
        # A pianist thins the chord when the window is tight: four notes -> shell -> guide tones.
        ladder = {"shell": ["guide"], "guide": []}.get(style, ["shell", "guide"])
        for fb in ladder if fallback else []:
            try:
                return voice(sym, fb, prev, low, high, top, fallback=False)
            except ValueError:
                continue
        raise ValueError(f"no {style} voicing of {sym} fits {low}-{high}" + (f" with top {top}" if top else "")
                         + (" (shell and guide tones tried too)" if fallback and ladder else ""))
    return best


def voice_progression(symbols: list[str], style: str = "rootless", low: int = 48, high: int = 79,
                      start: list[int] | None = None) -> list[list[int]]:
    out, prev = [], start
    for s in symbols:
        v = voice(s, style, prev, low, high)
        out.append(v)
        prev = v
    return out
