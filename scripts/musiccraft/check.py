"""Score lint: playability, register, clashes, melody shape, form and energy arc.

Findings are FAIL (wrong notes, unplayable, broken file) or WARN (a craft risk the
composer must look at and either fix or keep on purpose). The energy arc is printed so
the composer can see the shape of the whole piece at once.
"""
from __future__ import annotations

import statistics
from collections import defaultdict

from .instruments import info
from .score import bar_beat, length_beats
from .theory import chord_pcs, chord_role, name, parse_chord

# Comfortable (idiomatic) ranges; outside them is legal but strained or weak.
COMFORT = {
    "upright_bass": (28, 55), "electric_bass": (28, 60), "piano": (28, 100), "epiano": (36, 91),
    "vibes": (53, 89), "guitar_jazz": (40, 79), "guitar_nylon": (40, 81), "flute": (62, 93),
    "clarinet": (52, 86), "oboe": (60, 86), "bassoon": (34, 67), "sax_alto": (51, 79), "sax_tenor": (46, 74),
    "trumpet": (55, 79), "trombone": (40, 70), "french_horn": (41, 72), "tuba": (29, 58),
    "violin": (55, 96), "viola": (48, 84), "cello": (36, 76), "contrabass": (28, 55), "strings": (36, 96),
    "choir": (43, 79), "harp": (28, 96), "timpani": (40, 57),
}
BREATH_S = {"flute": 7, "clarinet": 9, "oboe": 8, "bassoon": 8, "sax_alto": 8, "sax_tenor": 8, "trumpet": 7,
            "trombone": 7, "french_horn": 7, "tuba": 5, "choir": 7}


def _chord_at(s, beat):
    meter = tuple(s.get("meter", [4, 4]))
    cur = None
    for c in sorted(s.get("chords", []), key=lambda c: bar_beat(c["bar"], c["beat"], meter)):
        if bar_beat(c["bar"], c["beat"], meter) <= beat + 1e-6:
            cur = c["sym"]
    return cur


