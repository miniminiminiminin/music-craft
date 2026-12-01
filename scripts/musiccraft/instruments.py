"""Sample-free virtual instruments.

Every instrument is a function (pitch, vel, dur_s, rng, params) -> mono or stereo float array,
including its own release tail. The registry records range, polyphony and an honest
realism grade so the composer picks instruments the engine can make convincing:

  A  convincing on its own (the physics is simple enough to model)
  B  good in a mix, exposed solos reveal it
  C  sketch: right notes and gesture; deliver MIDI/DAWproject for a sampled library

Velocity sets both loudness and brightness, because every real instrument gets brighter
when struck or blown harder; loudness alone sounds like a fader, not a player.
"""
from __future__ import annotations

import math
import zlib

import numpy as np
from scipy.signal import fftconvolve

from . import bowed, dsp
from .theory import hz

SR = dsp.SR
REGISTRY: dict[str, dict] = {}


def instrument(name, lo, hi, grade, mono=False, family="", drum=False, gm=0):
    def deco(fn):
        REGISTRY[name] = {"fn": fn, "range": (lo, hi), "grade": grade, "mono": mono,
                          "family": family, "drum": drum, "gm_program": gm}
        return fn
    return deco


def _t(n):
    return np.arange(n) / SR


def _amp(vel):
    v = vel / 127.0
    return v ** 1.6, v


# ======================================================================= keys
@instrument("epiano", 28, 103, "A", family="keys", gm=4)
def epiano(p, vel, dur, rng, prm):
    """Tine electric piano: two FM pairs (body 1:1, tine 1:14) + velocity bark."""
    f = hz(p)
    a, v = _amp(vel)
    tau_slow = float(np.clip(4.5 * 2 ** (-(p - 48) / 18), 0.5, 8.0))
    rel = prm.get("release", 0.14)
    n = int((dur + rel * 1.6 + 0.02) * SR)
    t = _t(n)
    env = 0.32 * np.exp(-t / 0.10) + 0.68 * np.exp(-t / tau_slow)
    env = dsp.release_tail(env, int(dur * SR), rel, SR)
    att = np.minimum(1.0, t / 0.0015)
    ks = float(np.clip((60 / p) ** 0.8, 0.25, 1.5))   # low keys richer, high keys simpler
    I1 = ((0.4 + 2.2 * v ** 1.4) * (0.3 + 0.7 * np.exp(-t / 0.6)) + 0.1) * ks
    body = np.sin(2 * np.pi * f * t + I1 * np.sin(2 * np.pi * f * t + 0.3))
    tine = np.zeros(n)
    if 14 * f < 0.45 * SR:
        I2 = (0.3 + 1.6 * v ** 1.8) * ks * np.exp(-t / 0.04)
        tine = np.sin(2 * np.pi * f * 1.001 * t + I2 * np.sin(2 * np.pi * 14 * f * t)) * np.exp(-t / 0.5) * (0.08 + 0.22 * v)
    wood = 0.1 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t / 0.5)
    x = (body + tine + wood) * env * att
    x = dsp.soft_clip(x * (0.6 + 1.6 * v * v), 1.5) * 0.45
    x = dsp.filt(dsp.filt(x, "highpass", 80), "lowpass", 8000)
    return dsp.fade_edges(x * a, SR, 0.0005, 0.01)


@instrument("piano", 21, 108, "B", family="keys", gm=0)
def piano(p, vel, dur, rng, prm):
    """Additive piano: stretched partials (inharmonicity), two-stage decay, unison beating,
    strike-position spectrum, hammer thump and dampers."""
    stretch = -18 * max(0, (48 - p) / 27) ** 1.2 + 30 * max(0, (p - 72) / 36) ** 1.5   # cents
    f = hz(p) * 2 ** (stretch / 1200)
    a, v = _amp(vel)
    B = float(np.exp(np.interp(p, [21, 24, 48, 60, 84, 108],
                               np.log([4e-4, 3e-4, 1e-4, 2e-4, 1.5e-3, 1.5e-2]))))
    # aftersound time constant: about 9 s at A0, 4 s at A2, 2.3 s at middle C, under half a second at C8
    tau2 = float(np.clip(9.0 * 2 ** (-(p - 21) / 20), 0.4, 12.0))
    damped = p < 89
    rel = 0.12 if damped else tau2
    gate = dur
    n = int(min(gate + rel * 1.5, gate + 6, 4 * tau2 + 0.2) * SR) if damped else int(min(4 * tau2, 8) * SR)
    n = max(n, int(0.05 * SR))
    t = _t(n)
    kmax = int(min(60, (min(12000, 0.45 * SR)) / f))
    kmax = max(kmax, 1)
    k = np.arange(1, kmax + 1)
    fk = k * f * np.sqrt(1 + B * k * k)
    n_c = (1.5 + 13 * v ** 2) * (261.6 / f) ** 0.5  # felt hammer: soft is dark, only ff is bright
    ak = k ** -1.0 * np.exp(-k / max(n_c, 1.0)) * (np.abs(np.sin(np.pi * k * 0.125)) + 0.06)
    ak *= 10 ** (np.random.default_rng(p).uniform(-1.5, 1.5, kmax) / 20)  # per-key irregularity
    ak /= ak.sum()
    tau_k2 = tau2 / (1 + (fk - f) / 2000)  # losses grow with frequency, not with partial number
    tau_k1 = tau_k2 * 0.16
    x = np.zeros(n)
    # unison strings a cent or two apart: every partial beats, the higher ones faster; three strings
    # from the tenor up, two in the bass
    det = 2 ** (rng.uniform(0.6, 1.8) / 1200)
    tri = p >= 48
    # the fast prompt sound comes from the unison strings pulling the bridge together; the single and
    # double strings of the bass have little of it and ring on
    w1 = float(np.interp(p, [21, 36, 48, 60], [0.2, 0.4, 0.55, 0.65]))
    for i in range(kmax):
        e = w1 * np.exp(-t / tau_k1[i]) + (1 - w1) * np.exp(-t / tau_k2[i])
        ph = rng.uniform(0, 6.28)
        osc = np.sin(2 * np.pi * fk[i] * t + ph)
        if i < 24:  # above that the partials are too weak for their beating to be heard
            w = 2 * np.pi * fk[i] * t
            if tri:
                osc = (osc + np.sin(w * det + ph * 1.3) + np.sin(w / det + ph * 0.7)) / 3
            else:
                osc = 0.5 * osc + 0.5 * np.sin(w * det + ph * 1.3)
        x += ak[i] * e * osc
    thump = dsp.onepole_lp(dsp.noise(n, rng), 600 + 1900 * v) * np.exp(-t / 0.012) * (0.08 * v + 0.1 * v ** 4)  # felt knock grows at forte
    td = np.maximum(t - 0.008, 0)  # the key bottoming on the keybed, just after the strike: a dull wooden thud
    thump = thump + dsp.onepole_lp(dsp.noise(n, rng), 350) * np.exp(-td / 0.015) * (t > 0.008) * 0.05 * v
    x = x + thump
    if p < 48:  # longitudinal knock in the bass strings
        x += dsp.onepole_lp(dsp.noise(n, rng), 500) * np.exp(-t / 0.02) * 0.06 * v * v
    if damped:
        x *= dsp.release_tail(np.ones(n), int(gate * SR), rel, SR)
    x *= np.minimum(1.0, t / 0.001)
    # the strings drive a soundboard: a dense set of damped wooden modes, heard by two microphones
    wash = float(prm.get("_pedal", 0.0))  # dampers raised: the other strings answer
    x2 = np.vstack([0.6 * x + 0.55 * fftconvolve(x, _board_ir(s, wash > 0))[:n] for s in (0, 1)])
    x2 = x2 * a * 1.6
    pan = np.clip((p - 64) / 44, -1, 1) * 0.35
    gl, gr = dsp.pan_gains(pan)
    return dsp.fade_edges(np.vstack([x2[0] * gl, x2[1] * gr]) * 1.41, SR, 0.0005, 0.01)


