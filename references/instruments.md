# Virtual instruments: choosing, tuning and building them

Load when choosing instruments for a synthesized render, when an instrument sounds fake, or when building a new instrument in `scripts/musiccraft/instruments.py`.

## Choosing for a synthesized render

`mc.py instruments` prints each instrument's realism grade.

- **A** (the physics is simple enough to model): epiano, upright_bass, electric_bass, vibes, marimba, glockenspiel, celesta, organ, harp, guitar_nylon, synths (pad, synth_lead, synth_bass, sub_808, pluck, bell_fm). These can carry a final render alone.
- **B** (good inside a mix): piano, violin, drums, strings (section), strings_pizz, guitar_jazz, brass_section, timpani, tubular_bells. Keep them in supporting roles or under other parts; a drum kit keeps time well under a band, and an exposed drum solo is where it sounds synthetic. The violin can lead a duo or chamber piece (slurs, double stops, vibrato are modelled); a blind listener still hears it as synthetic in long exposed notes.
- **C** (sketch): solo winds, solo brass, saxophones, viola and cello (the violin model, not yet proven by listening at their pitch), double bass, choir. Their identity lives in breath, embouchure and bow transitions that this engine does not model.

Rules that follow from the grades:
1. Give the exposed lead of a synthesized render to an A instrument (vibes, epiano, guitar, organ, synth lead). A ballad melody on `sax_tenor` will sound like a synth; on vibes it sounds like vibes.
2. Use C instruments for short stabs, unison doublings under an A lead, or section pads hidden in the mix, or write them fully and deliver the MIDI/DAWproject for a sampled library.
3. When the brief names a C instrument as the star (a sax quartet, a string quartet), tell the user plainly: the synth render is a sketch; the MIDI and DAWproject are the deliverable.

## Instrument parameters (`params` on a track, or per note in `extra`)

