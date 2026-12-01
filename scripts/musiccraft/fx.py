"""Mix effects: EQ chain, compressor, reverb, rotary speaker, limiter, loudness (BS.1770)."""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

from . import dsp

SR = dsp.SR


# ---------------------------------------------------------------- EQ
def eq(x: np.ndarray, bands: list) -> np.ndarray:
    """bands: [["highpass", 60], ["peak", 300, -3, 1.2], ["highshelf", 8000, 2], ["lowpass", 12000]]"""
    for b in bands:
        kind, fc = b[0], float(b[1])
        if kind in ("highpass", "lowpass", "bandpass", "notch"):
            q = float(b[2]) if len(b) > 2 else 0.707
            x = dsp.filt(x, kind, fc, q)
        else:
            g = float(b[2]) if len(b) > 2 else 0.0
            q = float(b[3]) if len(b) > 3 else (0.707 if "shelf" in kind else 1.0)
            x = dsp.filt(x, kind, fc, q, g)
    return x


# ---------------------------------------------------------------- dynamics
def _env_follow(level_db: np.ndarray, att_s: float, rel_s: float, step_s: float) -> np.ndarray:
    a = math.exp(-step_s / max(att_s, 1e-4))
    r = math.exp(-step_s / max(rel_s, 1e-4))
    out = np.empty_like(level_db)
    e = level_db[0]
    for i, l in enumerate(level_db):
        c = a if l > e else r
        e = c * e + (1 - c) * l
        out[i] = e
    return out


def compress(x: np.ndarray, threshold_db: float = -18, ratio: float = 3.0, attack_ms: float = 10,
             release_ms: float = 120, knee_db: float = 6, makeup_db: float = 0.0, block: int = 32) -> np.ndarray:
    """Feed-forward RMS compressor computed on blocks of `block` samples (stereo-linked)."""
    mono = np.max(np.abs(np.atleast_2d(x)), axis=0)
    nb = int(math.ceil(len(mono) / block))
    pad = np.zeros(nb * block)
    pad[:len(mono)] = mono
    rms = np.sqrt(np.mean(pad.reshape(nb, block) ** 2, axis=1) + 1e-12)
    lvl = 20 * np.log10(rms + 1e-9)
    env = _env_follow(lvl, attack_ms / 1000, release_ms / 1000, block / SR)
    over = env - threshold_db
    gr = np.where(over <= -knee_db / 2, 0.0,
                  np.where(over >= knee_db / 2, over * (1 - 1 / ratio),
                           (1 - 1 / ratio) * (over + knee_db / 2) ** 2 / (2 * knee_db)))
    g = 10 ** ((-gr + makeup_db) / 20)
    gs = np.interp(np.arange(len(mono)), np.arange(nb) * block + block / 2, g)
    return x * gs, float(np.max(gr)) if len(gr) else 0.0


def limiter(x: np.ndarray, ceiling_db: float = -1.0, lookahead_ms: float = 5, release_ms: float = 80) -> np.ndarray:
    """Lookahead brickwall on a 4x-oversampled peak estimate (true-peak aware)."""
    x2 = np.atleast_2d(x)
    ceil = 10 ** (ceiling_db / 20)
    up = signal.resample_poly(x2, 4, 1, axis=1)
    peak = np.max(np.abs(up), axis=0).reshape(-1, 4).max(axis=1)[:x2.shape[1]]
    la = max(1, int(lookahead_ms / 1000 * SR))
    # running max over the lookahead window
    from scipy.ndimage import maximum_filter1d
    pk = maximum_filter1d(peak, size=2 * la + 1, mode="nearest")
    need = np.minimum(1.0, ceil / np.maximum(pk, 1e-9))
    # smooth: instant attack (already looked ahead), exponential release
    r = math.exp(-1 / (release_ms / 1000 * SR))
    g = signal.lfilter([1 - r], [1, -r], need - 1.0) + 1.0
    g = np.minimum(g, need)
    y = x2 * g
    return y if x.ndim > 1 else y[0]


# ---------------------------------------------------------------- reverb
REVERBS = {
    # rt60 (s), predelay (ms), damping: high-band rt60 factor, early reflection density, width
    "room": (0.9, 12, 0.55, 6, 0.8),
    "studio": (0.6, 8, 0.5, 5, 0.7),
    "club": (1.3, 18, 0.5, 8, 0.85),
    "plate": (1.8, 20, 0.75, 0, 1.0),
    "hall": (2.3, 28, 0.5, 10, 1.0),
    "church": (4.0, 40, 0.45, 12, 1.0),
}


def impulse(kind="room", rt60=None, predelay_ms=None, seed=3) -> np.ndarray:
    """Synthetic stereo IR: early reflections + decorrelated noise tails decaying per band."""
    rt, pd, damp, n_er, width = REVERBS.get(kind, REVERBS["room"])
    rt = rt60 or rt
    pd = predelay_ms if predelay_ms is not None else pd
    rng = np.random.default_rng(seed)
    n = int((rt * 1.3 + pd / 1000) * SR)
    t = np.arange(n) / SR
    ir = np.zeros((2, n))
    p0 = int(pd / 1000 * SR)
    bands = [(0, 250, 1.15), (250, 2000, 1.0), (2000, 6000, damp + 0.15), (6000, 20000, damp)]
    for ch in range(2):
        tail = np.zeros(n)
        for lo, hi, f in bands:
            nz = rng.standard_normal(n)
            if lo > 0:
                nz = dsp.filt(nz, "highpass", lo, 0.6)
            if hi < 20000:
                nz = dsp.filt(nz, "lowpass", hi, 0.6)
            tail += nz * np.exp(-6.91 * t / (rt * f))
        onset = np.clip((t - pd / 1000) / 0.02, 0, 1) ** 2
        tail *= onset
        for k in range(n_er):
            d = pd / 1000 * 0.4 + rng.uniform(0.003, 0.035) * (k + 1) / 2
            i = int(d * SR)
            if i < n:
                tail[i] += rng.choice([-1, 1]) * 0.6 * (0.8 ** k) * 8
        ir[ch] = tail
    mid = (ir[0] + ir[1]) / 2
    side = (ir[0] - ir[1]) / 2 * width
    ir = np.vstack([mid + side, mid - side])
    ir[:, :p0] = 0
    return ir / np.sqrt(np.sum(ir ** 2) / 2)


