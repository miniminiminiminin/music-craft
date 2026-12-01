#!/usr/bin/env python3
"""music-craft command line.

  python mc.py instruments                         list virtual instruments (range, grade)
  python mc.py check   score.json                  lint the score (FAIL / WARN, energy arc)
  python mc.py render  score.json [--out DIR] [--stems] [--seed N] [--from-bar A --to-bar B]
  python mc.py export  score.json [--out DIR]      score.mid + score.dawproject
  python mc.py measure song.wav [--target -16]     loudness, peaks, balance, stereo, gaps
  python mc.py build   score.json [--out DIR]      check + render + export + measure in one go
  python mc.py chord   "Dm9" [--style rootless --low 48 --high 72]   spell and voice a chord
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from musiccraft import check as chk  # noqa: E402
from musiccraft import export, measure, render, score, theory  # noqa: E402
from musiccraft.instruments import REGISTRY  # noqa: E402


def _excerpt(s, a, b):
    meter = tuple(s.get("meter", [4, 4]))
    b0, b1 = score.bar_beat(a, 1, meter), score.bar_beat(b + 1, 1, meter)
    s = copy.deepcopy(s)
    tm = score.TempoMap(s["tempo"])  # keep the excerpt's own tempo changes (a ritardando, a new section tempo)
    pts = [{"beat": 0.0, "bpm": tm.bpm_at(b0)}] + [{"beat": b - b0, "bpm": bpm} for b, bpm in tm.pts if b0 < b < b1]
    s["tempo"] = pts if len(pts) > 1 else pts[0]["bpm"]
    for t in s["tracks"]:
        t["_notes"] = [score.Note(n.beat - b0, min(n.length, b1 - n.beat), n.pitch, n.vel, n.extra)
                       for n in t["_notes"] if b0 <= n.beat < b1]
    s["title"] = f"{s.get('title', 'song')} bars {a}-{b}"
    return s


def main(argv=None):
    ap = argparse.ArgumentParser(description="music-craft")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("instruments")
    for c in ("check", "render", "export", "build"):
        p = sub.add_parser(c)
        p.add_argument("score")
        p.add_argument("--out", default=None)
        p.add_argument("--stems", action="store_true")
        p.add_argument("--seed", type=int, default=7)
        p.add_argument("--from-bar", type=int, default=None)
        p.add_argument("--to-bar", type=int, default=None)
    p = sub.add_parser("measure")
    p.add_argument("wav")
    p.add_argument("--target", type=float, default=None)
    p = sub.add_parser("chord")
    p.add_argument("symbol")
    p.add_argument("--style", default="rootless")
    p.add_argument("--low", type=int, default=48)
    p.add_argument("--high", type=int, default=79)
    a = ap.parse_args(argv)

    if a.cmd == "instruments":
        for k, m in sorted(REGISTRY.items(), key=lambda kv: (kv[1]["family"], kv[0])):
            lo, hi = m["range"]
            print(f"{k:<15} {m['family']:<11} grade {m['grade']}  {theory.name(lo)}-{theory.name(hi)}"
                  f"{'  mono' if m['mono'] else ''}{'  GM drum map' if m['drum'] else ''}")
        return 0
    if a.cmd == "measure":
        print(json.dumps(measure.measure(a.wav, a.target), indent=1))
        return 0
    if a.cmd == "chord":
        c = theory.parse_chord(a.symbol)
        v = theory.voice(a.symbol, a.style, None, a.low, a.high)
        print(json.dumps({"symbol": a.symbol, "pcs": sorted(theory.chord_pcs(a.symbol)),
                          "scale": [theory.PC_NAME_FLAT[p] for p in theory.chord_scale(a.symbol)],
                          "voicing": v, "names": [theory.name(x) for x in v], "root": c["root"]}))
        return 0

    s = score.load(a.score)
    if a.from_bar:
        s = _excerpt(s, a.from_bar, a.to_bar or a.from_bar + 7)
    out = Path(a.out or Path(a.score).with_suffix("").as_posix() + "_out")
    rc = 0
    if a.cmd in ("check", "build"):
        r = chk.check(s)
        print(chk.format_report(r))
        if r["fail"]:
            rc = 1
            if a.cmd == "build":
                print("build stopped: fix the FAIL lines first")
                return rc
    if a.cmd in ("export", "build"):
        out.mkdir(parents=True, exist_ok=True)
        stem = render._slug(s.get("title", "song"))
        m = export.to_midi(s, out / f"{stem}.mid")
        d = export.to_dawproject(s, out / f"{stem}.dawproject")
        print(f"export {m}\nexport {d}")
    if a.cmd in ("render", "build"):
        t0 = time.time()
        rep = render.render(s, out, seed=a.seed, stems=a.stems)
        print(f"render {rep['wav']}  {rep['seconds']} s  {rep['lufs']} LUFS  {rep['true_peak_db']} dBTP"
              f"  ({time.time() - t0:.0f} s)")
        meas = measure.measure(rep["wav"], s.get("mix", {}).get("target_lufs", -16))
        (out / "measure.json").write_text(json.dumps(meas, indent=1), encoding="utf-8")
        print("measure", json.dumps({k: meas[k] for k in ("lufs", "lra_lu", "true_peak_db", "crest_db",
                                                          "bands_db_vs_mid", "stereo_correlation", "flags")}))
    return rc


if __name__ == "__main__":
    sys.exit(main())
