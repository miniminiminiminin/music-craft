"""Smoke and contract tests: python tests/test_engine.py  (exit 0 = pass)."""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(ROOT))

from musiccraft import check, export, fx, render, score, theory  # noqa: E402
from musiccraft.instruments import REGISTRY  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)


# theory
ok(theory.midi("C4") == 60 and theory.midi("Bb2") == 46, "note names")
ok(theory.chord_pcs("G7") == {7, 11, 2, 5}, "G7 pcs")
ok(theory.parse_chord("Bb7#11/D")["bass"] == 2, "slash bass")
v = theory.voice("Dm9", "rootless", None, 48, 72)
ok(all(48 <= x <= 72 for x in v) and len(v) == 4, f"rootless Dm9 {v}")
prog = theory.voice_progression(["Dm7", "G7", "Cmaj7"], "rootless", 48, 72)
moves = [sum(abs(a - b) for a, b in zip(x, y)) for x, y in zip(prog, prog[1:])]
ok(max(moves) <= 8, f"ii-V-I voice leading moves {moves}")

# swing
ok(abs(score.swing_beat(1.5, 0.66) - 1.66) < 1e-9 and score.swing_beat(2.0, 0.66) == 2.0, "swing map")
ok(score.swing_beat(1 + 1 / 3, 0.62) == 1 + 1 / 3 and score.swing_beat(2 + 2 / 3, 0.62) == 2 + 2 / 3,
   "triplet positions pass through swing")
_s = {"tempo": 120, "swing": 0.62, "tracks": []}
_t = {"name": "x", "human_ms": 0, "human_vel": 0,
      "_notes": [score.Note(0.5, 0.5, 60, 90), score.Note(1.5, 0.5, 60, 90, {"straight": True})]}
_p = score.performed(_s, _t)
ok(abs(_p[0][0] - 0.31) < 1e-6 and abs(_p[1][0] - 0.75) < 1e-6, f"straight flag {[round(x[0], 3) for x in _p]}")

# voicing thins instead of failing in a tight comping window
v = theory.voice("A7b9", "rootless", None, 50, 65)
ok(all(50 <= x <= 65 for x in v) and len(v) >= 2, f"rootless fallback {v}")
try:
    theory.voice("A7b9", "rootless", None, 50, 65, fallback=False)
    ok(False, "fallback=False should raise")
except ValueError:
    pass

# excerpt keeps the passage's tempo changes
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("mc", ROOT / "mc.py")
mc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mc)
_s = {"tempo": [{"beat": 0, "bpm": 150}, {"beat": 36, "bpm": 120}], "meter": [4, 4], "tracks": []}
_e = mc._excerpt(_s, 9, 12)
ok(_e["tempo"] == [{"beat": 0.0, "bpm": 150.0}, {"beat": 4.0, "bpm": 120.0}], f"excerpt tempo {_e['tempo']}")

# a mono string track keeps double stops ringing together, and a slur reaches the export as overlap
_s = {"tempo": 60, "swing": 0.5, "tracks": []}
_t = {"name": "vn", "instrument": "violin", "human_ms": 0, "human_vel": 0,
      "_notes": [score.Note(0, 1, 69, 90), score.Note(0, 1, 76, 90), score.Note(1, 1, 71, 90, {"slur": True})]}
_x = render.render_track(_s, _t)
_spec = np.abs(np.fft.rfft(_x[0, int(0.3 * fx.SR):int(0.8 * fx.SR)]))
_fq = np.fft.rfftfreq(int(0.5 * fx.SR), 1 / fx.SR)
_pk = lambda f: _spec[(_fq > f * 0.98) & (_fq < f * 1.02)].max()  # noqa: E731
ok(_pk(659.3) > 0.2 * _pk(440.0), "double stop: upper note cut by the mono trim")
_rows = list(export._performed_beats(_s, _t))
ok(_rows[0][1] > 1.0 and _rows[1][1] > 1.0, f"slur overlap in export {[r[1] for r in _rows]}")

# a lead 12 dB under its accompaniment in the melody band is reported buried; at parity it is not
_n = fx.SR * 4
_tone = lambda f, g: np.vstack([g * np.sin(2 * np.pi * f * np.arange(_n) / fx.SR)] * 2)  # noqa: E731
_sb = {"tempo": 120, "meter": [4, 4], "tracks": [{"role": "lead"}, {"role": "comp"}]}
ok(render.lead_buried(_sb, [_tone(1000, 0.05), _tone(1500, 0.2)], _n)["pct"] == 100, "lead buried not found")
ok(render.lead_buried(_sb, [_tone(1000, 0.2), _tone(1500, 0.2)], _n)["pct"] == 0, "lead at parity flagged")

# sustain pedal: a short note under the pedal rings to the pedal-up, and the MIDI carries CC64
_s = {"tempo": 60, "swing": 0.5, "tracks": []}
_t = {"name": "pno", "instrument": "piano", "human_ms": 0, "human_vel": 0, "pedal": [[0, 3]],
      "_notes": [score.Note(0, 0.5, 60, 90)]}
