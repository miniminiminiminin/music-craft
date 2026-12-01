<p align="center"><img src="assets/mascot.png" width="220" alt="music-craft mascot"></p>

# music-craft

**English** · [한국어](README.ko.md) · [简体中文](README.zh-CN.md)

An agent skill that writes music from nothing: it composes a score, plays it on its own sample-free virtual instruments, mixes and masters it, and hands the result to your DAW. Every sound is computed at render time. There are no samples, loops or recordings inside.

- **Composition craft**: phrase and form design, harmony and voice leading, melody shaping, tension and climax planning, with checks an agent runs on its own score.
- **Arranging and orchestration**: ranges and best registers for 28 instruments, balance, doubling, voicing, accompaniment under a solo, tutti and climax.
- **Genres**: deep jazz craft (feel by tempo, walking bass, ride and comping, guide-tone lines, bebop vocabulary, subgenre cards) plus cards for blues, rock, soul, funk, house, techno, drum & bass, hip-hop, K-pop, reggae, Afro-pop, Baroque, Classical, Romantic, film, lo-fi and ambient.
- **Sample-free virtual instruments**: 39 physical-model, FM, additive and subtractive instruments (electric piano, upright bass, vibes, piano with sustain pedal, organ with rotary speaker, jazz kit with brushes, two analog drum-machine kits, solo violin, viola and cello, strings, brass, synths and more), each graded for realism.
- **Mix and master by code**: per-track EQ, compression and reverb sends, a synthetic-impulse reverb, glue compression, a true-peak limiter, and BS.1770 loudness measurement.
- **DAW handoff**: Standard MIDI files and `.dawproject` files in the open DAWproject format, importable by any DAW that supports it.

## Install

Copy this folder into your agent's skills directory (in Claude Code: `~/.claude/skills/music-craft/`). Requires Python 3.10+ with numpy and scipy; numba is optional and speeds up the physical violin (`"params": {"model": "physical"}`), which falls back to the signal model without it:

```
pip install numpy scipy
python tests/test_engine.py
```

## Use

Ask the agent for music in plain words, in any language:

- "A four-minute medium-swing jazz quartet tune in F with a vibes lead."
- "A violin sonata movement in the heroic Classical style, about seven minutes."
- "Arrange this melody for string quartet." · "My mix sounds muddy."

The agent follows `SKILL.md`: it plans the form and the climax, writes the score, runs the checks, renders, measures and fixes what the measurements flag. To work by hand:

```
python scripts/mc.py instruments
python scripts/mc.py build path/to/score.json --stems
```

The score format and every command are documented in `references/score-format.md`.

## License

Free for noncommercial use under the [PolyForm Strict License 1.0.0](LICENSE): use it, but do not change or redistribute it. Commercial work (a release, a client, a monetized channel) needs a separate license; see [COMMERCIAL.md](COMMERCIAL.md). The licensor claims no copyright in the music the software renders for you. Provenance: [NOTICE.md](NOTICE.md).