@instrument("organ", 36, 96, "A", family="keys", gm=16)
def organ(p, vel, dur, rng, prm):
    """Tonewheel organ: nine drawbars (16' 5 1/3' 8' 4' 2 2/3' 2' 1 3/5' 1 1/3' 1'), key click,
    optional percussion. Add the rotary_slow or rotary_fast track effect for the rotating speaker."""
    f = hz(p)
    bars = prm.get("drawbars", "888000000")
    ratios = [0.5, 1.5, 1, 2, 3, 4, 5, 6, 8]
    n = int((dur + 0.03) * SR)
    t = _t(n)
    x = np.zeros(n)
    for r, lv in zip(ratios, bars):
        lv = int(lv)
        if lv == 0 or r * f > 0.45 * SR:
            continue
        x += 10 ** ((lv - 8) * 3 / 20) * np.sin(2 * np.pi * r * f * t + rng.uniform(0, 6.28))
    if prm.get("percussion", False):
        x += 0.8 * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t / 0.25)
    click = dsp.filt(dsp.noise(n, rng), "bandpass", 2500, 0.7) * np.exp(-t / 0.004) * 0.15
    x = (x / 3.0 + click) * dsp.adsr(n, SR, 0.004, 0.01, 1.0, 0.012, dur)
    return dsp.fade_edges(x * 0.35, SR)


# ======================================================================= mallets
def _modal(p, vel, dur, rng, ratios, amps, taus, mallet_hz, damp_rel=None):
    f = hz(p)
    a, v = _amp(vel)
    tmax = max(taus) * 4.5
    if damp_rel is not None:
        n = int(min(tmax, dur + damp_rel * 1.6) * SR)
    else:
        n = int(tmax * SR)
    n = max(n, int(0.05 * SR))
    t = _t(n)
    x = np.zeros(n)
    bright = 0.35 + 0.65 * v
    for r, am, ta in zip(ratios, amps, taus):
        if r * f > 0.45 * SR:
            continue
        w = am * (bright ** (math.log2(max(r, 1)) * 0.8))
        x += w * np.sin(2 * np.pi * r * f * t + rng.uniform(0, 6.28)) * np.exp(-t / ta)
    hit = dsp.filt(dsp.noise(n, rng), "bandpass", mallet_hz * (0.6 + 0.8 * v), 0.8) * np.exp(-t / 0.004) * 0.12 * v
    x = (x + hit) * np.minimum(1.0, t / 0.0008)
    if damp_rel is not None:
        x *= dsp.release_tail(np.ones(n), int(dur * SR), damp_rel, SR)
    return dsp.fade_edges(x * a * 0.5, SR, 0.0003, 0.01)


@instrument("vibes", 53, 89, "A", family="mallets", gm=11)
def vibes(p, vel, dur, rng, prm):
    """Aluminium bars tuned about 1:4:10, damper pedal = note length, motor tremolo on one
    global LFO (every note samples the same rotating discs, so it never sounds gated)."""
    t60 = float(np.clip(8.0 * 2 ** (-(p - 53) / 12), 1.0, 10.0))
    tau = t60 / 6.91
    r2 = 3.99 * (1 + rng.uniform(-0.0015, 0.0015))
    r3 = 10.1 * (1 + rng.uniform(-0.0015, 0.0015))
    x = _modal(p, vel, dur, rng, [1, r2, r3], [1, 0.3, 0.06], [tau, tau * 0.35, tau * 0.12], 3000,
               damp_rel=prm.get("release", 0.15))
    depth = prm.get("motor", 0.3)
    if depth > 0:
        t = _t(len(x)) + prm.get("_t0", 0.0)
        rate = prm.get("motor_hz", 5.0)
        x *= 1 - depth + depth * (0.5 + 0.5 * np.cos(2 * np.pi * rate * t))
    return x


@instrument("marimba", 45, 96, "A", family="mallets", gm=12)
def marimba(p, vel, dur, rng, prm):
    t60 = float(np.clip(1.5 * 2 ** (-(p - 52) / 19), 0.35, 1.6))
    tau = t60 / 6.91
    x = _modal(p, vel, max(dur, 0.05), rng, [1, 3.98, 9.9], [1, 0.25, 0.06], [tau, 0.3 / 6.91, 0.1 / 6.91], 1500)
    n = len(x)
    t = _t(n)
    knock = dsp.filt(dsp.noise(n, rng), "bandpass", 2200, 1.0) * np.exp(-t / 0.003) * 0.06 * vel / 127
    return x + knock


@instrument("glockenspiel", 79, 108, "A", family="mallets", gm=9)
def glock(p, vel, dur, rng, prm):
    return _modal(p, vel, dur, rng, [1, 2.76, 5.40, 8.93], [1, 0.4, 0.15, 0.05], [2.5, 0.8, 0.3, 0.15], 6000)


@instrument("celesta", 60, 108, "A", family="mallets", gm=8)
def celesta(p, vel, dur, rng, prm):
    return _modal(p, vel, dur, rng, [1, 2.0, 3.0, 4.1], [1, 0.25, 0.08, 0.04], [1.6, 0.6, 0.3, 0.15], 4000,
                  damp_rel=0.25)


@instrument("tubular_bells", 60, 77, "B", family="mallets", gm=14)
def bells(p, vel, dur, rng, prm):
    # strike tone sits near the 4th-5th-6th modes; perceived pitch is an octave below mode 4
    return _modal(p - 12, vel, dur, rng, [2.0, 3.0, 4.0, 5.04, 6.08, 7.35], [0.3, 0.5, 1, 0.8, 0.6, 0.4],
                  [6, 5, 4, 3, 2.2, 1.5], 2500)


@instrument("timpani", 38, 60, "B", family="percussion", gm=47)
def timpani(p, vel, dur, rng, prm):
    f = hz(p)
    a, v = _amp(vel)
    n = int(3.0 * SR)
    t = _t(n)
    glide = 1 + 0.012 * v * np.exp(-t / 0.05)
    modes = [(1.0, 1.0, 1.4), (1.50, 0.55, 0.9), (1.98, 0.35, 0.7), (2.44, 0.2, 0.5), (2.94, 0.12, 0.35)]
    x = np.zeros(n)
    for r, am, ta in modes:
        ph = np.cumsum(f * r * glide) / SR
        x += am * np.sin(2 * np.pi * ph) * np.exp(-t / ta)
    thump = dsp.onepole_lp(dsp.noise(n, rng), 400) * np.exp(-t / 0.02) * 0.6 * v
    x = (x + thump) * np.minimum(1.0, t / 0.002)
    if dur < 0.4:  # muffled stroke
        x *= dsp.release_tail(np.ones(n), int(max(dur, 0.1) * SR), 0.15, SR)
    return dsp.fade_edges(x * a * 0.5, SR)


# ======================================================================= plucked strings
def _pluck(p, vel, dur, rng, t60, bright, position, pulse_ms, body, rel=0.08, noise_mix=0.15, exc_lp=None):
    f = hz(p)
    a, v = _amp(vel)
    n = int(min(dur + rel * 2 + 0.02, t60 * 1.2) * SR) if dur < t60 else int(t60 * 1.2 * SR)
    n = max(n, int(0.06 * SR))
    w = max(8, int(pulse_ms / 1000 * SR * (1.3 - 0.5 * v)))
    exc = np.sin(np.linspace(0, np.pi, w)) + noise_mix * dsp.noise(w, rng)
    if exc_lp:
        exc = dsp.onepole_lp(np.concatenate([exc, np.zeros(w)]), min(exc_lp, 9000))
    exc = dsp.comb_pick(np.concatenate([exc, np.zeros(int(SR / f) + 2)]), f, position)
    exc /= np.sqrt(np.mean(exc ** 2)) + 1e-9
    y = dsp.ks_string(f, n, exc, t60=t60, bright=bright * (0.6 + 0.5 * v))
    for kind, fc, q, g in body:
        y = dsp.filt(y, kind, fc, q, g)
    y *= dsp.release_tail(np.ones(n), int(dur * SR), rel, SR)
    y = dsp.dc_block(y)
    pk = np.max(np.abs(y)) + 1e-9
    return dsp.fade_edges(y / pk * a * 0.5, SR, 0.0003, 0.01)


