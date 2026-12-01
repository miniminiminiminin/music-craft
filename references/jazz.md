# Jazz

Load for any jazz piece. Subgenre cards are at the end; the cross-jazz craft comes first because it applies to all of them.

## Feel

| Tempo (BPM) | Engine `swing` | Feel |
|---|---|---|
| below 80 (ballad) | 0.66-0.70, or 12/8 triplets written out | lazy triplet; brushes; long notes |
| 80-130 | 0.64-0.67 | full triplet lilt |
| 130-200 | 0.60-0.64 | medium-up; accents carry more than the delay |
| 200-260 | 0.56-0.60 | lighter; never a full 2:1 above 260 |
| 260+ | 0.52-0.55 | near straight; swing lives in accents and legato |

- The beat lives in the walking bass and the ride; everyone else is free to displace accents against that steady four.
- Lay soloists back: lead `feel_ms` +10 to +25 at medium tempo, bass 0 to -5 (on top of the beat), ride 0 to -3. Piano comping +5 to +15. Faster tempo, smaller offsets.
- Swung eighth lines accent the off-beats and ghost some on-beats (velocity 10-20 lower), and slur into the off-beat. Equal velocities make a swung line sound like a straight one late.
- Bossa, Latin, jazz-funk and ECM-style modal pieces are straight (`swing` 0.5); see the cards.

## Harmony

