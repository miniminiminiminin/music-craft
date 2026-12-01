"""Score -> stems -> mix -> master WAV."""
from __future__ import annotations

import json
import zlib
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from . import dsp, fx
from .instruments import DRUM_PAN, GM_DRUMS, info
from .score import performed

SR = dsp.SR

# Starting points by role; a track's own fields override them.
ROLE_DEFAULTS = {
    "bass": {"eq": [["highpass", 38], ["peak", 250, -2, 1.0]], "comp": {"threshold_db": -20, "ratio": 3, "attack_ms": 15, "release_ms": 150}, "send": 0.06},
    "drums": {"eq": [["highpass", 30]], "comp": {"threshold_db": -16, "ratio": 2, "attack_ms": 20, "release_ms": 120}, "send": 0.12},
    "comp": {"eq": [["highpass", 110], ["peak", 350, -2, 1.0]], "comp": None, "send": 0.18},
    "lead": {"eq": [["highpass", 140]], "comp": {"threshold_db": -20, "ratio": 2, "attack_ms": 12, "release_ms": 140}, "send": 0.2},
    "pad": {"eq": [["highpass", 160], ["peak", 400, -2, 1.0]], "comp": None, "send": 0.3},
    "": {"eq": [["highpass", 60]], "comp": None, "send": 0.15},
}


def _phrases(notes: list) -> list:
    """Join slurred notes into one event per bow stroke for a physical string model: the first note
    carries the whole phrase in extra `_phrase` (times relative to it). Chord notes stay apart."""
    out, cur = [], None
    for st, du, p, v, ex in notes:
        joinable = (cur is not None and ex.get("slur") and "_grp" not in ex and "_grp" not in cur[4]
                    and st - (cur[0] + max(t0 + d for t0, d, *_ in cur[4]["_phrase"])) < 0.08)
        if joinable:
            cur[4]["_phrase"].append((st - cur[0], du, p, v, ex))
            continue
        cur = [st, du, p, v, {**ex, "_phrase": [(0.0, du, p, v, ex)]}]
        out.append(cur)
    return [(st, max(t0 + d for t0, d, *_ in ex["_phrase"]), p, v, ex) for st, du, p, v, ex in out]


def render_track(s: dict, t: dict, seed: int = 7) -> np.ndarray:
    meta = info(t["instrument"])
    fn = meta["fn"]
    prm = dict(t.get("params", {}))
    notes = performed(s, t, seed)
    if not notes:
        return np.zeros((2, SR))
    if t.get("pedal"):  # sustain pedal spans [[down_beat, up_beat], ...]: dampers land at pedal up
        from .score import TempoMap
        tm = TempoMap(s["tempo"])
        spans = [(tm.sec(a), tm.sec(b)) for a, b in t["pedal"]]
        held = []
        for st, du, p, v, ex in notes:
            for a, b in spans:
                if a - 0.02 <= st < b or a <= st + du < b:
                    ex = {**ex, "_pedal": 1.0}
                    if st + du < b:
                        du = b - st
                    break
            held.append((st, du, p, v, ex))
        notes = held
    if meta["mono"]:  # one voice: a new note cuts the previous one (legato)
        notes = sorted(notes, key=lambda n: n[0])
        # a chord is a chain of onsets each within 40 ms of the one before (a double stop, or a
        # triple or quadruple stop rolled string by string): its notes ring together and are cut
        # by the next note after the chain
        first = list(range(len(notes)))
        for i in range(1, len(notes)):
            if notes[i][0] - notes[i - 1][0] < 0.04:
                first[i] = first[i - 1]
        last = list(first)
        for i in range(len(notes) - 1, -1, -1):
            last[i] = i if i + 1 >= len(notes) or first[i + 1] != first[i] else last[i + 1]
        trimmed = []
        for i, (st, du, p, v, ex) in enumerate(notes):
            ex = dict(ex)
            g, j = first[i], last[i] + 1
            if j - g > 1:  # a chord: its notes share one bow stroke
                ex["_grp"], ex["_grp_i"] = round(notes[g][0], 3), i - g
            if j < len(notes):
                du = min(du, max(0.03, notes[j][0] - st + 0.01))
                if notes[j][0] - (st + du) < 0.05:
                    ex["_tie_out"] = True  # the string goes straight on into the next note
            if ex.get("slur") and g > 0:
                ex["_prev_p"] = max(n[2] for n in notes[first[g - 1]:g])  # the line's last note
            trimmed.append((st, du, p, v, ex))
        notes = trimmed
        if prm.get("model") == "physical":
            notes = _phrases(notes)
    end = max(st + du for st, du, *_ in notes) + 8.0
    out = np.zeros((2, int(end * SR)))
    rng = np.random.default_rng(zlib.crc32(f"{seed}-{t['name']}".encode()))
    for st, du, p, v, ex in notes:
        p_eff = p + ex.get("bend", 0) / 100.0 if "bend" in ex else p
        x = fn(p_eff if not meta["drum"] else p, v, du, rng, {**prm, **ex, "_t0": st})
        x = np.atleast_2d(x)
        if x.shape[0] == 1:
            if meta["drum"]:
                gl, gr = dsp.pan_gains(DRUM_PAN.get(GM_DRUMS.get(p, ""), 0.0) * prm.get("width", 1.0))
                x = np.vstack([x[0] * gl, x[0] * gr]) * 1.41
            else:
                x = np.vstack([x[0], x[0]])
        i0 = int(st * SR)
        i1 = min(out.shape[1], i0 + x.shape[1])
        out[:, i0:i1] += x[:, : i1 - i0]
    return out