@instrument("upright_bass", 28, 67, "A", mono=True, family="bass", gm=32)
def upright_bass(p, vel, dur, rng, prm):
    """Finger-plucked double bass: soft wide pulse, pluck near the end of the fingerboard, wood body."""
    t60 = float(np.clip(2.5 * (41.2 / hz(p)) ** 0.4, 1.1, 2.6))
    body = [("highpass", 50, 0.7, 0), ("peak", 100, 3.0, 5.0), ("peak", 210, 4.0, 3.0), ("peak", 450, 3.0, 2.0),
            ("peak", 800, 1.5, 3.0), ("lowpass", 4000, 0.7, 0)]
    y = _pluck(p, vel, dur, rng, t60, prm.get("bright", 0.36), 0.2, 2.4, body, rel=0.05, noise_mix=0.25,
               exc_lp=hz(p) * (3 + 25 * (vel / 127) ** 1.5))
    n = len(y)
    t = _t(n)
    _, v = _amp(vel)
    thump = dsp.onepole_lp(dsp.noise(n, rng), 300) * np.exp(-t / 0.015) * 0.10 * v
    finger = dsp.filt(dsp.noise(n, rng), "bandpass", 2500, 0.8) * np.exp(-t / 0.007) * 0.04 * v
    return y + thump + finger


@instrument("electric_bass", 28, 67, "A", mono=True, family="bass", gm=33)
def electric_bass(p, vel, dur, rng, prm):
    t60 = float(np.clip(3.5 * 2 ** (-(p - 28) / 30), 1.2, 3.5))
    body = [("peak", 80, 0.9, 3.0), ("peak", 800, 1.0, 1.5), ("lowpass", 4500, 0.7, 0)]
    y = _pluck(p, vel, dur, rng, t60, prm.get("bright", 0.5), 0.12, 1.6, body, rel=0.04, noise_mix=0.05)
    return dsp.soft_clip(y * 1.4, 1.0) * 0.7


@instrument("guitar_nylon", 40, 83, "A", family="guitar", gm=24)
def guitar_nylon(p, vel, dur, rng, prm):
    t60 = float(np.clip(4.0 * 2 ** (-(p - 40) / 24), 1.0, 4.0))
    body = [("peak", 100, 1.5, 4.0), ("peak", 210, 2.0, 3.0), ("peak", 2800, 1.0, 2.0), ("highpass", 70, 0.7, 0)]
    return _pluck(p, vel, dur, rng, t60, 0.45, 0.17, 1.2, body, rel=0.1)


@instrument("guitar_jazz", 40, 86, "B", family="guitar", gm=26)
def guitar_jazz(p, vel, dur, rng, prm):
    """Archtop on the neck pickup: dark, short sustain, warm mids."""
    t60 = float(np.clip(2.2 * 2 ** (-(p - 40) / 24), 0.7, 2.2))
    body = [("peak", 180, 1.0, 2.0), ("peak", 700, 1.2, 2.0), ("lowpass", 2600, 0.8, 0), ("highpass", 80, 0.7, 0)]
    y = _pluck(p, vel, dur, rng, t60, 0.3, 0.22, 1.8, body, rel=0.07)
    return dsp.soft_clip(y * 1.3, 0.8) * 0.75


@instrument("harp", 24, 103, "A", family="strings", gm=46)
def harp(p, vel, dur, rng, prm):
    t60 = float(np.clip(6.0 * 2 ** (-(p - 24) / 26), 1.2, 6.0))
    body = [("peak", 250, 1.0, 2.0), ("highpass", 40, 0.7, 0)]
    return _pluck(p, vel, max(dur, t60), rng, t60, 0.55, 0.32, 1.5, body, rel=0.3)


@instrument("strings_pizz", 28, 96, "B", family="strings", gm=45)
def strings_pizz(p, vel, dur, rng, prm):
    t60 = float(np.clip(1.2 * 2 ** (-(p - 28) / 30), 0.3, 1.2))
    body = [("peak", 300, 1.0, 3.0), ("peak", 1100, 1.5, 2.0), ("lowpass", 5000, 0.7, 0)]
    out = 0
    for d in (-6, 0, 7):  # a small section
        out = out + _pluck(p + d / 100, vel, dur, rng, t60, 0.45, 0.25, 2.0, body, rel=0.1)
    return out / 2


# ======================================================================= bowed and blown
def _ensemble(p, vel, dur, rng, voices, cents, vib_cents, attack, release, bright_lo, bright_hi,
              formants, osc="saw", noise_amt=0.01, scoop=0.0):
    f = hz(p)
    a, v = _amp(vel)
    n = int((dur + release * 1.6 + 0.02) * SR)
    t = _t(n)
    x = np.zeros(n)
    for i in range(voices):
        det = 2 ** (rng.uniform(-cents, cents) / 1200) if voices > 1 else 1.0
        vib = dsp.vibrato(n, SR, rate=rng.uniform(4.8, 6.0), cents=vib_cents, delay=rng.uniform(0.12, 0.35),
                          rise=0.4, rng=rng)
        fr = f * det * vib
        if scoop:
            fr = fr * 2 ** (-scoop * np.exp(-t / 0.045) / 1200)
        off = int(rng.uniform(0, 0.02) * SR) if voices > 1 else 0
        if osc == "saw":
            o = dsp.saw(fr, n, SR, rng.uniform(0, 1))
        else:
            o = dsp.pulse(fr, n, osc, SR, rng.uniform(0, 1))
        if off:
            o = np.concatenate([np.zeros(off), o[:-off]])
        x += o
    x /= math.sqrt(voices)
    env = dsp.adsr(n, SR, attack * (1.4 - 0.6 * v), 0.3, 0.85, release, dur)
    fc = (bright_lo + (bright_hi - bright_lo) * v ** 1.3) * (0.55 + 0.45 * env)
    x = dsp.sweep_filter(x, np.maximum(fc, f * 1.5), "lowpass", 0.6)
    for fcen, q, g in formants:
        x = dsp.filt(x, "peak", fcen, q, g)
    if noise_amt:
        x += dsp.filt(dsp.noise(n, rng), "bandpass", min(f * 6, 9000), 0.7) * noise_amt
    x *= env
    return dsp.fade_edges(x * a * 0.22, SR)


STRING_FORMANTS = [(280, 1.2, 3.0), (1100, 1.5, 2.0), (2900, 1.2, 2.5)]


@instrument("strings", 28, 103, "B", family="strings", gm=48)
def strings(p, vel, dur, rng, prm):
    """String section (ensemble). Slow bow attack; brightness follows dynamics."""
    return _ensemble(p, vel, dur, rng, prm.get("voices", 6), 9, prm.get("vibrato", 14), 0.12, 0.35, 1400, 6000,
                     STRING_FORMANTS, noise_amt=0.012)