def _list(s, beats, k=6):
    """The first k locations as bar numbers, so a warning says where to look."""
    meter = tuple(s.get("meter", [4, 4]))
    per = meter[0] * 4 / meter[1]
    bars = sorted({int(b // per) + 1 for b in beats})
    more = f" (+{len(bars) - k} more)" if len(bars) > k else ""
    return "bars " + ", ".join(map(str, bars[:k])) + more


def _where(s, beat):
    meter = s.get("meter", [4, 4])
    per = meter[0] * 4 / meter[1]
    return f"bar {int(beat // per) + 1} beat {beat % per / (4 / meter[1]) + 1:g}"


def check(s: dict) -> dict:
    fails, warns, notes_out = [], [], []
    meter = s.get("meter", [4, 4])
    per_bar = meter[0] * 4 / meter[1]
    total = length_beats(s)
    bars = int(total // per_bar) + 1

    for c in s.get("chords", []):
        try:
            parse_chord(c["sym"])
        except ValueError as e:
            fails.append(f"chord {c['sym']} at bar {c['bar']}: {e}")

    lead = None
    for t in s["tracks"]:
        try:
            meta = info(t["instrument"])
        except KeyError as e:
            fails.append(str(e))
            continue
        ns = t["_notes"]
        if not ns:
            warns.append(f"{t['name']}: no notes")
            continue
        lo, hi = meta["range"]
        clo, chi = COMFORT.get(t["instrument"], (lo, hi))
        out = [n for n in ns if not meta["drum"] and not lo <= n.pitch <= hi]
        if out:
            fails.append(f"{t['name']}: {len(out)} notes outside {t['instrument']} range {name(lo)}-{name(hi)}, "
                         f"first {name(out[0].pitch)} at {_where(s, out[0].beat)}")
        strain = [n for n in ns if not meta["drum"] and lo <= n.pitch <= hi and not clo <= n.pitch <= chi]
        if strain and len(strain) / len(ns) > 0.1:
            warns.append(f"{t['name']}: {len(strain)}/{len(ns)} notes outside the comfortable range "
                         f"{name(clo)}-{name(chi)}")
        if meta["mono"]:
            srt = sorted(ns, key=lambda n: n.beat)  # notes starting together are a double stop, not overlap
            over = sum(1 for a, b in zip(srt, srt[1:]) if b.beat < a.beat + a.length - 0.05 and b.beat - a.beat > 0.08)
            if over > max(2, len(ns) * 0.05):
                warns.append(f"{t['name']}: {over} overlapping notes on a one-voice instrument (they will be cut legato)")
        # machine-flat figuration: 16+ running short notes whose velocities barely move
        if not meta["drum"] and t.get("role") != "pad" and ns:
            flat, run = [], []
            for n in sorted(ns, key=lambda n: n.beat) + [None]:
                if n is not None and n.length <= 0.5 and (not run or n.beat - run[-1].beat <= 0.51):
                    run.append(n)
                    continue
                if len(run) >= 16 and statistics.pstdev([m.vel for m in run]) < 6:
                    flat.append(run[0].beat)
                run = [n] if n is not None and n.length <= 0.5 else []
            if flat:
                warns.append(f"{t['name']}: {len(flat)} runs of fast notes with flat velocity (spread under 6), "
                             f"at {_list(s, flat)}; accent beat groups and shape each run")
        if t.get("role") == "lead":
            lead = t
        # breath / phrase length for winds and voices
        if t["instrument"] in BREATH_S:
            bpm = s["tempo"] if isinstance(s["tempo"], (int, float)) else s["tempo"][0]["bpm"]
            limit = BREATH_S[t["instrument"]] * bpm / 60
            run_start, prev_end = ns[0].beat, ns[0].beat + ns[0].length
            for n in ns[1:]:
                if n.beat - prev_end >= 0.5:
                    run_start = n.beat
                prev_end = max(prev_end, n.beat + n.length)
                if prev_end - run_start > limit:
                    warns.append(f"{t['name']}: phrase from {_where(s, run_start)} runs past a breath "
                                 f"({BREATH_S[t['instrument']]} s) without a rest of an eighth or more")
                    break
        # low-register mud inside a chordal part
        if not meta["drum"] and t.get("role") != "bass":
            by_onset = defaultdict(list)
            for n in ns:
                by_onset[round(n.beat, 3)].append(n.pitch)
            mud = [b for b, ps in sorted(by_onset.items())
                   if any(y - x < 5 and x < 50 for x, y in zip(sorted(ps), sorted(ps)[1:]))]
            if mud:
                warns.append(f"{t['name']}: {len(mud)} chords with an interval smaller than a fourth below D3 (mud), "
                             f"at {_list(s, mud)}")

    # bass against chords
    if s.get("chords"):
        for t in s["tracks"]:
            if t.get("role") != "bass":
                continue
            bad = []
            for n in t["_notes"]:
                strong = abs(n.beat % per_bar) < 1e-3
                sym = _chord_at(s, n.beat)
                if strong and sym:
                    c = parse_chord(sym)
                    if n.pitch % 12 not in chord_pcs(sym) and n.pitch % 12 != c["bass"]:
                        bad.append(n.beat)
            if bad:
                warns.append(f"{t['name']}: {len(bad)} downbeats where the bass is not a chord tone, at {_list(s, bad)}")

    # melody shape and melody/accompaniment clashes
    if lead:
        ns = lead["_notes"]
        ps = [n.pitch for n in ns]
        span = max(ps) - min(ps)
        notes_out.append(f"lead range {name(min(ps))}-{name(max(ps))} ({span} semitones)")
        # the melodic line: the top note of each onset (a double stop is one event), split at rests
        line, prev = [], None
        for n in sorted(ns, key=lambda n: n.beat):
            if line and n.beat - prev < 0.08:  # a chain of close onsets is one (rolled) chord
                if n.pitch > line[-1].pitch:
                    line[-1] = n
            else:
                line.append(n)
            prev = n.beat
        joined = lambda a, b: b.beat - (a.beat + a.length) < 1.0  # noqa: E731  (a rest of a beat or more frees the register)
        big = [(a, b) for a, b in zip(line, line[1:]) if abs(b.pitch - a.pitch) > 12 and joined(a, b)]
        if big:
            warns.append(f"lead: {len(big)} leaps wider than an octave, at {_list(s, [b.beat for _, b in big])}")
        unrec = []
        for a, b, c in zip(line, line[1:], line[2:]):
            leap = b.pitch - a.pitch
            if abs(leap) >= 7 and joined(a, b) and joined(b, c) and not (0 < abs(c.pitch - b.pitch) <= 2 and (c.pitch - b.pitch) * leap < 0):
                unrec.append(b.beat)
        if len(unrec) > len(line) * 0.08:
            warns.append(f"lead: {len(unrec)} large leaps not recovered by a step back, at {_list(s, unrec)}")
        hi_beat = ns[ps.index(max(ps))].beat
        pos = hi_beat / max(total, 1)
        notes_out.append(f"lead high point {name(max(ps))} at {_where(s, hi_beat)} ({pos:.0%} through)")
        if pos < 0.35:
            warns.append(f"lead: the highest note comes {pos:.0%} through; the climax usually lands 60-80% in")
        tops = sum(1 for p in ps if p == max(ps))
        if tops > 3:
            warns.append(f"lead: the peak note {name(max(ps))} is hit {tops} times; a climax works once")
        # clashes: accompaniment a minor 2nd / minor 9th against a held lead note on a strong beat
        clash = []
        acc = [n for t in s["tracks"] if t is not lead and not info(t["instrument"])["drum"] for n in t["_notes"]]
        for n in ns:
            if n.length < 0.75 or abs(n.beat % 1) > 1e-3:
                continue
            for m in acc:
                if m.beat <= n.beat + 1e-3 < m.beat + m.length and abs(m.pitch - n.pitch) in (1, 13) and m.pitch < n.pitch + 1:
                    clash.append(n.beat)
                    break
        if clash:
            warns.append(f"lead: {len(clash)} held notes with a semitone/minor-ninth clash in the accompaniment, "
                         f"at {_list(s, clash)}")
        # avoid notes over the harmony
        if s.get("chords"):
            avoid = []
            for i, n in enumerate(line):
                if n.length < 1.0:
                    continue
                sym = _chord_at(s, n.beat)
                if not sym:
                    continue
                r = chord_role(sym)
                c = parse_chord(sym)
                pc = n.pitch % 12
                if r["third"] is not None and pc == (r["third"] + 1) % 12 and 4 in c["intervals"]:
                    nx = line[i + 1] if i + 1 < len(line) else None
                    if nx and nx.pitch % 12 == r["third"] and 0 < n.pitch - nx.pitch <= 2:
                        continue  # a 4-3 suspension: the clash is the point, and it resolves
                    avoid.append(n.beat)  # natural 11 held over a major third
            if avoid:
                warns.append(f"lead: {len(avoid)} long notes a half step above a major third (the avoid note), "
                             f"at {_list(s, avoid)}")

    # repetition: identical bars in the lead
    if lead:
        bars_sig = defaultdict(list)
        for n in lead["_notes"]:
            bars_sig[int(n.beat // per_bar)].append((round(n.beat % per_bar, 2), n.pitch, round(n.length, 2)))
        seen = defaultdict(list)
        for b, sig in bars_sig.items():
            seen[tuple(sig)].append(b)
        worst = max(seen.values(), key=len) if seen else []
        if len(worst) > 3:
            warns.append(f"lead: one bar repeats {len(worst)} times verbatim (bars "
                         f"{', '.join(str(b + 1) for b in sorted(worst)[:8])}); vary it after three")

    # energy arc per section (notes per beat x mean velocity)
    arc = []
    secs = s.get("sections") or [{"name": f"bars {i+1}-{min(i+8, bars)}", "bar": i + 1, "bars": 8}
                                 for i in range(0, bars, 8)]
    for sec in secs:
        b0 = bar_beat(sec["bar"], 1, tuple(meter))
        b1 = b0 + sec["bars"] * per_bar
        cnt, vel = 0, 0
        for t in s["tracks"]:
            for n in t["_notes"]:
                if b0 <= n.beat < b1:
                    cnt += 1
                    vel += n.vel
        dens = cnt / max(1, b1 - b0)
        mv = vel / cnt if cnt else 0
        arc.append((sec["name"], round(dens, 2), round(mv), round(dens * mv / 10, 1)))
    if len(arc) >= 4:
        energies = [a[3] for a in arc]
        peak_i = energies.index(max(energies))
        if peak_i < len(arc) * 0.4:
            warns.append(f"form: the energy peak is in section {arc[peak_i][0]} ({peak_i + 1}/{len(arc)}); "
                         "a piece usually builds toward its last third")
        if max(energies) - min(energies) < 0.15 * max(energies):
            warns.append("form: sections differ by less than 15% in energy; the piece will feel flat")
    return {"fail": fails, "warn": warns, "info": notes_out, "arc": arc, "bars": bars,
            "seconds": None}


def format_report(r: dict) -> str:
    lines = [f"bars: {r['bars']}"]
    lines += [f"FAIL  {f}" for f in r["fail"]]
    lines += [f"WARN  {w}" for w in r["warn"]]
    lines += [f"info  {i}" for i in r["info"]]
    if r["arc"]:
        lines.append("energy arc (section, notes/beat, mean vel, energy):")
        top = max(a[3] for a in r["arc"]) or 1
        for nm, d, v, e in r["arc"]:
            lines.append(f"  {nm:<14} {d:>5} {v:>4} {e:>6}  " + "#" * int(30 * e / top))
    lines.append("RESULT " + ("FAIL" if r["fail"] else "PASS"))
    return "\n".join(lines)
