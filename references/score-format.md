# Score format, builder and commands

Load when writing or editing a score, or when a command fails.

## The score JSON

One file holds the whole piece. Every tool reads it; nothing else is the source of truth.

```json
{
  "title": "Harbor Lights", "tempo": 152, "meter": [4, 4], "key": "Eb",
  "swing": 0.64,
  "sections": [{"name": "Intro", "bar": 1, "bars": 4}, {"name": "A1", "bar": 5, "bars": 8}],
  "chords": [{"bar": 5, "beat": 1, "sym": "Ebmaj7"}, {"bar": 6, "beat": 1, "sym": "C7b9"}],
  "tracks": [
    {"name": "Bass", "instrument": "upright_bass", "role": "bass",
     "pan": 0.1, "gain_db": 0, "send": 0.06, "swing": true, "feel_ms": 0, "human_ms": 6,
     "params": {}, "eq": [["highpass", 38]], "comp": {"threshold_db": -20, "ratio": 3},
     "notes": [[16, 1, "Eb2", 92], [17, 1, 46, 80, {"bend": -30}]]}
  ],
  "mix": {"reverb": {"type": "club", "rt60": 1.2, "predelay_ms": 15},
          "target_lufs": -16, "true_peak_db": -1.0, "fade_out_s": 0,
          "master": {"glue": true, "eq": [["highshelf", 9000, 1.0]]}}
}
```