# ----------------------------------------------------------------------- solo bowed strings
# Helmholtz string source (additive, bow-position comb, force-dependent brightness, highs that
# arrive late and leave early) through a dense modal body. Vibrato sweeping the harmonics across
# the body's peaks is what makes a bowed string sound alive; a few broad formants cannot do it.
BODIES = {
    # signature low modes (Hz, Q, gain), dense-mode span scale, bridge-hill centre, nasal dip centre
    "violin": {"low": [(275, 22, 0.55), (405, 25, 0.35), (470, 28, 1.0), (545, 26, 0.85)],
               "scale": 1.0, "hill": 2600, "dip": 1250},
    "viola": {"low": [(225, 20, 0.6), (330, 24, 0.4), (390, 26, 1.0), (450, 25, 0.8)],
              "scale": 0.8, "hill": 2100, "dip": 1000},
    "cello": {"low": [(100, 18, 0.6), (150, 22, 0.4), (185, 24, 1.0), (215, 22, 0.9)],
              "scale": 0.42, "hill": 1500, "dip": 600},
}
# a grand soundboard's broad low wooden modes (Hz, Q, gain); the rest of the board is modelled as noise
BOARD_MODES = [(95, 10, 0.7), (140, 11, 0.6), (210, 12, 0.7), (320, 13, 0.6)]
_BODY_IR: dict[tuple, np.ndarray] = {}
HIGH_BODY = 0.55  # level of the dense high band against the modal body (unit energy each)


def _board_ir(side: int, pedal: bool = False) -> np.ndarray:
    """A piano soundboard as one microphone hears it. A well-built board has no prominent peaks, so
    its response is modelled as decaying noise whose highs die sooner than its lows, plus a few broad
    low wooden modes. With the dampers raised, every undamped string answers too: a long, quiet,
    spectrally flat wash."""
    key = ("board", side, pedal)
    if key in _BODY_IR:
        return _BODY_IR[key]
    r = np.random.default_rng(zlib.crc32(f"board-{side}-{pedal}".encode()))
    n = int((2.5 if pedal else 0.3) * SR)
    t = _t(n)
    ir = np.zeros(n)
    for fc in (63, 125, 250, 500, 1000, 2000, 4000, 8000):
        t60 = 0.22 * (250 / fc) ** 0.45  # about 0.3 s in the bass, 0.05 s at 8 kHz
        # equal energy per band (long bass decay is not extra level), gentle roll-off at the top
        gain = min(1.0, (5000 / fc) ** 1.2) * math.sqrt(0.22 * (250 / 1000) ** 0.45 / t60)
        b = dsp.filt(r.standard_normal(n), "bandpass", fc, 1.2)
        ir += gain * b * np.exp(-6.9 * t / t60)
        if pedal:  # sympathetic strings: much longer, about 26 dB down
            ir += 0.05 * gain * b * np.exp(-6.9 * t / (2.2 * (250 / fc) ** 0.3))
    for f, q, g in BOARD_MODES:
        ir += 0.3 * g * (f / 1000) * (30 / q) * np.exp(-np.pi * f * t / q) * np.sin(2 * np.pi * f * t + r.uniform(0, 6.28))
    # raw noise leaves deep random notches, and a note whose fundamental falls in one goes quiet; keep
    # a third of the fine ripple (in dB) around the smoothed envelope, and keep the phase (the timing)
    H = np.fft.rfft(ir)
    mag = np.abs(H) + 1e-12
    k = max(3, int(40 * n / SR))  # smooth over about 40 Hz
    smooth = np.exp(np.convolve(np.log(mag), np.ones(k) / k, mode="same"))
    ir = np.fft.irfft(H / mag * smooth * (mag / smooth) ** 0.35, n)
    ir /= math.sqrt(float(np.sum(ir[: int(0.3 * SR)] ** 2)))
    _BODY_IR[key] = ir
    return ir


def _body_ir(kind: str, side: int) -> np.ndarray:
    """Impulse response of one body as heard by one microphone (fixed per instrument and side)."""
    key = (kind, side)
    if key in _BODY_IR:
        return _BODY_IR[key]
    cfg = BODIES[kind]
    r = np.random.default_rng(zlib.crc32(f"body-{kind}-{side}".encode()))
    n = int(0.15 * SR)
    t = _t(n)
    modes = [(f * (1 + r.uniform(-0.01, 0.01)), q, g) for f, q, g in cfg["low"]]
    k = cfg["scale"]
    for _ in range(90):
        f = math.exp(r.uniform(math.log(560 * k), math.log(10000 * k)))
        hill = math.exp(-0.5 * (math.log(f / cfg["hill"]) / 0.35) ** 2)
        dip = 1 - 0.55 * math.exp(-0.5 * (math.log(f / cfg["dip"]) / 0.18) ** 2)
        roll = min(1.0, (4500 * k / f) ** 1.6)
        g = r.uniform(0.25, 1.0) * (0.45 + 0.9 * hill) * dip * roll
        q = r.uniform(16, 40) * (1 - 0.45 * min(1.0, f / (7000 * k)))
        modes.append((f, q, g))
    ir = np.zeros(n)
    for f, q, g in modes:
        if f >= 0.45 * SR:
            continue
        a = g * (f / 1000.0) * (30.0 / q)  # equal spectral peak height for equal g
        ir += a * np.exp(-np.pi * f * t / q) * np.sin(2 * np.pi * f * t + r.uniform(0, 2 * np.pi))
    # above the bridge hill the modes overlap so densely that the body answers like brief noise,
    # falling about 8 dB per octave; a few sparse modes there would leave the top end dead
    hb = dsp.filt(dsp.filt(r.standard_normal(n), "highpass", 3500 * k), "lowpass", 8000 * k)
    hb *= np.exp(-6.9 * t / 0.012)
    ir /= math.sqrt(float(np.sum(ir ** 2)))
    ir += HIGH_BODY * hb / math.sqrt(float(np.sum(hb ** 2)))
    ir /= math.sqrt(float(np.sum(ir ** 2)))
    _BODY_IR[key] = ir
    return ir


def _lp_noise(n, rng, hz_, k=1.0):
    """Smooth random wander in [-k, k] (a slow bow or finger), band-limited to about hz_."""
    m = max(2, int(n / SR * hz_) + 2)
    pts = rng.uniform(-k, k, m)
    return np.interp(np.linspace(0, m - 1, n), np.arange(m), pts)