def reverb(x: np.ndarray, kind="room", rt60=None, predelay_ms=None) -> np.ndarray:
    ir = impulse(kind, rt60, predelay_ms)
    x2 = np.atleast_2d(x)
    if x2.shape[0] == 1:
        x2 = np.vstack([x2, x2])
    out = np.vstack([signal.fftconvolve(x2[c], ir[c])[: x2.shape[1] + ir.shape[1]] for c in range(2)])
    return out


# ---------------------------------------------------------------- modulation
def rotary(x: np.ndarray, speed: str = "slow") -> np.ndarray:
    """Rotating speaker: horn (AM + doppler) above 800 Hz, drum below, opposite phases left/right."""
    rate = {"slow": 0.8, "fast": 6.6}[speed]
    x = np.atleast_2d(x).mean(axis=0)
    n = len(x)
    t = np.arange(n) / SR
    lo = dsp.filt(x, "lowpass", 800)
    hi = x - lo
    out = np.zeros((2, n))
    for ch, ph in ((0, 0.0), (1, math.pi)):
        lfo = np.sin(2 * np.pi * rate * t + ph)
        d = (0.6 + 0.5 * lfo) / 1000 * SR
        idx = np.clip(np.arange(n) - d, 0, n - 1)
        i0 = np.floor(idx).astype(int)
        fr = idx - i0
        i1 = np.minimum(i0 + 1, n - 1)
        hd = hi[i0] * (1 - fr) + hi[i1] * fr
        drum = 1 + 0.15 * np.sin(2 * np.pi * rate * 0.85 * t + ph)
        out[ch] = lo * drum + hd * (1 + 0.35 * lfo)
    return out


def chorus(x: np.ndarray, depth_ms: float = 2.5, rate: float = 0.6, mix: float = 0.35) -> np.ndarray:
    x = np.atleast_2d(x)
    if x.shape[0] == 1:
        x = np.vstack([x, x])
    n = x.shape[1]
    t = np.arange(n) / SR
    out = x.copy()
    for ch, ph in ((0, 0.0), (1, math.pi / 2)):
        d = (7 + depth_ms * np.sin(2 * np.pi * rate * t + ph)) / 1000 * SR
        idx = np.clip(np.arange(n) - d, 0, n - 1)
        i0 = np.floor(idx).astype(int)
        fr = idx - i0
        i1 = np.minimum(i0 + 1, n - 1)
        out[ch] = (1 - mix) * x[ch] + mix * (x[ch][i0] * (1 - fr) + x[ch][i1] * fr)
    return out


def saturate(x: np.ndarray, drive_db: float = 3.0) -> np.ndarray:
    g = 10 ** (drive_db / 20)
    return np.tanh(x * g) / g


def tremolo_pan(x: np.ndarray, rate: float = 4.5, depth: float = 0.5) -> np.ndarray:
    x = np.atleast_2d(x).mean(axis=0)
    t = np.arange(len(x)) / SR
    p = depth * np.sin(2 * np.pi * rate * t)
    ang = (p + 1) * math.pi / 4
    return np.vstack([x * np.cos(ang), x * np.sin(ang)]) * 1.41


# ---------------------------------------------------------------- loudness (ITU-R BS.1770-4)
def _k_weight(x: np.ndarray, sr: int = SR) -> np.ndarray:
    # stage 1: high shelf +4 dB at ~1.68 kHz ; stage 2: RLB highpass ~38 Hz
    y = dsp.filt(x, "highshelf", 1681.97, 0.7072, 3.99984, sr)
    return dsp.filt(y, "highpass", 38.135, 0.5003, sr=sr)


def lufs(x: np.ndarray, sr: int = SR) -> float:
    x2 = np.atleast_2d(x)
    y = _k_weight(x2, sr)
    blk, hop = int(0.4 * sr), int(0.1 * sr)
    if y.shape[1] < blk:
        return -70.0
    starts = range(0, y.shape[1] - blk + 1, hop)
    ms = np.array([np.sum(np.mean(y[:, s:s + blk] ** 2, axis=1)) for s in starts])
    l = -0.691 + 10 * np.log10(ms + 1e-12)
    g = ms[l > -70]
    if len(g) == 0:
        return -70.0
    rel = -0.691 + 10 * np.log10(np.mean(g)) - 10
    g2 = ms[(l > -70) & (l > rel)]
    return float(-0.691 + 10 * np.log10(np.mean(g2) + 1e-12))


def short_term_lufs(x: np.ndarray, sr: int = SR) -> np.ndarray:
    x2 = np.atleast_2d(x)
    y = _k_weight(x2, sr)
    blk, hop = int(3.0 * sr), int(1.0 * sr)
    out = []
    for s in range(0, max(1, y.shape[1] - blk + 1), hop):
        ms = np.sum(np.mean(y[:, s:s + blk] ** 2, axis=1))
        out.append(-0.691 + 10 * np.log10(ms + 1e-12))
    return np.array(out)


def true_peak_db(x: np.ndarray) -> float:
    up = signal.resample_poly(np.atleast_2d(x), 4, 1, axis=1)
    return dsp.db(float(np.max(np.abs(up))))
