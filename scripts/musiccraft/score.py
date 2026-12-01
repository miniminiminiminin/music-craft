"""The score: one JSON file every other tool reads.

    {
      "title": "Night Ferry", "tempo": 140, "meter": [4, 4], "key": "F",
      "swing": 0.64,                       # where the off-beat eighth lands (0.5 straight, 0.667 triplet)
      "sections": [{"name": "A1", "bar": 1, "bars": 8}, ...],
      "chords":   [{"bar": 1, "beat": 1, "sym": "Fmaj7"}, ...],
      "tracks": [
        {"name": "Bass", "instrument": "upright_bass", "role": "bass",
         "pan": -0.15, "gain_db": 0, "send": 0.15, "swing": true, "feel_ms": 0,
         "notes": [[0, 1, "F2", 88], [1, 1, 45, 80], ...]}    # beat, length, pitch, velocity
      ],
      "mix": {"reverb": "room", "target_lufs": -16, "true_peak_db": -1.0}
    }

Beats are quarter notes counted from 0 at bar 1 beat 1, written straight; the renderer
applies swing, feel offsets and humanization. Tempo may be a number or a list of
{"beat": b, "bpm": x} points (a step change at each point).
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from .theory import midi


@dataclass
class Note:
    beat: float
    length: float
    pitch: int
    vel: int
    extra: dict = field(default_factory=dict)


def bar_beat(bar: int, beat: float = 1.0, meter=(4, 4)) -> float:
    """bar 1 beat 1 -> 0.0 (quarter-note beats)."""
    per_bar = meter[0] * 4.0 / meter[1]
    return (bar - 1) * per_bar + (beat - 1) * 4.0 / meter[1]


def load(path) -> dict:
    s = json.loads(Path(path).read_text(encoding="utf-8"))
    return normalize(s)


def normalize(s: dict) -> dict:
    s.setdefault("meter", [4, 4])
    s.setdefault("swing", 0.5)
    s.setdefault("sections", [])
    s.setdefault("chords", [])
    s.setdefault("mix", {})
    for t in s["tracks"]:
        t.setdefault("role", "")
        t.setdefault("pan", 0.0)
        t.setdefault("gain_db", 0.0)
        t.setdefault("send", None)
        t.setdefault("swing", True)
        t.setdefault("feel_ms", 0.0)
        t.setdefault("params", {})
        notes = []
        for n in t["notes"]:
            if isinstance(n, dict):
                notes.append(Note(float(n["beat"]), float(n["len"]), midi(n["pitch"]), int(n.get("vel", 90)),
                                  {k: v for k, v in n.items() if k not in ("beat", "len", "pitch", "vel")}))
            else:
                extra = n[4] if len(n) > 4 and isinstance(n[4], dict) else {}
                notes.append(Note(float(n[0]), float(n[1]), midi(n[2]), int(n[3]) if len(n) > 3 else 90, extra))
        notes.sort(key=lambda x: (x.beat, x.pitch))
        t["_notes"] = notes
    return s


def dump(s: dict, path) -> None:
    clean = {k: v for k, v in s.items()}
    clean["tracks"] = []
    for t in s["tracks"]:
        tt = {k: v for k, v in t.items() if not k.startswith("_")}
        clean["tracks"].append(tt)
    Path(path).write_text(json.dumps(clean, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- time
class TempoMap:
    def __init__(self, tempo):
        if isinstance(tempo, (int, float)):
            pts = [(0.0, float(tempo))]
        else:
            pts = sorted((float(p["beat"]), float(p["bpm"])) for p in tempo)
            if pts[0][0] > 0:
                pts.insert(0, (0.0, pts[0][1]))
        self.pts = pts
        self.secs = [0.0]
        for (b0, t0), (b1, _) in zip(pts, pts[1:]):
            self.secs.append(self.secs[-1] + (b1 - b0) * 60.0 / t0)

    def bpm_at(self, beat: float) -> float:
        bpm = self.pts[0][1]
        for b, t in self.pts:
            if b <= beat:
                bpm = t
        return bpm

    def sec(self, beat: float) -> float:
        i = 0
        for k, (b, _) in enumerate(self.pts):
            if b <= beat:
                i = k
        b0, t0 = self.pts[i]
        return self.secs[i] + (beat - b0) * 60.0 / t0


def swing_beat(beat: float, ratio: float) -> float:
    """Move an off-beat eighth (x.5) to x+ratio; everything else scales piecewise inside the beat.

    Triplet positions (x+1/3, x+2/3) are already swung by definition and pass through unchanged,
    so triplet skips, fills and turns are written as they sound.
    """
    if abs(ratio - 0.5) < 1e-6:
        return beat
    whole = int(beat // 1)
    f = beat - whole
    if abs(f - 1 / 3) < 0.01 or abs(f - 2 / 3) < 0.01:
        return beat
    if f <= 0.5:
        g = f / 0.5 * ratio
    else:
        g = ratio + (f - 0.5) / 0.5 * (1 - ratio)
    return whole + g


def performed(s: dict, t: dict, seed: int = 7) -> list[tuple[float, float, int, int, dict]]:
    """Notes of one track as (start_sec, dur_sec, pitch, vel, extra) after swing, feel and humanization.

    Humanization is small and seeded: timing jitter `human_ms` (default by role), velocity
    jitter `human_vel`. A score that wants machine time sets human_ms = 0.
    """
    tm = TempoMap(s["tempo"])
    sw = s.get("swing", 0.5)
    if t.get("swing") is False:
        sw = 0.5
    elif isinstance(t.get("swing"), (int, float)) and not isinstance(t.get("swing"), bool):
        sw = float(t["swing"])
    role = t.get("role", "")
    default_ms = {"drums": 4, "bass": 6, "comp": 9, "lead": 7, "pad": 12}.get(role, 7)
    jitter_ms = float(t.get("human_ms", default_ms))
    jitter_vel = float(t.get("human_vel", 5))
    feel = float(t.get("feel_ms", 0.0)) / 1000.0
    rng = random.Random(f"{seed}-{t['name']}")
    out = []
    for n in t["_notes"]:
        nsw = 0.5 if n.extra.get("straight") else sw
        b0 = swing_beat(n.beat, nsw)
        b1 = swing_beat(n.beat + n.length, nsw)
        start = tm.sec(b0)
        end = tm.sec(b1)
        dt = rng.gauss(0, jitter_ms / 1000.0) if jitter_ms > 0 else 0.0
        dt = max(-2.5 * jitter_ms / 1000.0, min(2.5 * jitter_ms / 1000.0, dt))
        vel = n.vel + (rng.gauss(0, jitter_vel) if jitter_vel > 0 else 0)
        vel = int(max(1, min(127, round(vel))))
        out.append((max(0.0, start + feel + dt), max(0.02, end - start), n.pitch, vel, n.extra))
    return out


def length_beats(s: dict) -> float:
    end = 0.0
    for t in s["tracks"]:
        for n in t["_notes"]:
            end = max(end, n.beat + n.length)
    return end


# ---------------------------------------------------------------- builder
class Score:
    """Small builder for composition scripts.

        sc = Score("Night Ferry", tempo=140, key="F", swing=0.64)
        bass = sc.track("Bass", "upright_bass", role="bass", pan=-0.15)
        bass.add(sc.at(1, 1), 1, "F2", 90)
        sc.save("score.json")
    """

    def __init__(self, title: str, tempo=120, meter=(4, 4), key: str = "C", swing: float = 0.5, **extra):
        self.s = {"title": title, "tempo": tempo, "meter": list(meter), "key": key, "swing": swing,
                  "sections": [], "chords": [], "tracks": [], "mix": {}}
        self.s.update(extra)

    def at(self, bar: int, beat: float = 1.0) -> float:
        return bar_beat(bar, beat, tuple(self.s["meter"]))

    def section(self, name: str, bar: int, bars: int, **extra):
        self.s["sections"].append({"name": name, "bar": bar, "bars": bars, **extra})

    def chord(self, bar: int, beat: float, sym: str):
        self.s["chords"].append({"bar": bar, "beat": beat, "sym": sym})

    def track(self, name: str, instrument: str, **opts) -> "TrackBuilder":
        t = {"name": name, "instrument": instrument, "notes": [], **opts}
        self.s["tracks"].append(t)
        return TrackBuilder(t)

    def mix(self, **opts):
        self.s["mix"].update(opts)

    def save(self, path):
        Path(path).write_text(json.dumps(self.s, ensure_ascii=False, indent=1), encoding="utf-8")
        return path


class TrackBuilder:
    def __init__(self, t: dict):
        self.t = t

    def add(self, beat: float, length: float, pitch, vel: int = 90, **extra):
        n = [round(beat, 4), round(length, 4), midi(pitch), int(vel)]
        if extra:
            n.append(extra)
        self.t["notes"].append(n)
        return self

    def pedal(self, down: float, up: float):
        """Sustain pedal held from beat `down` to beat `up` (change it with each harmony)."""
        self.t.setdefault("pedal", []).append([round(down, 4), round(up, 4)])
        return self

    def chord(self, beat: float, length: float, pitches, vel: int = 80, roll: float = 0.0):
        for i, p in enumerate(pitches):
            self.add(beat + i * roll, length - i * roll, p, vel)
        return self