| Instrument | Parameters |
|---|---|
| drums | `kit`: `jazz`, `brushes` (snare 38 becomes a brush slap; key 40 is a sustained sweep as long as the note), `acoustic`, `analog` (deep, boomy), `analog_punch` (short, hard); `width` 0-1.5 |
| vibes | `motor` depth 0-0.6 (0 = motor off), `motor_hz` 3.5-7, `release` damper seconds |
| organ | `drawbars` nine digits (16' 5⅓' 8' 4' 2⅔' 2' 1⅗' 1⅓' 1'), e.g. `888000000` jazz, `838000000` gospel, `008000000` flute; `percussion` true/false. Add track `fx: ["rotary_slow"]` |
| epiano | `release` |
| upright_bass, electric_bass | `bright` 0.2-0.6 |
| strings, choir, pad | `voices`, `vibrato` (cents); choir `vowel` a/o/u; pad `attack`, `release`, `detune` |
| violin, viola, cello | `vibrato` cents (default 18-20; 0 for a straight tone); per note `slur`, `vel_to` |
| solo winds, brass | `vibrato` cents (0 for a straight tone) |
| synth_lead, synth_bass | `q` filter resonance, `vibrato`; synth_bass `decay` filter envelope seconds |
| any pitched note | `bend` in cents (negative scoops up into the note) |

## How each model works (and what gives it away)

**Plucked strings (bass, guitars, harp, pizzicato).** A recirculating delay one period long with a three-tap damping filter and fractional tuning folded into the taps; excitation is a short half-sine pulse plus some noise through a velocity-dependent lowpass (cutoff about f0 x (3 + 25 v^1.5)), then a pick-position comb. The decay gain per period is 10^(-3/(T60 f0)). Body resonances follow the string (upright bass: 100, 210, 450 and a broad 800 Hz). Fakes give themselves away by white-noise excitation (an 80s "ping"), equal brightness at all velocities, and no damping ramp at note-off (a click).

**Additive piano.** Partials at n f0 sqrt(1 + B n^2) with B rising from about 1e-4 at C3 to 1.5e-3 at C6 and 1.5e-2 at the top; stretch tuning (about -18 cents at the bottom, +30 at the top); strike-position notches at multiples of 8; a felt-hammer spectral cutoff that rises with the square of velocity (soft playing is dark, only fortissimo is bright; a cutoff that is bright at mezzo-forte sounds like a harpsichord); two-stage decay per partial (fast prompt sound, slow aftersound) with higher partials dying faster; two detuned strings per partial for beating; a soundboard response built as dense decaying noise whose decay shortens with frequency band by band (lows ring, highs die within tens of milliseconds), its few strongest low modes on top, one response per microphone; hammer thump that grows at forte and a bass knock; dampers below MIDI 89. The sustain pedal (`pedal`) holds the dampers off and adds a faint wash of the undamped strings. It stays grade B because key-specific sympathetic resonance and the una corda are not modelled.

**Tine electric piano.** Two phase-modulation pairs: body (1:1, index rising with velocity, decaying to about a third) and tine (1:14, index decaying in about 40 ms); a quiet second harmonic for wood; key scaling so low keys are richer; soft saturation for bark; high-pass 80 Hz, low-pass 8 kHz.

**Mallets.** Exponentially decaying modes: vibes and marimba at about 1 : 4 : 10 with slight random detuning per note, glockenspiel as a free bar 1 : 2.76 : 5.40 : 8.93. Vibes T60 about 8 s at F3 halving each octave; marimba about 1.5 s low to 0.4 s high, plus a wooden knock. The vibes motor is one global LFO sampled by every note (per-note restarts sound gated).

**Organ.** Nine drawbar sines at 3 dB per step, key click, optional percussion; the rotary effect splits at 800 Hz, rotates the horn with doppler and amplitude modulation and the drum with a throb, left and right in opposite phase.

**Solo bowed strings (violin, viola, cello).** Helmholtz motion as additive harmonics falling about 1/k, notched by the bow position (about 1/8-1/12 of the string), rolled off above a cutoff that rises with bow force (velocity); high harmonics bloom late and die early. Pulse-synchronous bow noise at each slip, a scratch at a fresh bow stroke, onset pitch wobble, slow pitch and pressure wander, delayed vibrato. The body is about 95 fixed resonant modes (the low signature modes, a dip in the nasal region, a bridge hill near 2.6 kHz on the violin), one response per microphone for width. Vibrato sweeping the harmonics across these peaks is what makes the tone move. `slur` removes the attack and glides from the previous pitch; `vel_to` shapes a hairpin inside the note; a note followed at once by another does not ring on. What still gives it away: no bow changes inside very long notes, no sul ponticello or col legno, string crossings are not modelled.

`"params": {"model": "physical"}` swaps the violin's source for a simulated string: two delay lines (bow to bridge, bow to nut) with a lossy bridge, driven through stick-slip friction whose grip falls as the slipping speed rises. Bow speed follows velocity, force stays inside the playable window, and a slurred group runs as one stroke with the finger moving, so the attack, the bow noise and the legato come from the motion itself. It needs numba; without it the signal model plays.

**Ensembles (strings, brass section, choir, pads) and solo winds.** Band-limited saw or pulse voices with random detune, independent delayed vibrato, a lowpass that opens with the envelope and with velocity (louder is brighter), formant peaks for the body, and breath or bow noise. Brass adds an upward scoop at the onset.

**Drums.** Kick: a sine whose pitch falls from f_start to f_end with a short beater click (jazz kick small and high-tuned, about 130 -> 62 Hz, tau 0.14 s). Snare: two membrane modes (ratio 1.72) with a pitch drop, plus band-passed wire noise with a two-stage decay; light hits are mostly wires. Hi-hat: six inharmonic square waves plus high noise, band-passed near 8.5 kHz; the foot chick adds a short 900 Hz body. Ride and crash: about 150 inharmonic plate modes (420 Hz-15.5 kHz, fixed per cymbal) with high modes blooming late and dying sooner, brighter tilt for harder hits, a stick ping cluster at 2.4-4.2 kHz and a short tick; tails sum. Toms: five circular-membrane modes (1, 1.59, 2.14, 2.30, 2.65) with a pitch drop and a stick click. Hits are cached per velocity layer and variant.

**Reverb.** Convolution with a synthetic stereo impulse: early reflections, then decorrelated noise decaying per band (lows longer, highs shorter), a 20 ms build-up, equal-energy normalisation. The send bus is band-limited to 220 Hz-9 kHz before the reverb.

## Building a new instrument

1. Write a function `(p, vel, dur, rng, prm) -> mono or (2, n) array` in `instruments.py` and decorate it: `@instrument("name", lo, hi, "grade", mono=False, family="...", gm=<GM program>)`. Return the whole note including its release tail; the renderer places and sums it.
2. Make velocity change brightness as well as level (filter cutoff, modulation index, mallet hardness). Level alone sounds like a fader.
3. Give every note small variation (random phases, tiny detune, a fresh noise seed) but keep the instrument's identity fixed (seed the body or cymbal with a constant).
4. Kill clicks: 0.5-1 ms fade-in, release ramps instead of cuts, a DC blocker after plucked or saturated models; partials above 0.45 x sample rate are dropped; band-limited oscillators only.
5. Prove it before using it: render `examples/tour.py <name>`, check tuning (FFT peak within 1 cent of the target across the range), peak level 0.1-1.0 at velocity 100, no clicks at note-off, then listen (or ask a listener model) in context, not soloed.
6. Grade it honestly in the decorator; the grade is what keeps a future composer from giving a sketch instrument the solo.