- The ii-V-I is the grammar; write progressions as ii-V segments and their substitutes.
- Plain symbols are played with colour tones: maj7 with 9 (and 6 or #11 instead of the root's fourth), m7 with 9 and 11, dominants with 9 and 13 unaltered, or b9/#9/b13 when they resolve to minor or when tension is wanted. Half-diminished takes 9 or 11.
- Avoid notes: the fourth over a major chord, the key's leading tone held over ii (it blurs the ii into V), the tonic held over V. Pass through them; do not land on them.
- Tritone substitution on dominants often, on pre-dominants sometimes, on the tonic almost never; it keeps the guide tones and turns the bass chromatic.
- Turnarounds in the last two bars of a chorus: I-vi-ii-V, iii-VI-ii-V, I-bIII7-bVI7-bII7, or ii-bII7-I. Pick one per chorus and vary it on the last.
- Secondary dominants and related ii-Vs before any target chord; a backdoor ii-V (iv-bVII7-I) for a softer arrival.
- Modal pieces: one scale per 8 or 16 bars over a pedal, quartal or sus voicings, a bridge shifted up a half step.

## Rhythm section

### Walking bass (one note per beat)
1. Beat 1 of each chord: root, or the third for a smoother line (root on the first bar of a section and at cadences).
2. Beat 4 (or the beat before any chord change): an approach into the next root, a half step above or below, or the fifth of the next chord.
3. Beats 2-3: chord tones and scale steps that connect; change direction every bar or two.
4. Two chords per bar: root on 1 and 3, approach on 2 and 4.
5. Range 28-55 (E1-G3); climb toward the top in the last chorus or a solo's peak, drop low for the head out.
6. Every 2-4 bars one decoration: a skip (a swung eighth triplet pickup into a beat, velocity -25), a repeated note, or a dead note. A walk with no decoration sounds programmed.
7. Velocity 80-95 with beat 1 strongest; length about 0.9 of the beat (legato, a hair of air).
8. In the head of a ballad or a first A, play half notes ("two feel") and walk from the bridge or the solos on; the change to four is a lift the listener feels.

### Ride, hats, kick, snare (jazz kit)
- Ride: quarters with the skip on the off-beat of 2 and 4 (written at x.5, the engine swings it): beats 1-3 velocity 70-85, beats 2-4 75-90, skips 50-65. Vary every 4-8 bars: drop a skip, add one on beat 1 or 3, play a bell (53) at a peak.
- Hi-hat foot (44) on 2 and 4, velocity 60-75, all the way through.
- Kick feathered on all four at velocity 25-40 in older styles, or silent with bombs (velocity 85-100) on off-beats under horn accents in bebop and later.
- Snare comping: 2-5 notes per bar on off-beats, velocity 35-70, with a few ghosts at 20-30; answer the soloist's phrase ends, never fill every gap.
- Fills: one beat to one bar, at the end of 4- or 8-bar phrases and into a new chorus. A crash (49) or a ride-bell accent on the downbeat of a new section, not on every phrase.
- Dynamics follow the soloist: softer under the start of each solo, building through it.

### Comping (piano, guitar, vibes)
- Short chords (an eighth to a dotted quarter) on off-beats and beats 2 and 4; the Charleston (beat 1 long, the off-beat of 2 short) and anticipations of the next chord on the off-beat of 4.
- Leave space: comp roughly 40-60% of the bars under a solo; drop out for a bar when the soloist starts; never repeat one rhythm more than two bars running.
- Voicings in the middle (50-72). Rootless A/B voicings for piano with the bass on roots; shells for guitar; quartal stacks for modal tunes; drop-2 for a brighter guitar or vibes sound.
- Voice-lead every change (`voice(..., prev=...)`); the top note of the voicing forms a quiet line.
- Velocity 55-72, below the soloist by 15-25. Behind a horn the piano right hand stays under the horn's register.

## The lead line

- Head melody: singable, with rests; phrases begin on and off the beat in turn and cross bar lines; land chord tones (3rd and 7th above all) on beats 1 and 3 and on chord changes.
- Guide-tone line: connect the 3rds and 7ths through the changes by the nearest step (the 7th of ii falls to the 3rd of V, which holds or falls to the 7th of I). Use it as the skeleton of both head and solo.
- Bebop lines: running eighths, chord tones on the beat, passing tones off the beat, the bebop dominant scale (Mixolydian plus the natural 7th) so chord tones keep landing on beats; enclosures (a half step above and below, then the target); an arpeggio from the 3rd up to the 9th; end phrases on an off-beat, often a long note or a rest.
- Blues inflection: the b3 and b5 over dominant chords, the b3 bent up toward the 3rd (`bend` -50 to -100 cents rising to 0), call and response with the rhythm section.
- Solo shape: start sparse, low and simple (motif statements), develop the motif (sequence, rhythmic displacement), add density and register over the chorus, peak about two-thirds through the last solo chorus, release into the next soloist or the head.
- A synthesized horn (grade C) exposes itself on long held notes. Give the lead to vibes, electric piano, piano, guitar or organ for a synth-only render, or keep horn lines short and active.

## Form and arrangement

- Head, solos (whole choruses only), optional trading fours with the drums, head out, ending.
- Intro: four or eight bars of the rhythm section on the last A's changes or a vamp (I-vi-ii-V or a pedal), or the piano alone in rubato for ballads.
- Endings: tag the last two or four bars three times (the third with a ritardando), a vamp fade, a held chord with a final ride bell or a short piano button, or the ballad's held 6/9 chord.
- Second head: the same tune with a new texture (piano doubles the melody an octave down, the bass walks where it played two, a harmonized line in two voices).
- Bass solo: piano comps sparsely, drums on brushes or hats only, everyone quieter by 10-15 velocity.
- Trading fours: soloist four bars, drums four bars (a real solo, not a fill), keep the ride pattern out of the drum fours. Build a synthesized drum four from snare and kick phrases with ghost notes inside triplets, hat foot on 2 and 4, one or two tom notes at most; a run of toms or ride bells is where a drum model sounds most artificial. Land the band's first beat after it.

## Writing for the engine

- Triplets: write them at x+1/3 and x+2/3; the renderer leaves triplet positions alone and swings only the eighth grid. A note with `{"straight": true}` ignores swing entirely.
- Vibes: note length is the damper pedal. Swung eighth lines played at their written length sound like a dry marimba; let the notes of one chord ring into each other (length to the chord change) and stop them at the change. Ballad notes ring their full value.
- Put the ride on its own drum track (same `drums` instrument) so it gets its own level and EQ: a low-pass near 9-10 kHz or a high shelf cut keeps its wash behind the lead; raising a ride that shares the kit's track raises the brushes or snare with it.
- Comping under a lead: keep the voicing ceiling below the lead's lowest note in that phrase; in a tight window `voice()` thins rootless -> shell -> guide tones on its own.

## Subgenre cards

**Early / New Orleans (90-180).** Two-beat bass (root-fifth on 1 and 3), banjo or guitar strumming all four, light swing (0.58-0.60). Triads, sixths, dominant chains (III7-VI7-II7-V7). Blues, AABA, multi-strain forms. Trumpet lead, clarinet weaving above, trombone tailgate counterline. Stop-time breaks, collective final choruses. Avoid: walking four, ride patterns, extended voicings.

**Swing big band (60-260).** Four to the bar in bass and guitar. Sixth and major-seventh tonics, dominant ninths, diminished passing chords. Saxes (2 alto, 2 tenor, bari) and brass (4 tpt, 4 tbn) as two choirs in call and response; sax soli in close five-part harmony with the lead doubled an octave down; backgrounds behind soloists out of the soloist's register; a shout chorus with all choirs on the riff at the end. Piano comps sparsely. Avoid: all choirs on the same rhythm all the time, constant tutti.

**Small-group swing (120-220).** Ride and hats on 2 and 4, walking bass, Charleston comping, melodic riff-based solos. Avoid: backbeat snare, dense polyrhythm.

**Bebop (140-320, ballads 50-70).** Ride carries the time, kick only for bombs, bass walks every beat, piano feeds short irregular chords. Rhythm changes and standards re-harmonised with ii-V chains, tritone subs, altered dominants. Unison heads of running eighths starting off the beat. Avoid: kick on every beat, phrases always starting on 1, tonic-pedal vamps.

**Cool (70-140).** Relaxed swing, softer, brushes, lower and rounder ensemble, pastel voicings, counterpoint between voices, through-composed interludes. Avoid: shouting brass, hard backbeat.

**Hard bop / soul jazz (100-200; shuffles 90-130).** Heavier 2 and 4, blues and gospel harmony (IV-I, I7-IV7, minor blues), two horns a third or fourth apart, organ trio with the bass in the organ's left hand. Avoid: pastel counterpoint, metronomic hats.

**Modal (60-160).** Long static sections, quartal piano, bass pedals and figures, interactive drums, pentatonic sequences, planing. Avoid: ii-V every two beats, authentic cadences everywhere.

**Bossa nova (110-150, straight).** Guitar or piano pattern with a bass on 1 and the off-beat of 2 (root-fifth), side stick on a clave-like pattern, light hats or brushes. Major sevenths, minor-major sevenths, b9 dominants, chromatic descending ii-Vs, a third or semitone move in the bridge. Intimate mix, no crashes. Avoid: swing, backbeat, walking.

**Afro-Cuban (100-200, straight).** Clave (2-3 or 3-2) governs every part: piano montuno in octaves, bass tumbao avoiding the downbeat (off-beat of 2 and beat 4), conga, cascara. Two- to four-chord vamps, horn mambo riffs. Avoid: swing, a bass that states beat 1, riffs against the clave.

**Ballad (45-80).** Triplet pulse or even eighths, brushes, bass in long notes walking on the turnaround, piano arpeggios or a rubato intro, chromatic ii-V chains, a closing 6/9 or maj9 chord held with a fermata (a slower tempo point in the last bars). Avoid: driving eighths, loud cymbals.

## Before rendering a jazz score

1. Tempo and swing agree with the table; straight subgenres set `swing` 0.5.
2. The bass hits a chord tone on every chord's first beat and approaches every change.
3. The ride never stops for more than a fill; hat foot on 2 and 4 throughout swing sections.
4. Comping leaves bars empty and never doubles the lead's register.
5. The lead lands guide tones on the changes; `mc.py check` shows no held avoid notes or semitone clashes against the comping.
6. Each chorus differs from the last in at least two of: bass feel, comping density, drum pattern, lead register, dynamics. The energy arc in `mc.py check` rises toward the last solo and falls for the head out.