def _bowed(p, vel, dur, rng, prm, kind, bright_lo, bright_hi, vib_default, ring, open_low):
    """One bowed note. prm: slur (no new bow attack), vel_to (velocity at the note's end: a hairpin
    inside the note), vibrato (cents), and from the renderer _prev_p (pitch slurred from),
    _tie_out (the next note follows at once, so the string does not ring on), _grp and _grp_i (the
    onset and index of a double stop: one bow and one vibrating hand serve every note of it)."""
    f0 = hz(p)
    a, v = _amp(vel)
    slur = bool(prm.get("slur"))
    tie_out = bool(prm.get("_tie_out"))
    grp_i = int(prm.get("_grp_i", 0))
    brng = np.random.default_rng(int(prm["_grp"] * 1000) + 7) if "_grp" in prm else rng  # the bow and hand
    is_open = abs(p - open_low) < 0.5  # the lowest string cannot be stopped, so it cannot vibrate
    # an open string rings on freely after the bow leaves; a stopped one is damped by the finger pad
    rel = 0.03 if tie_out else float(np.clip(ring * (2.5 if is_open else 1.0) * 2 ** (-(p - 55) / 24), 0.1, 1.2))
    n = int((dur + rel * 1.6 + 0.03) * SR)
    t = _t(n)
    gate = int(dur * SR)
    # pitch: vibrato (lighter on short notes), slow drift, onset wobble, slur glide
    depth = 0.0 if is_open else float(prm.get("vibrato", vib_default)) * (0.35 if dur < 0.25 else 1.0)
    delay = 0.0 if slur else brng.uniform(0.1, 0.22)
    # a hand, not an LFO: rate and width drift cycle to cycle, width grows with the dynamic, and the
    # cycle is slightly lopsided; its mean stays on the pitch, because the ear hears the mean
    rate = brng.uniform(5.0, 6.4) * (1 + 0.15 * _lp_noise(n, brng, 2.5))
    width = depth * (0.8 + 0.4 * v) * (1 + 0.35 * _lp_noise(n, brng, 1.0))
    width = width * np.clip((t - delay) / 0.25, 0, 1)
    vph = 2 * np.pi * np.cumsum(rate) / SR + brng.uniform(0, 2 * np.pi)
    vib = 2 ** (width * (np.sin(vph) + 0.15 * np.sin(2 * vph)) / 1200)
    cents = _lp_noise(n, rng, 2.0, 3.0) + _lp_noise(n, rng, 25.0, 1.2)
    if not slur:
        cents = cents + rng.uniform(-9, 9) * np.exp(-t / 0.035)
    amp_dip = np.ones(n)
    prev = prm.get("_prev_p")
    if slur and prev is not None and abs(prev - p) >= 1:
        gl = min(0.06, 0.012 + 0.004 * abs(prev - p))
        s = np.clip(t / gl, 0, 1)
        s = s * s * (3 - 2 * s)
        cents = cents + (prev - p) * 100 * (1 - s)
        amp_dip = 1 - 0.3 * np.exp(-0.5 * ((t - gl * 0.5) / (gl * 0.4)) ** 2)
    freq = f0 * vib * 2 ** (cents / 1200)
    ph = 2 * np.pi * np.cumsum(freq) / SR
    # bow envelope: attack by bow speed and pressure, in-note hairpin, bow-pressure wander
    ta = 0.012 if slur else float(np.clip(0.07 - 0.055 * v, 0.012, 0.07))
    env = np.clip(t / ta, 0, 1) ** 1.5
    if not slur and vel > 100:  # martelé bite
        env = env * (1 + 0.25 * (vel - 100) / 27 * np.exp(-np.maximum(t - ta, 0) / 0.07))
    v_to = prm.get("vel_to")
    if v_to is not None and gate > 0:
        lv = np.interp(np.minimum(t, dur), [0, dur], [1.0, (v_to / 127.0) ** 1.6 / max(a, 1e-4)])
        env = env * lv
    env = env * (1 + 0.06 * _lp_noise(n, brng, 3.0)) * amp_dip
    tail = np.ones(n)
    if gate < n:
        tr = t[gate:] - t[gate]
        tail[gate:] = np.exp(-tr / max(rel, 1e-3) * 4.6)
        land = min(0.015, rel * 0.4)
        sm = np.clip(tr / land, 0, 1)
        sm = sm * sm * (3 - 2 * sm)
        tail[gate:] = 1 - sm * (1 - tail[gate:])
    env = env * tail
    # Helmholtz spectrum: ~1/k with a comb at the bow position, a force-dependent rolloff, and
    # highs that bloom late and die early (env ** (1 + 0.04 k))
    beta = rng.uniform(0.085, 0.13)
    vend = v if v_to is None else (v + v_to / 127.0) / 2
    # thicker, wound low strings round the Helmholtz corner more: a darker top for the same force
    fc = (bright_lo + (bright_hi - bright_lo) * vend ** 1.2) * (f0 / 440) ** 0.35
    kmax = int(min(70, 0.45 * SR / (f0 * 1.03), 13000 / f0))
    base = np.power(np.clip(env / max(float(env.max()), 1e-9), 1e-6, 1.0), 0.04)
    envk = env.copy()
    src = np.zeros(n)
    for k in range(1, kmax + 1):
        envk = envk * base
        # the bridge sees a sawtooth (1/k); the bow position only digs partial notches near k = 1/beta
        ak = (0.35 + 0.65 * abs(math.sin(math.pi * k * beta))) / k
        ak /= 1 + (k * f0 / fc) ** 2
        if k <= 12:
            ak = ak * (1 + 0.1 * _lp_noise(n, rng, 4.0))
        src += ak * envk * np.sin(k * ph + rng.uniform(0, 2 * np.pi))
    # bow noise: rosin is broadband; it bursts at each slip and hisses faintly while the hair sticks
    slip = (0.5 + 0.5 * np.cos(ph)) ** 6
    bn = dsp.filt(dsp.filt(dsp.noise(n, rng), "highpass", 1200), "lowpass", min(11000, 0.45 * SR))
    grit = 1 + 0.3 * float(np.clip((open_low + 9 - p) / 9, 0, 1))  # thick low strings: more rosin
    src += bn * (0.25 + slip) * env * (0.05 + 0.04 * (1 - v)) * grit
    if not slur and grp_i == 0:  # one bow stroke scratches once, however many strings it takes
        # before the single Helmholtz corner settles the string slips several times per period,
        # irregularly: a raucous, pitch-locked crackle that the bow cleans up within a few periods
        jit = np.cumsum(1 + 0.6 * dsp.filt(dsp.noise(n, rng), "lowpass", 3 * f0)) / SR
        multi = (0.5 + 0.5 * np.cos(2 * np.pi * 2 * f0 * jit)) ** 4
        sc = dsp.filt(dsp.noise(n, rng), "bandpass", 2500, 0.6) * (0.3 + multi)
        src += sc * np.exp(-t / 0.04) * 0.16 * (0.4 + v) * np.clip(t / 0.002, 0, 1)
    src = dsp.fade_edges(src, SR)
    out = np.vstack([fftconvolve(src, _body_ir(kind, s))[:n] for s in (0, 1)])
    return out * a * 0.16



@instrument("violin", 55, 103, "B", mono=True, family="strings", gm=40)
def violin(p, vel, dur, rng, prm):
    """Solo violin: Helmholtz source, dense modal body, slurs, in-note hairpins, double stops.
    params {"model": "physical"} plays it on the friction-driven waveguide (needs numba), one bow
    stroke per slurred phrase."""
    if prm.get("_phrase") and bowed.available():
        return bowed.render_phrase(prm["_phrase"], "violin", rng, prm, [_body_ir("violin", s) for s in (0, 1)], 55, 0.4) * 0.07
    return _bowed(p, vel, dur, rng, prm, "violin", 1600, 6500, 20, 0.4, 55)


@instrument("viola", 48, 91, "C", mono=True, family="strings", gm=41)
def viola(p, vel, dur, rng, prm):
    return _bowed(p, vel, dur, rng, prm, "viola", 1250, 5000, 18, 0.45, 48)


@instrument("cello", 36, 81, "C", mono=True, family="strings", gm=42)
def cello(p, vel, dur, rng, prm):
    return _bowed(p, vel, dur, rng, prm, "cello", 800, 4000, 18, 0.6, 36)


@instrument("contrabass", 28, 67, "C", mono=True, family="strings", gm=43)
def contrabass(p, vel, dur, rng, prm):
    return _ensemble(p, vel, dur, rng, prm.get("voices", 3), 6, 12, 0.12, 0.3, 500, 2500,
                     [(120, 1.2, 4), (500, 1.5, 2)], noise_amt=0.01)


@instrument("brass_section", 40, 84, "B", family="brass", gm=61)
def brass_section(p, vel, dur, rng, prm):
    return _ensemble(p, vel, dur, rng, 3, 7, 6, 0.05, 0.18, 700, 7000,
                     [(1200, 1.0, 3), (2500, 1.5, 2)], noise_amt=0.004, scoop=25)


@instrument("trumpet", 54, 84, "C", mono=True, family="brass", gm=56)
def trumpet(p, vel, dur, rng, prm):
    return _ensemble(p, vel, dur, rng, 1, 0, prm.get("vibrato", 8), 0.035, 0.12, 900, 9000,
                     [(1300, 1.2, 4), (2600, 1.5, 3)], noise_amt=0.006, scoop=30)


@instrument("trombone", 40, 72, "C", mono=True, family="brass", gm=57)
def trombone(p, vel, dur, rng, prm):
    return _ensemble(p, vel, dur, rng, 1, 0, prm.get("vibrato", 6), 0.045, 0.15, 500, 5000,
                     [(500, 1.2, 3), (1200, 1.5, 2)], noise_amt=0.005, scoop=20)


