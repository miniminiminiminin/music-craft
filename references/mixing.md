# Mixing and mastering

Load when setting track levels, pans, EQ, compression and reverb in the score, and when `mc.py measure` flags something. The engine applies role defaults; override them per track.

## Balance and build order

1. Build in this order and bring each part in under what exists: drums, bass, rhythm/comping, lead, secondary leads, pads, percussion and effects. Anchor on the element the genre is about (kick and bass in dance music, the lead in jazz and pop).
2. Resting balance seeds (dB relative to the lead): kick -4 to -2, snare -3 to 0, bass -4 to -1, comping keys or guitar -8 to -4, pads -12 to -8, hats -14 to -8, ride in jazz -10 to -6.
3. Bass weight comes from faders, not EQ boosts. A boomy mix is a fader problem first.
4. A +/-1 dB nudge you cannot hear means the fader is close. A fader that always wants moving needs compression or a level change per section (`gain_db` per section via split tracks, or velocity).
5. Arrangement before mix: two parts in one register at once get an octave move, a different rhythm, or a rest. No more than two or three elements per frequency region per section. Choruses and peaks carry 20-30% more parts or level than verses.

## Panning

6. Kick, bass, snare and the lead at the centre; lows below 120 Hz effectively mono.
7. Treat hard left, hard right and dead centre as scarce; spread supporting parts between 20 and 75% (`pan` 0.2-0.75).
8. Parts sharing a frequency range go to opposite sides (piano vs guitar, two keyboards).
9. Seeds:
   - Jazz trio or quintet, audience view: drums as a stereo image (kit pans are built in), bass 0 to 0.15, piano -0.2 to -0.45 (its own pitch spread adds width), lead -0.1 to +0.1, second horn or vibes +0.3 to +0.45, guitar opposite the piano.
   - Big band: saxes -0.5 to -0.2, trombones +0.2 to +0.5, trumpets +0.4 to +0.7, rhythm section centre-heavy with piano and guitar opposite.
   - Orchestra: first violins -0.6, seconds -0.3, violas +0.2, cellos +0.45, basses +0.6, winds -0.2 to +0.2, brass +0.1 to +0.4, timpani and percussion centre-back (more reverb send).
   - Pop/rock: rhythm guitars +/-0.6 to 1.0, keys +/-0.4, backing parts +/-0.3 to 0.7.
   - Electronic: kick, bass, clap, lead centre; hats, percussion, arps, pads wide; sub mono.

## EQ

10. Cut before boosting; boosts under 6 dB, one per instrument, wide. Find a problem with a narrow boost sweep, then cut 2-5 dB there.
11. High-pass everything without useful lows (seeds in the table); mud lives at 100-300 Hz in busy tracks and is the commonest fault.
12. Complementary EQ: boost the featured part 2-3 dB at a frequency and cut the competitor there. Spread presence peaks so no two parts share one.
13. Air shelf (+2-3 dB at 10-12 kHz) only where the source has content there.

| Source | High-pass | Cut | Boost |
|---|---|---|---|
| Kick | 30-40 | 200-500 (-3 to -6) | 50-100 body; 2-6 k click |
| Snare | 80-100 | 400-800 box | 100-250 body; 3-6 k crack |
| Hats, cymbals | 300-500 | 3-6 k if shrill | 8-12 k sheen |
| Bass | 30-40 | 100-300 if boomy | 700-1 k definition; 1.5-3 k snap |
| Piano, keys | 40-80 (100+ when comping under a bass) | 200-400 | 2-4 k; 8-10 k |
| Guitar | 80-120 | 200-400 box | 1-5 k presence; low-pass 8-10 k electric |
| Strings | 40-100 | 250-500 in dense passages | 2-4 k; 8-12 k |
| Brass, sax | 80-150 | 700-1.2 k honk | 2-4 k edge |
| Pads | 100-200 | 300-500 | 5-10 k |

## Compression

14. Decide the job first (level, sustain, transient), then set the controls. Attack 10-50 ms keeps punch; 0.5-5 ms softens. Release shorter than one beat (60000/BPM ms) so it recovers between hits.
15. Below 150 Hz never use attack under 3 ms with release under 80 ms (it distorts the waveform).
16. Two light stages beat one heavy one.