def process_track(x: np.ndarray, t: dict) -> tuple[np.ndarray, float]:
    d = ROLE_DEFAULTS.get(t.get("role", ""), ROLE_DEFAULTS[""])
    bands = t.get("eq", d["eq"])
    if bands:
        x = fx.eq(x, bands)
    for name in t.get("fx", []):
        if name == "rotary_slow":
            x = fx.rotary(x, "slow")
        elif name == "rotary_fast":
            x = fx.rotary(x, "fast")
        elif name == "chorus":
            x = fx.chorus(x)
        elif name == "tremolo_pan":
            x = fx.tremolo_pan(x)
        elif name.startswith("saturate"):
            x = fx.saturate(x, float(name.split(":")[1]) if ":" in name else 3.0)
    comp = t.get("comp", d["comp"])
    gr = 0.0
    if comp:
        x, gr = fx.compress(x, **comp)
    pan = float(t.get("pan", 0.0))
    if pan:
        m = x.mean(axis=0)
        sdiff = (x[0] - x[1]) / 2
        gl, gr_ = dsp.pan_gains(pan)
        x = np.vstack([m * gl * 1.41 + sdiff * 0.5, m * gr_ * 1.41 - sdiff * 0.5])
    x = x * dsp.undb(float(t.get("gain_db", 0.0)))
    return x, gr