| Field | Meaning |
|---|---|
| `sections` | `{"name", "bar", "bars"}` plus optional `"tune": "<track>"`: in a duo, the partner who has the theme here, so the lead-buried measure skips this section (builder: `section("B", 17, 8, tune="piano")`) |
| `tempo` | BPM, or `[{"beat": 0, "bpm": 92}, {"beat": 128, "bpm": 88}]` (step changes; quarter-note beats) |
| `swing` | Where the off-beat eighth lands inside the beat. 0.5 straight, 0.58 light, 0.62-0.66 medium swing, 0.667 triplet, 0.70+ hard shuffle. A track sets `"swing": false` (straight) or its own number. Triplet positions (x+1/3, x+2/3) are never moved, so triplets are written as they sound |
| `notes` | `[beat, length, pitch, velocity, {extra}]`. On a one-voice track (violin, bass, a lead) a new note cuts the previous one, except notes starting within 40 ms of each other, which ring together (double stops, rolled chords). Beat 0 = bar 1 beat 1, counted in quarter notes, written on the straight grid (the renderer swings it). Pitch is MIDI (C4 = 60) or a name (`"Bb2"`). Velocity 1-127 |
| `extra` | Per note: `bend` (cents, a scoop or fall), `straight` (true: this note ignores swing), `slur` (true: bowed on from the previous note with no new attack; exported as a small overlap, which sampled libraries read as legato), `vel_to` (velocity at the note's end: a crescendo or diminuendo inside one long bowed note), any instrument parameter (`{"motor": 0}`) |
| `role` | `bass`, `drums`, `comp`, `lead`, `pad`: picks default EQ, compression, reverb send and humanization. `comp` high-passes at 110 Hz: a piano left hand that carries the bass keeps `role: "comp"` with its own `"eq": [["highpass", 30]]`. |
| `pedal` | Piano sustain pedal: `[[down_beat, up_beat], ...]` (builder: `pedal(down, up)`). Notes struck while it is down ring until it lifts, the undamped strings add a soft wash, and MIDI export writes CC64. Change it with each harmony; without it, write each note as long as it should ring |
| `feel_ms` | Constant timing offset for the whole track: negative pushes, positive lays back |
| `human_ms`, `human_vel` | Seeded timing and velocity scatter. 0 = machine time |
| `params` | Instrument parameters, e.g. `{"kit": "jazz"}` for drums, `{"drawbars": "888000000"}` for organ, `{"motor": 0.2}` for vibes, `{"voices": 6}` for ensembles, `{"model": "physical"}` for a violin played by a simulated bow on a simulated string (a slurred group is one bow stroke; needs numba, else the signal model plays) |
| `fx` | Track effects in order: `rotary_slow`, `rotary_fast`, `chorus`, `tremolo_pan`, `saturate:3` |
| `eq` | Bands: `["highpass", hz]`, `["lowpass", hz]`, `["peak", hz, gain_db, q]`, `["lowshelf"/"highshelf", hz, gain_db]` |
| `comp` | `threshold_db`, `ratio`, `attack_ms`, `release_ms`, `knee_db`, `makeup_db` |
| `mix.reverb` | `room` 0.9 s, `studio` 0.6, `club` 1.3, `plate` 1.8, `hall` 2.3, `church` 4.0; or an object with `type`, `rt60`, `predelay_ms` |

Drums use the General MIDI map: 36 kick, 38 snare, 37 side stick, 42 closed hat, 44 hat foot, 46 open hat, 51 ride, 53 ride bell, 49 crash, 41-50 toms, 39 clap, 54 tambourine, 56 cowbell, 69/70 shaker, 75 claves, 76 woodblock, 40 brush sweep (lasts the note). Kits: `jazz`, `brushes`, `acoustic`, `analog`, `analog_punch`.

## Builder (for composition scripts)

Write the piece as a short Python script that produces the JSON, so patterns stay editable and every note stays deliberate. Keep the script next to the score.

```python
import sys; sys.path.insert(0, "<skill>/scripts")
from musiccraft.score import Score
from musiccraft.theory import voice, voice_progression, chord_scale, chord_role, midi

sc = Score("Harbor Lights", tempo=152, key="Eb", swing=0.64)
sc.section("A1", 5, 8)
sc.chord(5, 1, "Ebmaj7")
bass = sc.track("Bass", "upright_bass", role="bass", pan=0.1)
bass.add(sc.at(5, 1), 1, "Eb2", 92)              # bar 5, beat 1, one beat long
keys = sc.track("Piano", "piano", role="comp", pan=-0.2)
keys.chord(sc.at(5, 2.5), 0.5, voice("Ebmaj7", "rootless", None, 50, 72), 64)
sc.mix(target_lufs=-16, reverb={"type": "club", "rt60": 1.2})
sc.save("score.json")
```

Theory helpers spell decisions; they do not make them:

- `voice(sym, style, prev, low, high, top=None)`: styles `rootless` (A/B, adds 9 and 13 the way a pianist would), `shell` (1-3-7 / 1-7-3), `guide` (3-7), `drop2`, `close`, `quartal`, `spread`, `upper_structure`. With `prev` it picks the inversion that moves least. When nothing of the style fits `low`-`high` it thins to a shell, then to guide tones (`fallback=False` raises).
- `voice_progression(symbols, style, low, high)`: a voice-led chain.
- `chord_scale(sym)`: the default chord-scale pitch classes; `chord_role(sym)`: root, third, seventh, fifth, tensions as pitch classes.
- `parse_chord` accepts maj7, ^7, m7, -7, m7b5, ø, dim7, 7, 9, 13, 7b9, 7#9, 7#11, 7b13, 7alt, 7sus4, 6, m6, 69, mMaj7, maj7#11, add slash bass (`C7/E`).

## Commands

```
python <skill>/scripts/mc.py instruments                  # names, ranges, realism grade
python <skill>/scripts/mc.py chord "C7alt" --style rootless --low 50 --high 72
python <skill>/scripts/mc.py check score.json             # FAIL/WARN + energy arc
python <skill>/scripts/mc.py render score.json --from-bar 9 --to-bar 16   # audition a passage
python <skill>/scripts/mc.py build score.json --stems     # check, export, render, measure
python <skill>/scripts/mc.py measure out/song.wav --target -16
python <skill>/examples/tour.py vibes epiano --out tour   # hear instruments alone
python <skill>/tests/test_engine.py                       # engine self-test
```

`build` writes into `<score>_out/`: `<title>.wav` (48 kHz, 24-bit in 32-bit PCM), `<title>.mid` (type 1, GM programs, drums on channel 10), `<title>.dawproject` (the open DAWproject format, for any DAW that imports it), `render_report.json` (per-track peaks and gain reduction), `measure.json`, and `stem_*.wav` with `--stems`. Exports carry swing and each track's `feel_ms`, not humanization, so a host plays the intended groove on a clean grid.

`render --from-bar/--to-bar` keeps the tempo map of the passage (a ritardando plays as written). Check warnings name the bars they found.

Requirements: Python 3.10+, numpy, scipy. Nothing else; no samples, no plugins.

## When something fails

| Symptom | Cause and fix |
|---|---|
| `unknown chord quality` | Spell it with the table above (`m7b5`, not `min7-5`) |
| `no ... voicing fits (shell and guide tones tried too)` | The window is narrower than a guide-tone pair; widen `low`-`high` to at least a seventh |
| `FAIL ... outside range` | Transpose the passage by octave or give it to a neighbour instrument |
| Render is slow | Long sustains on `piano` with many partials; audition with `--from-bar/--to-bar` |
| Measure flags `sub band` high | Bass too loud or too low a register; lower `gain_db` or raise its high-pass |