@instrument("french_horn", 34, 77, "C", mono=True, family="brass", gm=60)
def french_horn(p, vel, dur, rng, prm):
    return _ensemble(p, vel, dur, rng, 1, 0, 5, 0.06, 0.2, 350, 2500, [(400, 1.0, 4), (900, 1.5, -2)],
                     noise_amt=0.003, scoop=15)


@instrument("tuba", 28, 65, "C", mono=True, family="brass", gm=58)
def tuba(p, vel, dur, rng, prm):
    return _ensemble(p, vel, dur, rng, 1, 0, 4, 0.06, 0.18, 250, 1800, [(230, 1.0, 4)], noise_amt=0.003, scoop=15)


@instrument("sax_alto", 49, 81, "C", mono=True, family="reeds", gm=65)
def sax_alto(p, vel, dur, rng, prm):
    return _ensemble(p, vel, dur, rng, 1, 0, prm.get("vibrato", 12), 0.03, 0.1, 1200, 6500,
                     [(650, 1.4, 5), (1500, 1.6, 3), (2700, 2.0, 3)], noise_amt=0.03, scoop=20)


@instrument("sax_tenor", 44, 76, "C", mono=True, family="reeds", gm=66)
def sax_tenor(p, vel, dur, rng, prm):
    return _ensemble(p, vel, dur, rng, 1, 0, prm.get("vibrato", 12), 0.03, 0.12, 900, 5000,
                     [(500, 1.4, 5), (1200, 1.6, 3), (2400, 2.0, 3)], noise_amt=0.035, scoop=25)


def _wind(p, vel, dur, rng, harmonics, breath, vib_cents, attack, chiff=0.0, formants=()):
    f = hz(p)
    a, v = _amp(vel)
    n = int((dur + 0.15) * SR)
    t = _t(n)
    vib = dsp.vibrato(n, SR, rate=rng.uniform(4.6, 5.6), cents=vib_cents, delay=0.18, rise=0.3, rng=rng)
    ph = np.cumsum(f * vib) / SR
    x = np.zeros(n)
    bright = 0.5 + 0.5 * v
    for k, am in harmonics:
        if k * f < 0.45 * SR:
            x += am * (bright ** (k - 1)) * np.sin(2 * np.pi * k * ph)
    x += dsp.filt(dsp.noise(n, rng), "bandpass", min(f * 2, 8000), 1.2) * breath * (0.6 + 0.4 * v)
    if chiff:
        x += dsp.filt(dsp.noise(n, rng), "bandpass", min(f * 4, 9000), 2) * np.exp(-t / 0.03) * chiff
    for fc, q, g in formants:
        x = dsp.filt(x, "peak", fc, q, g)
    x *= dsp.adsr(n, SR, attack, 0.2, 0.9, 0.08, dur)
    return dsp.fade_edges(x * a * 0.3, SR)


@instrument("flute", 60, 96, "C", mono=True, family="woodwinds", gm=73)
def flute(p, vel, dur, rng, prm):
    return _wind(p, vel, dur, rng, [(1, 1), (2, 0.35), (3, 0.12), (4, 0.04)], 0.09, prm.get("vibrato", 14), 0.05,
                 chiff=0.15)


@instrument("clarinet", 50, 91, "C", mono=True, family="woodwinds", gm=71)
def clarinet(p, vel, dur, rng, prm):
    return _wind(p, vel, dur, rng, [(1, 1), (2, 0.05), (3, 0.5), (4, 0.04), (5, 0.3), (7, 0.15), (9, 0.08)],
                 0.03, prm.get("vibrato", 0), 0.04)


@instrument("oboe", 58, 91, "C", mono=True, family="woodwinds", gm=68)
def oboe(p, vel, dur, rng, prm):
    return _wind(p, vel, dur, rng, [(k, 1 / k ** 0.6) for k in range(1, 12)], 0.02, prm.get("vibrato", 12), 0.03,
                 formants=[(1100, 1.5, 6), (2900, 2.0, 4)])


@instrument("bassoon", 34, 75, "C", mono=True, family="woodwinds", gm=70)
def bassoon(p, vel, dur, rng, prm):
    return _wind(p, vel, dur, rng, [(k, 1 / k ** 0.7) for k in range(1, 12)], 0.02, prm.get("vibrato", 8), 0.04,
                 formants=[(480, 1.5, 6), (1150, 2.0, 3)])


@instrument("choir", 40, 84, "C", family="voices", gm=52)
def choir(p, vel, dur, rng, prm):
    vowel = {"a": [(800, 4, 8), (1150, 5, 5), (2900, 6, 3)], "o": [(450, 4, 8), (800, 5, 5), (2830, 6, 2)],
             "u": [(325, 4, 8), (700, 5, 4), (2530, 6, 1)]}[prm.get("vowel", "a")]
    return _ensemble(p, vel, dur, rng, 6, 12, 18, 0.2, 0.4, 1500, 4000, vowel, noise_amt=0.02)


# ======================================================================= synths
@instrument("pad", 36, 96, "A", family="synth", gm=89)
def pad(p, vel, dur, rng, prm):
    return _ensemble(p, vel, dur, rng, prm.get("voices", 7), prm.get("detune", 14), 4, prm.get("attack", 0.6),
                     prm.get("release", 1.2), 800, 4000, [], noise_amt=0)


@instrument("synth_lead", 48, 96, "A", mono=True, family="synth", gm=81)
def synth_lead(p, vel, dur, rng, prm):
    f = hz(p)
    a, v = _amp(vel)
    n = int((dur + 0.2) * SR)
    t = _t(n)
    vib = dsp.vibrato(n, SR, 5.5, prm.get("vibrato", 10), 0.3, 0.3, rng)
    x = dsp.saw(f * vib, n) + 0.6 * dsp.saw(f * vib * 2 ** (7 / 1200), n, SR, 0.3)
    env = dsp.adsr(n, SR, 0.005, 0.25, 0.7, 0.12, dur)
    fc = 600 + (3500 + 5000 * v) * (0.3 + 0.7 * np.exp(-t / 0.25)) * env
    x = dsp.sweep_filter(x, fc, "lowpass", prm.get("q", 1.2)) * env
    return dsp.fade_edges(x * a * 0.25, SR)


@instrument("synth_bass", 24, 60, "A", mono=True, family="synth", gm=38)
def synth_bass(p, vel, dur, rng, prm):
    f = hz(p)
    a, v = _amp(vel)
    n = int((dur + 0.08) * SR)
    t = _t(n)
    x = dsp.saw(f, n) * 0.7 + dsp.pulse(f, n, 0.5) * 0.5 + 0.5 * np.sin(2 * np.pi * f * t)
    env = dsp.adsr(n, SR, 0.003, 0.2, 0.75, 0.04, dur)
    fc = f * 1.5 + (300 + 2400 * v) * np.exp(-t / prm.get("decay", 0.12))
    x = dsp.sweep_filter(x, fc, "lowpass", prm.get("q", 1.5)) * env
    return dsp.fade_edges(dsp.soft_clip(x * a * 0.5, 1.2) * 0.6, SR)


@instrument("sub_boom", 24, 55, "A", mono=True, family="synth", gm=38)
def sub_boom(p, vel, dur, rng, prm):
    f = hz(p)
    a, v = _amp(vel)
    n = int((dur + 0.05) * SR)
    t = _t(n)
    fr = f * (1 + 1.0 * np.exp(-t / 0.03))
    x = np.sin(2 * np.pi * np.cumsum(fr) / SR) * dsp.adsr(n, SR, 0.002, 0.8, 0.6, 0.06, dur)
    return dsp.fade_edges(dsp.soft_clip(x * (1 + 2 * v), 1.5) * a * 0.5, SR)