| Source | Ratio | Attack | Release | Reduction |
|---|---|---|---|---|
| Bass | 4:1-8:1 | 10-30 ms | 100-300 ms, tempo-timed | 3-6 dB |
| Kick / snare | 2:1-4:1 | 10-30 ms | to the next hit | 2-6 dB |
| Drum bus | 2:1-4:1 | 10-30 ms | 100-200 ms | 2-4 dB |
| Piano, acoustic guitar | 2:1-3:1 | 20-40 ms | 200-400 ms | 2-4 dB |
| Jazz acoustic, strings | none or <=2:1 | 30+ ms | 300+ ms | <2 dB |
| Mix bus (glue) | 1.5:1-2:1 | 20-30 ms | 100-200 ms | 1-3 dB |

`render_report.json` lists each track's peak and gain reduction; more than 6 dB on an acoustic part means its velocities are uneven, so fix the notes before the compressor.

## Reverb and depth

17. One shared space per piece (the engine's single reverb bus) unless the genre wants a special effect; pick it by tempo and style: up-tempo under 1 s, ballads 1.5-2.5 s, chamber and jazz 1.0-1.5 s, symphonic about 1.5-2.2 s, ambient 3 s and up.
18. The tail should die by the next strong beat at tempo; check snare or comping clarity.
19. Pre-delay 10-20 ms natural, 20-60 ms on drums for punch, 45-120 ms to keep a lead forward.
20. Depth = dry/wet and brightness: forward is drier and brighter, back is wetter and darker. Sends: bass 0-0.08, drums 0.08-0.15, comping 0.15-0.25, lead 0.15-0.25, pads 0.25-0.4, orchestral back rows 0.3-0.45.
21. The reverb return is band-limited (220 Hz-9 kHz) in the engine so it never muddies the lows.

## Loudness and mastering

22. Master chain (the engine does it in this order): glue compression, optional tonal EQ, loudness gain, 4x-oversampled lookahead limiter to the true-peak ceiling.
23. Limiter gain reduction of 1-3 dB for dynamic genres, 4-6 dB for loud ones; beyond 6 dB side effects dominate, so lower the target instead.
24. True peak at or below -1 dBTP for streaming delivery.

| Genre | Integrated LUFS (`target_lufs`) | Crest (dB) | LRA (LU) |
|---|---|---|---|
| Classical, orchestral | -23 to -18 | 16-22 | 8-20 |
| Jazz (acoustic) | -18 to -15 | 14-18 | 6-12 |
| Folk, singer-songwriter | -17 to -14 | 12-15 | 5-9 |
| Pop | -14 to -9 | 8-11 | 3-7 |
| Rock | -12 to -9 | 7-10 | 3-6 |
| EDM, hip-hop | -11 to -8 streaming | 5-8 | 2-5 |
| Lo-fi, ambient | -18 to -14 | 12-18 | 4-10 |

## Reading `mc.py measure`

| Flag | Likely cause | Fix |
|---|---|---|
| sub band high | bass too loud or too low; kick too long | lower bass `gain_db`; high-pass 40 Hz; shorter kick |
| low band high (60-250) | piano left hand, comping, bass and kick in one zone | high-pass comping at 110-150 Hz; voice comping higher |
| lowmid high (250-500) | dense mid voicings, mud | thin voicings; peak cut -2 dB at 300-400 Hz on keys/pads |
| presence high (2-5 k) | bright leads, cymbals, harsh synths | lower lead velocity range; cut 3-4 kHz -2 dB |
| air very low | dull mix | high-shelf +1.5 dB at 9-10 kHz on master |
| brilliance low (5-10 k) in acoustic chamber music | piano and strings put little above 5 kHz | presence peak +2 dB at 3-4 kHz on the strings, high-shelf +1.5 dB at 6-7 kHz on the mix; a classical mix may sit 2-3 dB under the window on purpose |
| stereo correlation < 0.2 | anti-phase width | narrow pads, pull hard pans in |
| internal dropout | a gap in the arrangement | intended? if not, fill it |
| loudness off target | limiter could not reach it | lower the target or reduce peaks (drum velocities) |

Measurements catch faults; they do not judge music. Listen to (or have a listener model judge) the render before calling it done.
