"""Signal primitives: filters, oscillators, envelopes, strings, noise. numpy + scipy only."""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

SR = 48000


# ---------------------------------------------------------------- biquads (RBJ formulas)
def biquad(kind: str, f0: float, sr: int = SR, q: float = 0.707, gain_db: float = 0.0):
    f0 = min(max(f0, 10.0), sr * 0.49)
    w = 2 * math.pi * f0 / sr
    cw, sw = math.cos(w), math.sin(w)
    alpha = sw / (2 * q)
    A = 10 ** (gain_db / 40)
    if kind == "lowpass":
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]; a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "highpass":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]; a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "bandpass":
        b = [alpha, 0, -alpha]; a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "notch":
        b = [1, -2 * cw, 1]; a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "peak":
        b = [1 + alpha * A, -2 * cw, 1 - alpha * A]; a = [1 + alpha / A, -2 * cw, 1 - alpha / A]
    elif kind == "lowshelf":
        sa = 2 * math.sqrt(A) * alpha
        b = [A * ((A + 1) - (A - 1) * cw + sa), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - sa)]
        a = [(A + 1) + (A - 1) * cw + sa, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - sa]
    elif kind == "highshelf":
        sa = 2 * math.sqrt(A) * alpha
        b = [A * ((A + 1) + (A - 1) * cw + sa), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - sa)]
        a = [(A + 1) - (A - 1) * cw + sa, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - sa]
    else:
        raise ValueError(kind)
    b = np.array(b) / a[0]
    a = np.array(a) / a[0]
    return b, a


def filt(x: np.ndarray, kind: str, f0: float, q: float = 0.707, gain_db: float = 0.0, sr: int = SR) -> np.ndarray:
    b, a = biquad(kind, f0, sr, q, gain_db)
    return signal.lfilter(b, a, x, axis=-1)


def sweep_filter(x: np.ndarray, cutoff: np.ndarray, kind: str = "lowpass", q: float = 0.707,
                 block: int = 64, sr: int = SR) -> np.ndarray:
    """Time-varying biquad: coefficients updated every `block` samples, state carried across."""
    y = np.empty_like(x)
    zi = np.zeros(2)
    for i in range(0, len(x), block):
        c = float(cutoff[min(i, len(cutoff) - 1)])
        b, a = biquad(kind, c, sr, q)
        y[i:i + block], zi = signal.lfilter(b, a, x[i:i + block], zi=zi)
    return y


def onepole_lp(x: np.ndarray, fc: float, sr: int = SR) -> np.ndarray:
    a = math.exp(-2 * math.pi * fc / sr)
    return signal.lfilter([1 - a], [1, -a], x, axis=-1)


def dc_block(x: np.ndarray, r: float = 0.9995) -> np.ndarray:
    return signal.lfilter([1, -1], [1, -r], x, axis=-1)


# ---------------------------------------------------------------- envelopes
def adsr(n: int, sr: int, a: float, d: float, s: float, r: float, gate: float) -> np.ndarray:
    """Exponential-segment ADSR. `gate` seconds of key-down, release after. Length n samples."""
    t = np.arange(n) / sr
    env = np.empty(n)
    a = max(a, 0.001)
    att = t < a
    env[att] = (t[att] / a) ** 0.7
    dec = ~att
    env[dec] = s + (1 - s) * np.exp(-(t[dec] - a) / max(d, 1e-3) * 3.0)
    g = int(gate * sr)
    if g < n:
        level = env[g - 1] if g > 0 else 0.0
        tr = t[g:] - gate
        env[g:] = level * np.exp(-tr / max(r, 1e-3) * 4.6)
    return env


def release_tail(env: np.ndarray, gate_n: int, r: float, sr: int) -> np.ndarray:
    """Multiply an envelope by a release from sample gate_n onward (damper)."""
    if gate_n >= len(env):
        return env
    out = env.copy()
    tr = np.arange(len(env) - gate_n) / sr
    decay = np.exp(-tr / max(r, 1e-3) * 4.6)
    # a damper lands over a few ms; an exponential that starts at full slope is an audible corner
    land = min(0.012, max(r, 1e-3) * 0.4)
    s = np.clip(tr / land, 0, 1)
    s = s * s * (3 - 2 * s)
    out[gate_n:] *= 1 - s * (1 - decay)
    return out


def fade_edges(x: np.ndarray, sr: int, fin: float = 0.001, fout: float = 0.004) -> np.ndarray:
    n_in, n_out = int(fin * sr), int(fout * sr)
    if n_in > 0 and len(x) > n_in:
        x[..., :n_in] *= np.linspace(0, 1, n_in)
    if n_out > 0 and len(x) > n_out:
        x[..., -n_out:] *= np.linspace(1, 0, n_out)
    return x


# ---------------------------------------------------------------- oscillators
def _polyblep(phase: np.ndarray, dt: np.ndarray) -> np.ndarray:
    out = np.zeros_like(phase)
    m = phase < dt
    t = phase[m] / dt[m] if np.ndim(dt) else phase[m] / dt
    out[m] = t + t - t * t - 1.0
    m2 = phase > 1.0 - (dt if np.ndim(dt) == 0 else dt)
    dt2 = dt[m2] if np.ndim(dt) else dt
    t2 = (phase[m2] - 1.0) / dt2
    out[m2] = t2 * t2 + t2 + t2 + 1.0
    return out


