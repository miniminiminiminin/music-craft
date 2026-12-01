"""Physical bowed string: a digital waveguide driven through stick-slip friction.

The bow sticks to the string until the force it needs exceeds static friction, then slips with a
friction that falls as the slipping speed rises; the string's own reflections from bridge and nut
do the rest, and Helmholtz motion (one travelling corner, a sawtooth at the bridge) builds up by
itself. Bow speed sets loudness, bow force and bow position set the tone and whether the note
speaks cleanly, scratches or whistles. A slurred phrase is one run of the string with the finger
moving, so legato is real legato.

Needs numba for speed; without it `available()` is False and the instrument falls back to the
signal model in instruments.py.
"""
from __future__ import annotations

import math

import numpy as np

from . import dsp
from .theory import hz

SR = dsp.SR

try:  # optional accelerator
    from numba import njit

    _JIT = True
except ImportError:  # pragma: no cover - depends on the machine
    _JIT = False

    def njit(*a, **k):
        def deco(f):
            return f
        return deco(a[0]) if a and callable(a[0]) else deco


MU_S, MU_D, V0 = 0.8, 0.3, 0.01  # static and dynamic friction; slip speed over which friction falls


def available() -> bool:
    return _JIT


@njit(cache=True, fastmath=True)
def _loop(ltot, d_b, vb, fb, g_b, g_n, a_lp, jitter, out, mu_s, mu_d, v0):
    """ltot: loop delay per sample (samples); d_b: bow-bridge-bow delay (samples, fixed);
    vb, fb: bow speed and force per sample; writes the velocity wave arriving at the bridge."""
    n = vb.shape[0]
    size = 1
    m = 0.0
    for i in range(n):
        if ltot[i] > m:
            m = ltot[i]
    while size < m + 8:
        size *= 2
    mask = size - 1
    buf_b = np.zeros(size)
    buf_n = np.zeros(size)
    w = 0
    lp = 0.0
    for i in range(n):
        d_n = ltot[i] - d_b
        # fractional reads (linear interpolation)
        rb = w - d_b
        ib = int(math.floor(rb))
        fr = rb - ib
        vin_b = buf_b[ib & mask] * (1 - fr) + buf_b[(ib + 1) & mask] * fr
        rn = w - d_n
        jn = int(math.floor(rn))
        fn = rn - jn
        vin_n = buf_n[jn & mask] * (1 - fn) + buf_n[(jn + 1) & mask] * fn
        vh = vin_b + vin_n
        v_bow = vb[i] + jitter[i]
        dh = v_bow - vh  # differential velocity if the bow did nothing
        c = fb[i] * 0.5  # force over twice the string impedance (impedance 1)
        dv = 0.0
        if c > 0:
            if abs(dh) <= c * mu_s:  # sticking needs a force 2 dh within static friction mu_s fb
                dv = dh
            else:
                s = 1.0 if dh > 0 else -1.0
                a = abs(dh) - c * mu_d
                b = c * (mu_s - mu_d) * v0
                p = v0 - a
                disc = p * p - 4.0 * (b - a * v0)
                if disc < 0:
                    dv = dh
                else:
                    x = (-p + math.sqrt(disc)) * 0.5  # slip speed |vb - v|
                    if x < 0:
                        x = 0.0
                    dv = dh - s * x
        to_bridge = vin_n + dv
        to_nut = vin_b + dv
        lp = (1.0 - a_lp) * to_bridge + a_lp * lp
        buf_b[w & mask] = -g_b * lp
        buf_n[w & mask] = -g_n * to_nut
        out[i] = to_bridge
        w += 1


