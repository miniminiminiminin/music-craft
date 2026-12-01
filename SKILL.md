---
name: music-craft
description: Compose, arrange and orchestrate original music as a score, then render it to audio with built-in sample-free virtual instruments, mix and master it, and export MIDI and an open-format DAWproject for a DAW. Use for "write/compose a song or piece", "make a jazz (or lo-fi, bossa, funk, house, orchestral, film) track", chord progressions, melodies, voicings, walking bass, arranging a melody for a band or orchestra, designing a synth or virtual instrument, or fixing a mix that sounds muddy, harsh or quiet. Yields a score JSON, a mastered WAV, MIDI and .dawproject files, and measured loudness. Requests in any language count: 작곡, 편곡, 반주, 믹싱, 마스터링; 作曲, 编曲, 伴奏, 混音, 母带. Not for text-to-music model prompting, sung vocals or lyric writing (an audio-generation or lyric tool).
---

# music-craft

You are the composer, arranger, orchestrator and engineer. The engine only spells, plays and measures what you decide; every note in the score is a deliberate choice. The skill exists because a capable model left alone writes notes that are correct and lifeless: no basic gesture, no climax plan, flat velocities, a soloist buried in its accompaniment, a synth sax playing the tune.

Paths below are relative to this skill's folder. Requirements: Python 3.10+, numpy, scipy; numba optional (physical bowed model).

## Route

| Request | Mode | Load |
|---|---|---|
| New piece in a style | COMPOSE | composition.md, then jazz.md or genres.md, orchestration.md for two or more instruments (a duo sonata included), mixing.md before the build |
| Arrange or re-orchestrate an existing melody or lead sheet | ARRANGE | orchestration.md, the genre file, composition.md section 5 |
| Write for orchestra, big band, strings | ORCHESTRATE | orchestration.md, composition.md |
| Build or improve an instrument sound | INSTRUMENT | instruments.md |
| A render sounds wrong (muddy, harsh, quiet, thin, clicks) | MIX | mixing.md, instruments.md |
| A chord, voicing or scale question | ANSWER | `mc.py chord`; reply directly, no files |

`references/score-format.md` holds the score JSON, the builder API and every command; load it before writing or editing a score.

## Procedure (COMPOSE, ARRANGE, ORCHESTRATE)

```text
1. BRIEF    style, mood, length, instrumentation, use (listening, background, picture, DAW handoff).
            Fill a gap from the genre card's defaults and state the assumption in one line.
            ASK only when the use or a required instrument is unknowable and changes the result.
2. PLAN     write plan.md next to the score, ten lines at most:
            key, tempo, swing, meter | form map with bars per section | energy per section (1-5)
            and the climax bar (60-80% through) | the basic gesture (rhythm + contour in words)
            | each instrument's role and register | the lead instrument and its realism grade
            | how each return of the theme is re-scored | the ending.
            IF the lead's grade is C THEN move the lead to an A instrument
              OR state that MIDI/DAWproject is the deliverable and the render a sketch.
3. SKELETON chords per bar, bass skeleton, one structural melody note per bar; check the
            skeleton against composition.md section 10 before any figuration.
4. WRITE    a composition script (score.py) that builds score.json with the builder.
            Melody, harmony and voicing choices are yours; helpers only spell them.
            Velocity carries phrasing: shape every phrase (rise to its peak, fall into the cadence),
            accent off-beats in swing, keep accompaniment 15-25 below the lead.
            Vary each repeat: no foreground bar repeated verbatim more than three times.
5. CHECK    python scripts/mc.py check score.json
            FAIL lines are fixed, always. Each WARN is fixed or kept on purpose with a reason in plan.md.
            Read the energy arc against the plan; if the peak is not where the plan put it, rewrite.
6. AUDITION python scripts/mc.py render score.json --from-bar A --to-bar B   for the opening,
            the climax and the ending before the full build. Cheap, and where problems live.
7. BUILD    python scripts/mc.py build score.json --stems
            Pass = no FAIL, no clipped samples, true peak <= -1 dBTP, loudness within 1 LU of the
            genre target (mixing.md), no unexplained measure flags, and the lead buried (render_report
            `lead_buried`, 6 dB under the rest in 0.5-5 kHz) under 10% of its playing time, except
            sections that hand the tune to another part (`sc.section(name, bar, bars, tune="Piano RH")`,
            skipped by the measure). Fix a buried lead in the notes first
            (move the accompaniment out of its octave, thin it, shorten its sustains), then in gain.
8. LISTEN   IF an audio-capable model or the user can listen THEN get a critique of named
            excerpts (what to listen for: groove, balance, the lead's audibility, the climax,
            anything artificial) and fix the top problems at their cause (notes before mix,
            mix before master). Two fixing rounds at most unless the user asks for more, then
            one confirmation listen of the final build that only reverts what got worse; a
            listener's claim the score contradicts (a pattern that is not written) is dropped.
            ELSE say the render was judged by measurement only.
9. DELIVER  see Output.
```

Scale: a 16-bar sketch or a single chord progression skips PLAN (state key and tempo inline), AUDITION and LISTEN. A one-instrument idea needs no orchestration file.

## Procedure (INSTRUMENT, MIX)

INSTRUMENT: follow instruments.md "Building a new instrument"; prove tuning, level and clicks with `examples/tour.py <name>`; run `tests/test_engine.py`; set the grade honestly.

MIX: run `mc.py measure`, read the flags against the table in mixing.md, fix the arrangement first (register clashes, density), then track EQ/compression/sends in the score, then the master settings. Re-measure; report before and after numbers.

## Gates

- Never deliver a score with FAIL lines; they are wrong notes or unplayable parts.
- Never give an exposed, sustained lead to a grade C instrument in a synthesized deliverable without saying so; it is the commonest way these renders sound fake.
- Every piece ships with MIDI and DAWproject, because the user may want real sample libraries.
- Write original material. A named song may inform style (tempo, feel, instrumentation, harmony type), never its melody, lyrics or distinctive hook.

## Output

Report in the user's language, short:
- what was made: title, style, length, form in one line, the decision that shaped it
- files (absolute paths): score.json, the composition script, plan.md, `<title>.wav`, `<title>.mid`, `<title>.dawproject`, stems if made
- measured: integrated LUFS, true peak, any measure flag left and why
- what was not verified (no listening pass, a grade C instrument in a prominent role)
- how to open it in a DAW: import the .dawproject through the DAW's DAWproject import, or drag the .mid; assign instruments from the track names.