_x = render.render_track(_s, _t)
_rms = lambda a, b: float(np.sqrt(np.mean(_x[:, int(a * fx.SR):int(b * fx.SR)] ** 2)))  # noqa: E731
ok(_rms(1.5, 2.5) > 0.05 * _rms(0.0, 0.5), "pedal: note was damped before the pedal lifted")
with tempfile.TemporaryDirectory() as _d:
    _m = export.to_midi({"tempo": 60, "tracks": [dict(_t, notes=[[0, 0.5, 60, 90]])], "title": "p"},
                        Path(_d) / "p.mid").read_bytes()
ok(bytes([0xB0, 64, 127]) in _m, "pedal: no CC64 in MIDI")

# every instrument renders finite audio of sane level
rng = np.random.default_rng(0)
for nm, m in REGISTRY.items():
    lo, hi = m["range"]
    p = 38 if m["drum"] else (lo + hi) // 2
    x = np.atleast_2d(m["fn"](p, 100, 0.6, rng, {}))
    pk = float(np.max(np.abs(x)))
    ok(np.all(np.isfinite(x)), f"{nm}: non-finite samples")
    ok(0.01 < pk < 1.5, f"{nm}: peak {pk:.3f} out of range")

# end to end on a tiny score
sc = score.Score("Test Tune", tempo=120, key="C", swing=0.6)
sc.section("A", 1, 2)
for bar, sym in ((1, "Dm7"), (2, "G7")):
    sc.chord(bar, 1, sym)
bass = sc.track("Bass", "upright_bass", role="bass")
for i, p in enumerate(["D2", "F2", "A2", "C3", "G2", "B2", "D3", "F2"]):
    bass.add(i, 1, p, 90)
keys = sc.track("Keys", "epiano", role="comp")
keys.chord(0, 2, theory.voice("Dm7", "rootless", None, 50, 70), 70)
keys.chord(4, 2, theory.voice("G7", "rootless", None, 50, 70), 70)
dr = sc.track("Drums", "drums", role="drums")
for b in range(8):
    dr.add(b, 0.5, 51, 80)
    dr.add(b + 0.5, 0.5, 51, 60)
sc.mix(target_lufs=-16)
with tempfile.TemporaryDirectory() as d:
    path = sc.save(Path(d) / "s.json")
    s = score.load(path)
    r = check.check(s)
    ok(not r["fail"], f"check fails: {r['fail']}")
    rep = render.render(s, d, log=lambda *_: None)
    ok(abs(rep["lufs"] + 16) < 1.0, f"loudness {rep['lufs']}")
    ok(rep["true_peak_db"] <= -0.8, f"true peak {rep['true_peak_db']}")
    mid = export.to_midi(s, Path(d) / "s.mid")
    ok(mid.read_bytes()[:4] == b"MThd", "midi header")
    dp = export.to_dawproject(s, Path(d) / "s.dawproject")
    with zipfile.ZipFile(dp) as z:
        names = set(z.namelist())
        xml = z.read("project.xml").decode()
    ok({"project.xml", "metadata.xml"} <= names, "dawproject members")
    import xml.etree.ElementTree as ET
    root = ET.fromstring(xml)
    ok(root.tag == "Project" and len(root.findall(".//Note")) == sum(len(t["_notes"]) for t in s["tracks"]),
       "dawproject notes")
    # swing reached the export: the off-beat ride note sits at 0.6, not 0.5
    times = sorted(float(n.get("time")) for n in root.findall(".//Note") if n.get("key") == "51")
    ok(abs(times[1] - 0.6) < 1e-6, f"swing in export {times[:3]}")
    # feel reaches the export: a track laid back 50 ms at the score's tempo
    s2 = json.loads(json.dumps({k: v for k, v in s.items() if k != "tracks"}))
    s2["tracks"] = [dict(s["tracks"][0], feel_ms=50)]
    fb = [b for b, *_ in export._performed_beats(s2, s2["tracks"][0])]
    base = [b for b, *_ in export._performed_beats(s, s["tracks"][0])]
    want = 0.05 * score.TempoMap(s["tempo"]).bpm_at(0) / 60
    ok(abs((fb[1] - base[1]) - want) < 1e-6, f"feel in export {fb[1] - base[1]:.4f} vs {want:.4f}")

# loudness meter against a known signal: 1 kHz sine at -20 dBFS peak -> about -23 LUFS (stereo +3)
t = np.arange(fx.SR * 3) / fx.SR
sig = 0.1 * np.sin(2 * np.pi * 997 * t)
l = fx.lufs(np.vstack([sig, sig]))
ok(abs(l - (-20.0)) < 0.6, f"BS.1770 sine reads {l:.2f}, expected about -20.0")

print("PASS" if not fails else "FAIL\n" + "\n".join(fails))
sys.exit(1 if fails else 0)