def phase_of(freq, n: int, sr: int = SR, phase0: float = 0.0) -> np.ndarray:
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,))
    return (phase0 + np.cumsum(f) / sr) % 1.0


def saw(freq, n: int, sr: int = SR, phase0: float = 0.0) -> np.ndarray:
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,))
    ph = phase_of(f, n, sr, phase0)
    dt = f / sr
    return 2.0 * ph - 1.0 - _polyblep(ph, dt)


def pulse(freq, n: int, width: float = 0.5, sr: int = SR, phase0: float = 0.0) -> np.ndarray:
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,))
    dt = f / sr
    ph = phase_of(f, n, sr, phase0)
    ph2 = (ph + (1 - width)) % 1.0
    return (2.0 * ph - 1.0 - _polyblep(ph, dt)) - (2.0 * ph2 - 1.0 - _polyblep(ph2, dt))


def sine(freq, n: int, sr: int = SR, phase0: float = 0.0) -> np.ndarray:
    return np.sin(2 * np.pi * phase_of(freq, n, sr, phase0))


def vibrato(n: int, sr: int, rate: float = 5.5, cents: float = 15.0, delay: float = 0.25,
            rise: float = 0.35, rng: np.random.Generator | None = None) -> np.ndarray:
    """Frequency multiplier with delayed onset and a little rate wander."""
    rng = rng or np.random.default_rng(0)
    t = np.arange(n) / sr
    depth = np.clip((t - delay) / max(rise, 1e-3), 0, 1) * cents
    wander = 1 + 0.06 * np.sin(2 * np.pi * 0.37 * t + rng.uniform(0, 6.28))
    ph = np.cumsum(rate * wander) / sr
    return 2 ** (depth * np.sin(2 * np.pi * ph + rng.uniform(0, 6.28)) / 1200.0)


# ---------------------------------------------------------------- noise
def noise(n: int, rng: np.random.Generator) -> np.ndarray:
    return rng.standard_normal(n)


def pink(n: int, rng: np.random.Generator) -> np.ndarray:
    w = rng.standard_normal(n)
    b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
    a = [1, -2.494956002, 2.017265875, -0.522189400]
    return signal.lfilter(b, a, w)


# ---------------------------------------------------------------- strings (plucked delay-line loop)
def ks_string(f0: float, n: int, excitation: np.ndarray, t60: float = 3.0, bright: float = 0.5,
              sr: int = SR) -> np.ndarray:
    """Plucked string: delay line with a 3-tap lowpass loop filter and fractional tuning.

    The loop gain g sets the decay to t60 at the fundamental; `bright` (0..1) sets how fast
    upper partials die relative to the fundamental. Computed in blocks of one period, so it
    runs at numpy speed.
    """
    # loop filter h = [c0, c1, c2] centred one sample late -> group delay ~1 sample
    p = 0.5 * (1 - bright) + 0.02           # p=0: no damping ; p=0.5: strong
    c = np.array([p / 2, 1 - p, p / 2])
    period = sr / f0
    D = period - 1.0                         # filter adds one sample of delay
    N = int(math.floor(D))
    frac = D - N
    # fractional delay by linear interpolation folded into the taps (lags N, N+1, N+2, N+3)
    taps = np.zeros(4)
    taps[:3] += c * (1 - frac)
    taps[1:] += c * frac
    g = 10 ** (-3 / (t60 * f0))              # per-period gain for -60 dB in t60
    taps *= g
    L = len(taps)
    y = np.zeros(n + N + L)
    x = np.zeros(n + N + L)
    m = min(len(excitation), n)
    x[N + L:N + L + m] = excitation[:m]
    off = N + L
    blk = max(1, N)
    for i in range(off, len(y), blk):
        j = min(i + blk, len(y))
        acc = x[i:j].copy()
        for k in range(L):
            acc += taps[k] * y[i - N - k:j - N - k]
        y[i:j] = acc
    return y[off:off + n]


def comb_pick(x: np.ndarray, f0: float, position: float, sr: int = SR) -> np.ndarray:
    """Pluck position: remove partials with a node at `position` (fraction of string length)."""
    d = int(round(position * sr / f0))
    if d < 1:
        return x
    y = x.copy()
    y[d:] -= x[:-d]
    return y


# ---------------------------------------------------------------- misc
def soft_clip(x: np.ndarray, drive: float = 1.0) -> np.ndarray:
    if drive <= 0:
        return x
    return np.tanh(x * drive) / math.tanh(drive)


def pan_gains(pan: float) -> tuple[float, float]:
    """Constant-power pan, pan in [-1, 1]."""
    ang = (pan + 1) * math.pi / 4
    return math.cos(ang), math.sin(ang)


def db(x: float) -> float:
    return 20 * math.log10(max(x, 1e-12))


def undb(d: float) -> float:
    return 10 ** (d / 20)