@instrument("pluck", 40, 100, "A", family="synth", gm=84)
def pluck(p, vel, dur, rng, prm):
    f = hz(p)
    a, v = _amp(vel)
    n = int((min(dur, 1.5) + 0.3) * SR)
    t = _t(n)
    x = dsp.saw(f, n) + dsp.saw(f * 1.004, n, SR, 0.5)
    fc = f + (1500 + 6000 * v) * np.exp(-t / 0.09)
    env = np.exp(-t / 0.5) * dsp.release_tail(np.ones(n), int(dur * SR), 0.15, SR)
    return dsp.fade_edges(dsp.sweep_filter(x, fc, "lowpass", 1.0) * env * a * 0.3, SR)


@instrument("bell_fm", 48, 100, "A", family="synth", gm=98)
def bell_fm(p, vel, dur, rng, prm):
    f = hz(p)
    a, v = _amp(vel)
    n = int(3.5 * SR)
    t = _t(n)
    I = (1 + 4 * v) * np.exp(-t / 0.8)
    x = np.sin(2 * np.pi * f * t + I * np.sin(2 * np.pi * 3.5 * f * t)) * np.exp(-t / 1.1)
    return dsp.fade_edges(x * a * 0.3, SR)


# ======================================================================= drums
KITS = {
    # kick: f_start, f_end, sweep_s, decay_s, click ; snare: tone_hz, decay, noise_decay ; ride/hat scale
    "jazz": {"kick": (130, 62, 0.028, 0.14, 0.18), "snare": (215, 0.06, 0.09), "metal": 1.0, "ride_tau": 1.4},
    "brushes": {"kick": (125, 60, 0.03, 0.13, 0.08), "snare": (205, 0.05, 0.09), "metal": 1.0, "ride_tau": 1.3},
    "acoustic": {"kick": (180, 50, 0.025, 0.24, 0.5), "snare": (190, 0.07, 0.11), "metal": 0.95, "ride_tau": 1.2},
    "analog": {"kick": (110, 50, 0.06, 0.9, 0.1), "snare": (180, 0.08, 0.12), "metal": 1.15, "ride_tau": 0.9},
    "analog_punch": {"kick": (160, 52, 0.025, 0.35, 0.7), "snare": (200, 0.06, 0.12), "metal": 1.1, "ride_tau": 1.0},
}
GM_DRUMS = {35: "kick", 36: "kick", 37: "stick", 38: "snare", 40: "brush_sweep", 39: "clap", 42: "hat_closed",
            44: "hat_pedal", 46: "hat_open", 49: "crash", 57: "crash", 51: "ride", 59: "ride", 53: "ride_bell",
            41: "tom", 43: "tom", 45: "tom", 47: "tom", 48: "tom", 50: "tom", 54: "tambourine", 56: "cowbell",
            69: "shaker", 70: "shaker", 75: "claves", 76: "woodblock", 77: "woodblock"}
_DRUM_CACHE: dict = {}


def _metal_bank(seed, n_part, lo, hi, tau, n, tilt=0.35):
    r = np.random.default_rng(seed)
    t = _t(n)
    freqs = np.exp(r.uniform(math.log(lo), math.log(hi), n_part))
    x = np.zeros(n)
    for fr in freqs:
        ta = tau * (500 / fr) ** 0.45
        x += (fr / 1000) ** (-tilt) * np.sin(2 * np.pi * fr * t + r.uniform(0, 6.28)) * np.exp(-t / ta)
    return x / math.sqrt(n_part)


