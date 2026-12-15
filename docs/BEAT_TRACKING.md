# NeuralBeat Causal Tempo, Phase & Downbeat Tracking

> Note: *NeuralBeat* is an architectural module name, not a heavy neural network — all tracking executes causally on CPU in ~1.1 ms/hop with zero external libraries.

## Algorithm (`_estimate_tempo_from_onsets` + PLL)
1. **6-Second Causal Onset Buffer:** Stores rectifed SuperFlux onset strength without ever needing full-file lookahead.
2. **Autocorrelation Comb (`60..190 BPM`):** Evaluates fundamental (`r1`) plus octave reinforcement (`0.45 * r2`) across candidate lags weighted by a gentle 120 BPM resonance prior.
3. **Confidence Score (`bpm_confidence` in `0.0..1.0`):** Ratio between the winning autocorrelation peak and the mean lag response.
   - When `bpm_confidence < 0.25` during live audio without an imminent beat/onset, `LumenRender` smoothly switches rhythmic flash effects to energy-driven `ambient_flow` rather than blinking randomly.
4. **Phase-Locked Loop (PLL) & 4/4 Bar Counter:** Advances continuous `beat_phase` in `[0, 1)`, nudges toward `0.0` on strong causal onsets (`> 0.22`), enforces a minimum `220 ms` refractory period, and maintains `beat_in_bar` (`0..3`) and `downbeat`.
