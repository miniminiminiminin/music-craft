"""Measure a rendered WAV: loudness, peaks, dynamics, spectrum balance, stereo, silence."""
from __future__ import annotations

import numpy as np
from scipy.io import wavfile
from scipy import signal

from . import fx

BANDS = [("sub", 20, 60), ("low", 60, 250), ("lowmid", 250, 500), ("mid", 500, 2000),
         ("presence", 2000, 5000), ("brilliance", 5000, 10000), ("air", 10000, 20000)]

# Rough spectral tilt targets (dB relative to the mid band) for a finished acoustic-ensemble
# mix; wider for electronic music. Outside the window is worth a look, not an automatic fail.
BALANCE = {"sub": (-22, -4), "low": (-6, 6), "lowmid": (-6, 4), "presence": (-12, 0),
           "brilliance": (-20, -4), "air": (-34, -10)}


def read(path):
    sr, x = wavfile.read(str(path))
    if x.dtype.kind == "i":
        x = x.astype(np.float64) / np.iinfo(x.dtype).max
    x = np.atleast_2d(x.T if x.ndim > 1 else x)
    return sr, x


def measure(path, target_lufs: float | None = None) -> dict:
    sr, x = read(path)
    if sr != fx.SR:
        x = signal.resample_poly(x, fx.SR, sr, axis=1)
        sr = fx.SR
    mono = x.mean(axis=0)
    out = {"seconds": round(x.shape[1] / sr, 1)}
    out["lufs"] = round(fx.lufs(x, sr), 2)
    st = fx.short_term_lufs(x, sr)
    st = st[st > -70]
    out["lra_lu"] = round(float(np.percentile(st, 95) - np.percentile(st, 10)), 1) if len(st) > 2 else 0.0
    out["true_peak_db"] = round(fx.true_peak_db(x), 2)
    rms = np.sqrt(np.mean(mono ** 2))
    out["crest_db"] = round(20 * np.log10(np.max(np.abs(mono)) / (rms + 1e-12)), 1)
    out["clipped_samples"] = int(np.sum(np.abs(x) >= 0.9999))
    out["dc_offset"] = round(float(np.mean(mono)), 5)
    f, p = signal.welch(mono, sr, nperseg=8192)
    bands = {}
    for nm, lo, hi in BANDS:
        m = (f >= lo) & (f < hi)
        bands[nm] = 10 * np.log10(np.sum(p[m]) + 1e-20)
    ref = bands["mid"]
    out["bands_db_vs_mid"] = {k: round(v - ref, 1) for k, v in bands.items() if k != "mid"}
    if x.shape[0] == 2:
        l, r = x[0], x[1]
        out["stereo_correlation"] = round(float(np.corrcoef(l, r)[0, 1]), 2)
        side = (l - r) / 2
        mid = (l + r) / 2
        out["side_to_mid_db"] = round(10 * np.log10((np.mean(side ** 2) + 1e-20) / (np.mean(mid ** 2) + 1e-20)), 1)
    env = np.max(np.abs(x), axis=0)
    thr = 10 ** (-50 / 20)
    idx = np.where(env > thr)[0]
    out["lead_silence_s"] = round(idx[0] / sr, 2) if len(idx) else out["seconds"]
    out["tail_silence_s"] = round((x.shape[1] - idx[-1]) / sr, 2) if len(idx) else 0
    # longest internal dropout (> 1 s quieter than -45 dBFS short-term)
    hop = int(0.1 * sr)
    frames = np.array([np.sqrt(np.mean(mono[i:i + hop] ** 2)) for i in range(0, len(mono) - hop, hop)])
    quiet = 20 * np.log10(frames + 1e-12) < -45
    longest, cur = 0, 0
    if len(idx):
        a, b = idx[0] // hop, idx[-1] // hop
        for q in quiet[a:b]:
            if q:
                cur += 1
            else:  # a gap counts only when sound comes back after it (a fading tail is not a dropout)
                longest, cur = max(longest, cur), 0
    out["longest_gap_s"] = round(longest * 0.1, 1)
    flags = []
    if out["clipped_samples"]:
        flags.append(f"{out['clipped_samples']} clipped samples")
    if out["true_peak_db"] > -0.9:
        flags.append(f"true peak {out['true_peak_db']} dBTP above -1")
    if target_lufs is not None and abs(out["lufs"] - target_lufs) > 1.0:
        flags.append(f"loudness {out['lufs']} LUFS is off the {target_lufs} target")
    for k, (lo, hi) in BALANCE.items():
        v = out["bands_db_vs_mid"].get(k)
        if v is not None and not lo <= v <= hi:
            flags.append(f"{k} band {v:+.1f} dB vs mid (window {lo}..{hi})")
    if "stereo_correlation" in out and out["stereo_correlation"] < 0.2:
        flags.append(f"stereo correlation {out['stereo_correlation']} (mono-compatibility risk)")
    if out["longest_gap_s"] > 2.0:
        flags.append(f"internal dropout of {out['longest_gap_s']} s")
    if abs(out["dc_offset"]) > 0.005:
        flags.append(f"DC offset {out['dc_offset']}")
    out["flags"] = flags
    return out