def lead_buried(s: dict, tracks: list, n: int, win_s: float = 1.0, margin_db: float = 6.0) -> dict | None:
    """Where the lead track sits margin_db or more under everything else in the band the ear follows
    a melody in (0.5-5 kHz). Measured on the processed tracks, before the room: the room never
    rescues a buried line."""
    li = next((i for i, t in enumerate(s["tracks"]) if t.get("role") == "lead"), None)
    if li is None or len(tracks) < 2:
        return None
    from .score import TempoMap

    def band(x):
        y = np.zeros(n)
        y[: x.shape[1]] = x.mean(axis=0)
        return fx.eq(np.vstack([y, y]), [["highpass", 500], ["lowpass", 5000]])[0]

    lead = band(tracks[li])
    rest = band(sum(np.pad(x, ((0, 0), (0, n - x.shape[1]))) for i, x in enumerate(tracks) if i != li))
    w = int(win_s * SR)
    tm = TempoMap(s["tempo"])
    per_bar = s.get("meter", [4, 4])[0] * 4 / s.get("meter", [4, 4])[1]
    grid = np.arange(0, n / SR * 8 + 8, 0.25)
    secs = np.array([tm.sec(b) for b in grid])
    # sections whose "tune" names another track hand the foreground over on purpose (a duo's partner)
    lead_name = s["tracks"][li].get("name")
    handed = set()
    for sec in s.get("sections", []):
        if sec.get("tune") and sec["tune"] != lead_name:
            handed.update(range(sec["bar"], sec["bar"] + sec["bars"]))
    active = bad = 0
    bars = []
    for i0 in range(0, n - w, w):
        bar = int(np.interp(i0 / SR, secs, grid) // per_bar) + 1
        if bar in handed:
            continue
        lr = float(np.sqrt(np.mean(lead[i0:i0 + w] ** 2)))
        rr = float(np.sqrt(np.mean(rest[i0:i0 + w] ** 2)))
        if lr < 10 ** (-50 / 20):
            continue  # the lead is resting
        active += 1
        if dsp.db(lr) < dsp.db(rr + 1e-12) - margin_db:
            bad += 1
            if not bars or bars[-1] != bar:
                bars.append(bar)
    if not active:
        return None
    return {"pct": round(100 * bad / active, 1), "bars": bars}


def render(s: dict, out_dir, seed: int = 7, stems: bool = False, log=print) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    mix_cfg = s.get("mix", {})
    rv = mix_cfg.get("reverb", "room")
    rv_kind = rv if isinstance(rv, str) else rv.get("type", "room")
    rv_rt = None if isinstance(rv, str) else rv.get("rt60")
    rv_pd = None if isinstance(rv, str) else rv.get("predelay_ms")
    tracks, sends = [], []
    report = {"tracks": []}
    for t in s["tracks"]:
        log(f"  render {t['name']} ({t['instrument']}, {len(t['_notes'])} notes)")
        raw = render_track(s, t, seed)
        wet, gr = process_track(raw, t)
        d = ROLE_DEFAULTS.get(t.get("role", ""), ROLE_DEFAULTS[""])
        send = t.get("send")
        send = d["send"] if send is None else float(send)
        tracks.append(wet)
        sends.append(wet * send)
        report["tracks"].append({"name": t["name"], "peak_db": round(dsp.db(float(np.max(np.abs(wet)) + 1e-12)), 1),
                                 "comp_gr_db": round(gr, 1), "send": send})
        if stems:
            _write(out_dir / f"stem_{_slug(t['name'])}.wav", wet)
    n = max(x.shape[1] for x in tracks)
    buried = lead_buried(s, tracks, n)
    if buried:
        report["lead_buried"] = buried
        if buried["pct"] >= 10:
            log(f"  WARN lead buried {buried['pct']}% of the time (6 dB or more under the rest in 0.5-5 kHz), "
                f"bars {', '.join(map(str, buried['bars'][:10]))}")
    dry = np.zeros((2, n))
    bus = np.zeros((2, n))
    for x, sd in zip(tracks, sends):
        dry[:, : x.shape[1]] += x
        bus[:, : sd.shape[1]] += sd
    bus = fx.eq(bus, [["highpass", 220], ["lowpass", 9000]])  # keep the room out of the low end
    wet = fx.reverb(bus, rv_kind, rv_rt, rv_pd)
    m = max(n, wet.shape[1])
    mix = np.zeros((2, m))
    mix[:, :n] += dry
    mix[:, : wet.shape[1]] += wet
    # master: gentle glue, tone, loudness, true-peak limit
    master = mix_cfg.get("master", {})
    if master.get("glue", True):
        mix, gr = fx.compress(mix, threshold_db=master.get("glue_threshold_db", -14), ratio=1.8, attack_ms=30,
                              release_ms=200, knee_db=8)
        report["glue_gr_db"] = round(gr, 1)
    if master.get("eq"):
        mix = fx.eq(mix, master["eq"])
    target = float(mix_cfg.get("target_lufs", -16))
    tp = float(mix_cfg.get("true_peak_db", -1.0))
    # trim trailing silence (below -70 dBFS for 0.5 s) but keep reverb tail
    env = np.max(np.abs(mix), axis=0)
    above = np.where(env > 10 ** (-70 / 20))[0]
    if len(above):
        mix = mix[:, : min(mix.shape[1], above[-1] + int(0.5 * SR))]
    for _ in range(4):  # loudness and limiter interact; converge
        cur = fx.lufs(mix)
        mix = mix * dsp.undb(target - cur)
        mix = fx.limiter(mix, ceiling_db=tp - 0.2)
        if abs(fx.lufs(mix) - target) < 0.3:
            break
    fade = int(float(mix_cfg.get("fade_out_s", 0.0)) * SR)
    if fade > 0:
        mix[:, -fade:] *= np.linspace(1, 0, fade) ** 2
    path = out_dir / f"{_slug(s.get('title', 'song'))}.wav"
    _write(path, mix)
    report.update({"wav": str(path), "lufs": round(fx.lufs(mix), 2), "true_peak_db": round(fx.true_peak_db(mix), 2),
                   "seconds": round(mix.shape[1] / SR, 1)})
    (out_dir / "render_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def _slug(s: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in s).strip("_").lower() or "song"


def _write(path, x: np.ndarray):
    y = np.clip(np.atleast_2d(x).T, -1, 1)
    wavfile.write(str(path), SR, (y * 8388607).astype(np.int32) << 8)