def _drum(kind, key, vel_bucket, variant, kitname):
    kit = KITS.get(kitname, KITS["jazz"])
    rng = np.random.default_rng(zlib.crc32(repr((kind, key, vel_bucket, variant, kitname)).encode()))
    v = (vel_bucket + 0.5) / 8
    if kind == "kick":
        f1, f2, sw, dec, click = kit["kick"]
        f1 = f2 + (f1 - f2) * (0.6 + 0.5 * v)          # harder hits drop further
        n = int((dec * 6 + 0.05) * SR)
        t = _t(n)
        fr = f2 + (f1 - f2) * np.exp(-t / sw)
        x = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t / dec)
        x += dsp.filt(dsp.noise(n, rng), "highpass", 2000) * np.exp(-t / 0.003) * click * v
        x += np.sin(2 * np.pi * 320 * t) * np.exp(-t / 0.03) * 0.12 * v
        x = dsp.soft_clip(x * 1.8, 1.2) if kitname in ("analog", "acoustic") else x
        x = dsp.filt(dsp.filt(x, "highpass", 35), "peak", 350, 1.2, -2)
        return x * 0.9
    if kind == "snare":
        tone, tdec, ndec = kit["snare"]
        if kitname == "brushes":  # brush slap: soft attack, wide noise band, little body
            n = int(0.35 * SR)
            t = _t(n)
            hump = np.minimum(1, t / 0.006) * np.exp(-t / (0.05 + 0.04 * v))
            nz = dsp.filt(dsp.filt(dsp.noise(n, rng), "highpass", 600), "lowpass", 4500)
            body = np.sin(2 * np.pi * tone * 0.9 * t) * np.exp(-t / 0.04) * 0.1
            return (nz * hump + body) * 0.45
        n = int((ndec * 6 + 0.05) * SR)
        t = _t(n)
        drop = 1 + 0.09 * v * np.exp(-t / 0.015)
        ph = np.cumsum(tone * drop) / SR
        body = (np.sin(2 * np.pi * ph) + 0.5 * np.sin(2 * np.pi * 1.72 * ph)) * np.exp(-t / tdec)
        nz = dsp.filt(dsp.filt(dsp.noise(n, rng), "bandpass", 3800, 0.7), "highpass", 700)
        nenv = 0.7 * np.exp(-t / 0.025) + 0.3 * np.exp(-t / (ndec * (0.8 + 0.6 * v)))
        mix_body = 0.25 + 0.6 * v                       # light hits are mostly wires
        x = body * mix_body * 0.6 + nz * nenv * 1.1
        if v > 0.8:  # rim click on hard hits
            x += dsp.filt(dsp.noise(n, rng), "bandpass", 1500, 2) * np.exp(-t / 0.003) * 0.5
        return x * 0.5
    if kind == "brush_sweep":  # sustained swish; length is set by the note (sliced in drums())
        n = int(2.5 * SR)
        t = _t(n)
        nz = dsp.filt(dsp.filt(dsp.noise(n, rng), "highpass", 1500), "lowpass", 8000)
        nz = dsp.sweep_filter(nz, 3000 + 1200 * np.sin(2 * np.pi * 2.5 * t), "bandpass", 0.5)
        swell = 0.6 + 0.4 * np.sin(2 * np.pi * 1.0 * t - np.pi / 2) ** 2
        return nz * swell * np.minimum(1, t / 0.03) * 0.18
    if kind == "stick":
        n = int(0.12 * SR)
        t = _t(n)
        x = dsp.filt(dsp.noise(n, rng), "bandpass", 1700, 3) * np.exp(-t / 0.012)
        x += np.sin(2 * np.pi * 520 * t) * np.exp(-t / 0.02) * 0.6
        return x * 0.6
    if kind == "clap":
        n = int(0.4 * SR)
        t = _t(n)
        env = np.zeros(n)
        for d in (0, 0.011, 0.023, 0.031):
            i = int(d * SR)
            env[i:] += np.exp(-(t[i:] - d) / (0.006 if d < 0.03 else 0.12))
        return dsp.filt(dsp.noise(n, rng), "bandpass", 1300, 1.2) * env * 0.5
    if kind in ("hat_closed", "hat_pedal", "hat_open"):
        tau = {"hat_closed": 0.016, "hat_pedal": 0.035, "hat_open": 0.25}[kind] * (0.7 + 0.5 * v)
        n = int((tau * 7 + 0.03) * SR)
        t = _t(n)
        base = np.array([205.3, 304.4, 369.6, 522.7, 540.0, 800.0]) * kit["metal"]
        metal = sum(dsp.pulse(fr, n, 0.5, SR, rng.uniform(0, 1)) for fr in base) / 6
        metal = dsp.filt(dsp.filt(metal, "bandpass", 8500, 0.8), "highpass", 6000)
        nz = dsp.filt(dsp.noise(n, rng), "highpass", 7000) * 0.5
        x = (0.6 * metal / (np.std(metal) + 1e-9) + 0.4 * nz / (np.std(nz) + 1e-9)) * np.exp(-t / tau)
        if v < 0.4:
            x = dsp.filt(x, "lowpass", 8000)
        if kind == "hat_pedal":  # the foot "chick": a short low body plus closed metal
            x = x * 0.55 + dsp.filt(dsp.noise(n, rng), "bandpass", 900, 1.5) * np.exp(-t / 0.012) * 0.6
        return x * 0.06
    if kind in ("ride", "ride_bell", "crash"):
        # A cymbal is hundreds of inharmonic plate modes, not noise. The stick excites the low
        # modes first and energy cascades upward over tens of ms (the bloom); high modes die
        # sooner; beating pairs give the shimmer. Fixed seed: the same cymbal on every hit.
        tau = kit["ride_tau"] if kind != "crash" else 2.2
        n = int(min(tau * 3.2, 6.0) * SR)
        t = _t(n)
        r = np.random.default_rng(31 + int(kit["metal"] * 100) + (7 if kind == "crash" else 0))
        n_modes = 150
        freqs = np.exp(r.uniform(math.log(420), math.log(15500), n_modes)) * kit["metal"]
        freqs = freqs[freqs < 0.45 * SR]
        phases = r.uniform(0, 2 * np.pi, len(freqs))
        tilt = 0.75 - 0.45 * v                      # harder hits are brighter
        f_pk = 3200 if kind != "crash" else 2600     # spectral hump: a ride's energy centres near 3-5 kHz
        x = np.zeros(n)
        for fr, ph in zip(freqs, phases):
            fr_j = fr * (1 + rng.uniform(-0.0015, 0.0015))   # the stick lands somewhere new each time
            amp = min(1.0, fr / f_pk) ** 1.3 * (max(fr, f_pk) / f_pk) ** (-tilt) * (1 + 0.3 * rng.standard_normal())
            t_dec = tau * (2500 / fr) ** 0.5 * (0.8 + 0.4 * v)
            rise = 0.002 + 0.025 * (fr / 15000) * (1.4 - v)    # high modes bloom late
            x += amp * np.sin(2 * np.pi * fr_j * t + ph) * (1 - np.exp(-t / rise)) * np.exp(-t / t_dec)
        x /= np.sqrt(len(freqs))
        if kind != "crash":  # the stick "ping": a cluster around 2.5-4 kHz that speaks before the wash
            for k, fr in enumerate(r.uniform(2400, 4200, 5) * kit["metal"]):
                x += 0.15 * np.sin(2 * np.pi * fr * t + r.uniform(0, 6.28)) * np.exp(-t / (0.12 + 0.03 * k))
        tick = dsp.filt(dsp.noise(n, rng), "bandpass", 3500 + 2500 * v, 1.2) * np.exp(-t / 0.0015)
        x += tick * (0.4 + 0.8 * v)
        if kind == "ride_bell":
            for fr, am in ((780, 1.0), (1560 * 1.007, 0.6), (2350, 0.35), (3110, 0.2)):
                x += am * 0.6 * np.sin(2 * np.pi * fr * kit["metal"] * t) * np.exp(-t / 0.7)
        if kind == "crash":
            x *= np.minimum(1, t / 0.008)
            x += dsp.filt(dsp.noise(n, rng), "highpass", 2500) * np.exp(-t / 0.08) * 0.5 * v
        x = dsp.filt(dsp.filt(x, "highpass", 300), "highshelf", 9000, 0.7, -3)
        return x / (np.max(np.abs(x[: int(0.05 * SR)])) + 1e-9) * 0.19
    if kind == "tom":
        f = {41: 82, 43: 98, 45: 115, 47: 135, 48: 160, 50: 190}.get(key, 120)
        # circular membrane: modes at 1, 1.59, 2.14, 2.30, 2.65 with a short pitch drop;
        # upper modes die fast, so the attack is complex and the tail is a plain tone
        n = int(0.9 * SR)
        t = _t(n)
        drop = 1 + (0.06 + 0.12 * v) * np.exp(-t / 0.04)
        ph = np.cumsum(f * drop) / SR
        x = np.zeros(n)
        for ratio, am, dk in ((1.0, 1.0, 0.25), (1.594, 0.45, 0.09), (2.136, 0.3, 0.06), (2.296, 0.25, 0.05),
                              (2.653, 0.18, 0.04)):
            x += am * np.sin(2 * np.pi * ratio * ph + rng.uniform(0, 6.28)) * np.exp(-t / dk)
        x += dsp.filt(dsp.noise(n, rng), "bandpass", 2500, 0.8) * np.exp(-t / 0.004) * (0.2 + 0.4 * v)  # stick
        x += dsp.filt(dsp.noise(n, rng), "bandpass", f * 4, 1.2) * np.exp(-t / 0.05) * 0.12  # resonant head noise
        return dsp.fade_edges(x, SR, 0.0003, 0.02) * 0.35
    if kind in ("shaker", "tambourine", "cowbell", "claves", "woodblock"):
        n = int(0.3 * SR)
        t = _t(n)
        if kind == "shaker":
            return dsp.filt(dsp.noise(n, rng), "bandpass", 7000, 1.5) * np.minimum(1, t / 0.01) * np.exp(-t / 0.05) * 0.15
        if kind == "tambourine":
            return (_metal_bank(5, 20, 4000, 12000, 0.08, n) + 0.3 * dsp.filt(dsp.noise(n, rng), "highpass", 6000) * np.exp(-t / 0.05)) * 0.25
        f = {"cowbell": 560, "claves": 2500, "woodblock": 1000}[kind]
        x = np.sin(2 * np.pi * f * t) * np.exp(-t / (0.06 if kind == "cowbell" else 0.02))
        if kind == "cowbell":
            x += 0.6 * dsp.pulse(845, n) * np.exp(-t / 0.05)
        return x * 0.3
    return np.zeros(int(0.1 * SR))


@instrument("drums", 35, 81, "B", family="drums", drum=True, gm=0)
def drums(p, vel, dur, rng, prm):
    """GM drum map. params.kit: jazz | acoustic | analog | analog_punch. Hits are cached per velocity layer."""
    kind = GM_DRUMS.get(p)
    if kind is None:
        return np.zeros(int(0.05 * SR))
    kit = prm.get("kit", "jazz")
    vb = min(7, int(vel / 128 * 8))
    var = int(rng.integers(0, 3))
    key = (kind, p, vb, var, kit)
    if key not in _DRUM_CACHE:
        _DRUM_CACHE[key] = _drum(kind, p, vb, var, kit)
    x = _DRUM_CACHE[key]
    a, v = _amp(vel)
    if kind == "brush_sweep":  # the swish lasts as long as the note
        m = min(len(x), max(int(0.08 * SR), int(dur * SR)))
        x = x[:m].copy()
        x[-int(0.04 * SR):] *= np.linspace(1, 0, int(0.04 * SR))
    return x * (0.25 + 0.75 * a) * (1.0 + 0.05 * rng.standard_normal())


DRUM_PAN = {"kick": 0.0, "snare": -0.08, "stick": -0.08, "brush_sweep": -0.08, "clap": 0.0, "hat_closed": -0.35, "hat_pedal": -0.35,
            "hat_open": -0.35, "ride": 0.38, "ride_bell": 0.38, "crash": -0.45, "tom": 0.15, "shaker": 0.25,
            "tambourine": 0.3, "cowbell": 0.2, "claves": 0.2, "woodblock": 0.2}


def info(name: str) -> dict:
    if name not in REGISTRY:
        raise KeyError(f"unknown instrument {name!r}; known: {', '.join(sorted(REGISTRY))}")
    return REGISTRY[name]
