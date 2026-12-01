"""Instrument tour: each chosen instrument plays a two-bar phrase over a quiet pulse, so a
listener (human or model) can judge each voice on its own.

    python examples/tour.py epiano upright_bass vibes piano drums --out tour_out
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from musiccraft import render, score  # noqa: E402
from musiccraft.instruments import REGISTRY  # noqa: E402

PHRASE = [(0, 1, 0), (1, 0.5, 4), (1.5, 0.5, 7), (2, 1, 11), (3, 1, 14),
          (4, 0.5, 12), (4.5, 0.5, 11), (5, 0.5, 9), (5.5, 0.5, 7), (6, 2, 4)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--out", default="tour_out")
    ap.add_argument("--tempo", type=float, default=110)
    a = ap.parse_args()
    names = a.names or sorted(REGISTRY)
    sc = score.Score("Instrument Tour", tempo=a.tempo, swing=0.6)
    bar = 1
    for nm in names:
        m = REGISTRY[nm]
        tr = sc.track(nm, nm, role="drums" if m["drum"] else "lead", send=0.15, human_ms=0)
        b0 = sc.at(bar)
        sc.section(nm, bar, 3)
        if m["drum"]:
            for i in range(8):
                tr.add(b0 + i, 0.5, 51, 92 if i % 2 else 80)
                tr.add(b0 + i + 0.5, 0.5, 51, 62)
                if i % 2:
                    tr.add(b0 + i, 0.25, 44, 70)
                tr.add(b0 + i, 0.5, 36, 40)
            for t, v in ((1.5, 45), (3.5, 70), (5.5, 45), (6.5, 95)):
                tr.add(b0 + t, 0.25, 38, v)
        else:
            lo, hi = m["range"]
            root = max(lo, min(hi - 15, (lo + hi) // 2 - 7))
            for t, ln, iv in PHRASE:
                tr.add(b0 + t, ln, root + iv, 92 if t % 2 == 0 else 78)
        bar += 3
    sc.mix(target_lufs=-16, reverb="room")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = sc.save(out / "tour.json")
    rep = render.render(score.load(path), out)
    print(rep["wav"], [s["name"] for s in sc.s["sections"]])


if __name__ == "__main__":
    main()