def render_phrase(phrase, kind: str, rng, prm: dict, body_ir, open_low: int, ring: float) -> np.ndarray:
    """phrase: [(t_rel, dur, pitch, vel, extra), ...] played under one bow (the first note starts it).
    Returns the stereo note audio including its ring after the bow leaves."""
    t_end = max(t + d for t, d, *_ in phrase)
    last_p = phrase[-1][2]
    rel = float(np.clip(ring * 2 ** (-(last_p - 55) / 24), 0.15, 0.9))
    n = int((t_end + rel * 1.8 + 0.05) * SR)
    t = np.arange(n) / SR
    # pitch track: steps at each note with a short finger glide, vibrato that runs on through the phrase
    cents = np.zeros(n)
    f_track = np.full(n, hz(phrase[0][2]))
    for k, (t0, d, p, v, ex) in enumerate(phrase):
        i0 = int(t0 * SR)
        f_track[i0:] = hz(p)
        if k > 0 and abs(p - phrase[k - 1][2]) >= 1:
            gl = min(0.05, 0.01 + 0.003 * abs(p - phrase[k - 1][2]))
            g = np.clip((t[i0:] - t0) / gl, 0, 1)
            g = g * g * (3 - 2 * g)
            cents[i0:] += (phrase[k - 1][2] - p) * 100 * (1 - g)
    depth = float(prm.get("vibrato", 20))
    vrng = np.random.default_rng(int(prm["_grp"] * 1000) + 7) if "_grp" in prm else rng
    rate = vrng.uniform(5.0, 6.4) * (1 + 0.1 * _wander(n, vrng, 1.5))
    width = depth * (1 + 0.35 * _wander(n, vrng, 1.0)) * np.clip((t - vrng.uniform(0.12, 0.25)) / 0.3, 0, 1)
    open_mask = np.array([abs(p - open_low) < 0.5 for _, _, p, _, _ in phrase])
    if open_mask.any():  # the open lowest string cannot vibrate
        for (t0, d, p, v, ex), op in zip(phrase, open_mask):
            if op:
                width[int(t0 * SR):int((t0 + d) * SR)] = 0
    vph = 2 * np.pi * np.cumsum(rate) / SR + vrng.uniform(0, 2 * np.pi)
    cents += width * (np.sin(vph) + 0.15 * np.sin(2 * vph)) + 2.0 * _wander(n, rng, 2.0)
    freq = f_track * 2 ** (cents / 1200)
    # bow: speed sets loudness, position nears the bridge when loud, force sits inside the playable
    # window (proportional to speed over position); each note's velocity shapes the bow within the phrase
    vel_track = np.full(n, phrase[0][3] / 127.0)
    for t0, d, p, v, ex in phrase:
        i0, i1 = int(t0 * SR), int((t0 + d) * SR)
        v1 = ex.get("vel_to", v) / 127.0
        vel_track[i0:i1] = np.linspace(v / 127.0, v1, max(1, i1 - i0))
        vel_track[i1:] = v1
    vel_track = dsp.onepole_lp(vel_track, 12.0)  # the arm is smooth
    v0n = phrase[0][3] / 127.0
    ta = float(np.clip(0.06 - 0.045 * v0n, 0.012, 0.06))
    gate = np.clip(t / ta, 0, 1) * (t < t_end) + (t >= t_end) * np.exp(-np.maximum(t - t_end, 0) / 0.012)
    vb = (0.04 + 0.28 * vel_track ** 1.3) * gate * (1 + 0.04 * _wander(n, rng, 3.0))
    beta = 0.125 - 0.045 * float(np.median(vel_track))
    fb = float(prm.get("_force", 2.4)) * vb / beta ** float(prm.get("_bexp", 1.0)) * (1 + 0.05 * _wander(n, rng, 5.0))
    fb[t >= t_end] = 0.0
    vb = np.where(t >= t_end, 0.0, vb)
    # string: loop delay from pitch (minus the loss filter's own delay), fixed bow-bridge distance
    a_lp = float(prm.get("_alp", 0.2))
    w = 2 * np.pi * freq / SR  # the loss filter delays the loop by its phase delay at the played pitch
    ltot = SR / freq - np.arctan(a_lp * np.sin(w) / (1 - a_lp * np.cos(w))) / w
    d_b = beta * float(np.median(ltot))
    f0 = hz(phrase[0][2])
    big = 10 ** (-3 / (max(ring, 0.2) * float(prm.get("_ringk", 2.0)) * f0))  # round-trip gain for the free ring
    out = np.zeros(n)
    jitter = 0.003 * rng.standard_normal(n)  # rosin: the bow hair is never perfectly smooth
    _loop(ltot.astype(np.float64), float(d_b), vb.astype(np.float64), fb.astype(np.float64),
          big / 0.999, 0.999, a_lp, jitter, out, MU_S, MU_D, float(prm.get("_v0", V0)))
    out = dsp.dc_block(out)
    out = dsp.fade_edges(out, SR)
    return np.vstack([_conv(out, body_ir[s], n) for s in (0, 1)])


def _conv(x, h, n):
    from scipy.signal import fftconvolve
    return fftconvolve(x, h)[:n]


def _wander(n, rng, hz_, k=1.0):
    m = max(2, int(n / SR * hz_) + 2)
    return np.interp(np.linspace(0, m - 1, n), np.arange(m), rng.uniform(-k, k, m))
