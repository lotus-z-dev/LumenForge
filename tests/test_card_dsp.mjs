import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import test from "node:test";
import {
  buildAnonymizedExportBlob,
  buildSetupWizardSteps,
  computeSpectrumFeatures,
  discoverLumenForgeEntities,
  getLocalizedStrings,
  hzToBin,
} from "../www/ai-music-lights-card.js";
import { LumenDspEngine } from "../www/lumen-dsp-core.js";

function makeSynthKick(bpm, sr = 44100, seconds = 8.0) {
  const n = Math.floor(sr * seconds);
  const period = 60.0 / bpm;
  const s = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const pos = (i / sr) % period;
    if (pos < 0.06) {
      const env = Math.exp(-pos * 45.0);
      const freq = 55.0 + 95.0 * Math.exp(-pos * 60.0);
      s[i] = 0.85 * env * Math.sin(2.0 * Math.PI * freq * pos);
    }
  }
  return s;
}

test("hzToBin adapts accurately across 44.1kHz, 48kHz, and 96kHz sample rates", () => {
  assert.equal(hzToBin(1000, 48000, 2048), 43);
  assert.equal(hzToBin(1000, 44100, 2048), 46);
  assert.equal(hzToBin(1000, 96000, 2048), 21);
});

test("computeSpectrumFeatures separates bass/high bands and computes multi-bin spectral flux", () => {
  const fftSize = 2048;
  const binCount = fftSize / 2;
  const sampleRate = 44100;
  const bins = new Uint8Array(binCount);
  const prev = new Float32Array(binCount);

  // Inject energy around 80 Hz
  const bassBin = hzToBin(80, sampleRate, fftSize);
  bins[bassBin] = 240;
  const f1 = computeSpectrumFeatures(bins, prev, sampleRate, fftSize);
  assert.ok(f1.bass > f1.high, "bass energy should exceed high energy for 80 Hz tone");
  assert.ok(f1.flux > 0, "multi-bin spectral flux should trigger on onset");

  // Repeated identical frame should yield zero half-wave flux
  const f2 = computeSpectrumFeatures(bins, prev, sampleRate, fftSize);
  assert.equal(f2.flux, 0);

  // Sudden high-frequency hi-hat around 4 kHz must still produce positive spectral flux
  bins.fill(0);
  bins[hzToBin(4000, sampleRate, fftSize)] = 220;
  const f3 = computeSpectrumFeatures(bins, prev, sampleRate, fftSize);
  assert.ok(f3.high > f3.bass);
  assert.ok(f3.flux > 0, "high-frequency transient must register in multi-bin spectral flux");
});

test("discoverLumenForgeEntities finds entities dynamically including sync_offset_number and honors overrides", () => {
  const states = {
    "switch.lumenforge_photosensitive_guard": { state: "off", attributes: {} },
    "switch.lumenforge_master": { state: "on", attributes: {} },
    "switch.lumenforge_live_show_mode": { state: "off", attributes: {} },
    "button.lumenforge_calibrate": { state: "unknown", attributes: {} },
    "select.lumenforge_effect": { state: "spatial_strobe", attributes: {} },
    "select.lumenforge_palette": { state: "aurora", attributes: {} },
    "select.lumenforge_spatial_mode": { state: "ordered", attributes: {} },
    "number.lumenforge_intensity": { state: "90", attributes: {} },
    "number.lumenforge_effect_contrast": { state: "105", attributes: {} },
    "number.lumenforge_speed": { state: "1.2", attributes: {} },
    "number.lumenforge_matter_budget": { state: "28", attributes: {} },
    "number.lumenforge_music_sync_offset": { state: "0", attributes: {} },
    "select.lumenforge_performance_profile": { state: "adaptive", attributes: {} },
    "sensor.lumenforge_status": {
      state: "idle",
      attributes: { ai_mode: "disabled", security_preempted: false },
    },
    "sensor.custom_music_status": {
      state: "idle",
      attributes: { ai_backend: "deterministic_local", security_preempted: false },
    },
  };
  const found = discoverLumenForgeEntities(states);
  assert.equal(found.contrast_number, "number.lumenforge_effect_contrast");
  assert.equal(found.master_switch, "switch.lumenforge_master");
  assert.equal(found.live_show_switch, "switch.lumenforge_live_show_mode");
  assert.equal(found.guard_switch, "switch.lumenforge_photosensitive_guard");
  assert.equal(found.calibrate_button, "button.lumenforge_calibrate");
  assert.equal(found.effect_select, "select.lumenforge_effect");
  assert.equal(found.palette_select, "select.lumenforge_palette");
  assert.equal(found.spatial_mode_select, "select.lumenforge_spatial_mode");
  assert.equal(found.intensity_number, "number.lumenforge_intensity");
  assert.equal(found.speed_number, "number.lumenforge_speed");
  assert.equal(found.budget_number, "number.lumenforge_matter_budget");
  assert.equal(found.sync_offset_number, "number.lumenforge_music_sync_offset");
  assert.equal(found.perf_profile_select, "select.lumenforge_performance_profile");
  assert.equal(found.status_sensor, "sensor.lumenforge_status");

  // Non-LumenForge entity override must be rejected (confused-deputy protection).
  const blocked = discoverLumenForgeEntities(states, { master_switch: "switch.my_override" });
  assert.equal(blocked.master_switch, "switch.lumenforge_master");
  const validOverride = discoverLumenForgeEntities(states, { master_switch: "switch.lumenforge_live_show_mode" });
  assert.equal(validOverride.master_switch, "switch.lumenforge_live_show_mode");
});

test("LumenStudio i18n, 11-step setup wizard, and anonymized export blob", () => {
  const en = getLocalizedStrings("en");
  const fr = getLocalizedStrings("fr");
  assert.equal(en.tab_simple, "Effects");
  assert.equal(en.tab_layout, "Order & Groups");
  assert.ok(en.sec_holidays.includes("Holidays"));
  assert.ok(en.sec_hypno.includes("Hypnosis"));
  assert.equal(fr.tab_simple, "Effets");
  assert.equal(fr.tab_layout, "Ordre & Groupes");
  assert.ok(fr.sec_holidays.includes("Fêtes"));
  assert.ok(fr.sec_hypno.includes("Hypnose"));
  assert.equal(fr.effect_contrast, "Contraste lumineux");
  assert.equal(fr.tab_advanced, "Avancé");
  assert.ok(fr.btn_save_layout.includes("Enregistrer"));

  const stepsEn = buildSetupWizardSteps("en", { lightCount: 8, audioSource: "tab", transportMode: "matter_native" });
  const stepsFr = buildSetupWizardSteps("fr", { lightCount: 8, audioSource: "linux", transportMode: "universal" });
  assert.equal(stepsEn.length, 11);
  assert.equal(stepsFr.length, 11);
  assert.ok(stepsEn[1].body.includes("8"));

  const blob = JSON.parse(buildAnonymizedExportBlob({ version: "3.0.0" }));
  assert.equal(blob.upload_policy, "manual_local_export_only");
  assert.equal(blob.diagnostics.version, "3.0.0");
});

test("LumenDspEngine JS tracks 120/140 BPM, suppresses FM vibrato, detects silence, and matches Python", () => {
  for (const targetBpm of [120, 140]) {
    const eng = new LumenDspEngine({ sampleRate: 44100 });
    const res = eng.processSamples(makeSynthKick(targetBpm));
    const last = res[res.length - 1];
    assert.ok(Math.abs(last.bpm - targetBpm) <= 3.0, `Expected ${targetBpm}, got ${last.bpm}`);
    assert.ok(last.bpm_confidence >= 0.5, `Expected conf >= 0.5, got ${last.bpm_confidence}`);
    assert.equal(last.is_silent, false);
  }

  // True phase-integrated FM vibrato -> 0 false beats after initial warmup
  const sr = 44100;
  const vibEng = new LumenDspEngine({ sampleRate: sr });
  const vib = new Float32Array(sr * 4);
  let phase = 0;
  for (let i = 0; i < vib.length; i++) {
    const t = i / sr;
    const f = 440 + 18 * Math.sin(2 * Math.PI * 6 * t);
    phase += (2 * Math.PI * f) / sr;
    vib[i] = 0.4 * Math.sin(phase);
  }
  const vibRes = vibEng.processSamples(vib);
  const falseBeats = vibRes.slice(20).filter((r) => r.beat).length;
  assert.equal(falseBeats, 0);

  // Silence hysteresis -> is_silent true & confidence decays < 0.1
  const silEng = new LumenDspEngine({ sampleRate: sr });
  silEng.processSamples(makeSynthKick(120, sr, 4.0));
  const silRes = silEng.processSamples(new Float32Array(sr * 1.5));
  const silLast = silRes[silRes.length - 1];
  assert.equal(silLast.is_silent, true);
  assert.ok(silLast.bpm_confidence < 0.1);

  // Algorithmic parity against Python LumenDspEngine on identical 120 BPM track
  const pyOut = JSON.parse(
    execFileSync(
      "python3",
      [
        "-c",
        "import json, math, sys; sys.path.insert(0, 'custom_components/ai_music_lights'); "
          + "from lumen_dsp import LumenDspEngine; sr=44100; n=int(sr*6.0); per=0.5; "
          + "sig=[0.85*math.exp(-((i/sr)%per)*45.0)*math.sin(2*math.pi*(55.0+95.0*math.exp(-((i/sr)%per)*60.0))*((i/sr)%per)) if ((i/sr)%per)<0.06 else 0.0 for i in range(n)]; "
          + "r=LumenDspEngine(sr).process_samples(sig)[-1]; "
          + "print(json.dumps({'bpm':r.bpm,'conf':r.bpm_confidence,'energy':r.energy}))",
      ],
      { cwd: new URL("..", import.meta.url).pathname, encoding: "utf8" }
    )
  );
  const jsRes = new LumenDspEngine({ sampleRate: sr }).processSamples(makeSynthKick(120, sr, 6.0));
  const jsLast = jsRes[jsRes.length - 1];
  assert.ok(Math.abs(jsLast.bpm - pyOut.bpm) <= 0.5, `JS=${jsLast.bpm} vs Py=${pyOut.bpm}`);
  assert.ok(Math.abs(jsLast.bpm_confidence - pyOut.conf) <= 0.05);
  assert.ok(Math.abs(jsLast.energy - pyOut.energy) <= 0.02);
});

test("LumenDspEngine JS tracks 128 BPM dense commercial-style mix and matches Python", () => {
  const sr = 44100;
  const bpm = 128.0;
  const period = 60.0 / bpm;
  const n = Math.floor(sr * 8.0);
  const mix = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const t = i / sr;
    const pad = 0.22 * Math.sin(2.0 * Math.PI * 220.0 * t) + 0.16 * Math.sin(2.0 * Math.PI * 329.63 * t);
    const pos = t % period;
    const kick = pos < 0.08 ? 0.72 * Math.exp(-pos * 42.0) * Math.sin(2.0 * Math.PI * (52.0 + 95.0 * Math.exp(-pos * 60.0)) * pos) : 0.0;
    const hatPos = (t + period * 0.5) % period;
    const hat = hatPos < 0.03 ? 0.18 * Math.exp(-hatPos * 85.0) * Math.sin(2.0 * Math.PI * 6500.0 * t) : 0.0;
    mix[i] = Math.max(-0.98, Math.min(0.98, pad + kick + hat));
  }

  const jsRes = new LumenDspEngine({ sampleRate: sr }).processSamples(mix);
  const jsLast = jsRes[jsRes.length - 1];
  assert.ok(Math.abs(jsLast.bpm - bpm) <= 3.5, `Expected dense ~128 BPM, got ${jsLast.bpm}`);
  assert.ok(jsLast.bpm_confidence >= 0.4, `Expected conf >= 0.4, got ${jsLast.bpm_confidence}`);
  assert.ok(jsRes.filter((r) => r.beat).length >= 8);

  const pyDense = JSON.parse(
    execFileSync(
      "python3",
      [
        "-c",
        "import json, math, sys; sys.path.insert(0, 'custom_components/ai_music_lights'); "
          + "from lumen_dsp import LumenDspEngine; sr=44100; bpm=128.0; per=60.0/bpm; n=int(sr*8.0); "
          + "sig=[]; "
          + "\nfor i in range(n):\n"
          + " t=i/sr; pad=0.22*math.sin(2*math.pi*220*t)+0.16*math.sin(2*math.pi*329.63*t); "
          + "pos=t%per; kick=0.72*math.exp(-pos*42)*math.sin(2*math.pi*(52+95*math.exp(-pos*60))*pos) if pos<0.08 else 0.0; "
          + "hpos=(t+per*0.5)%per; hat=0.18*math.exp(-hpos*85)*math.sin(2*math.pi*6500*t) if hpos<0.03 else 0.0; "
          + "sig.append(max(-0.98,min(0.98,pad+kick+hat)))\n"
          + "r=LumenDspEngine(sr).process_samples(sig)[-1]; "
          + "print(json.dumps({'bpm':r.bpm,'conf':r.bpm_confidence,'energy':r.energy}))",
      ],
      { cwd: new URL("..", import.meta.url).pathname, encoding: "utf8" }
    )
  );
  assert.ok(Math.abs(jsLast.bpm - pyDense.bpm) <= 0.5, `Dense JS=${jsLast.bpm} vs Py=${pyDense.bpm}`);
  assert.ok(Math.abs(jsLast.bpm_confidence - pyDense.conf) <= 0.05);
});

test("LumenDspEngine sanitizes NaN/Infinity PCM samples and reset() zeroes _ring", () => {
  const engine = new LumenDspEngine({ sampleRate: 48000, fftSize: 1024, hopSize: 512 });
  const poisoned = new Float32Array(2048);
  poisoned[0] = Number.NaN;
  poisoned[1] = Number.POSITIVE_INFINITY;
  poisoned[2] = Number.NEGATIVE_INFINITY;
  for (let i = 3; i < poisoned.length; i++) {
    poisoned[i] = 0.25 * Math.sin((2.0 * Math.PI * 100.0 * i) / 48000);
  }
  const results = engine.processSamples(poisoned);
  assert.ok(results.length > 0);
  for (const r of results) {
    for (const key of ["bass", "mid", "high", "energy", "loudness", "bpm", "bpm_confidence", "next_beat_ms"]) {
      assert.ok(Number.isFinite(r[key]), `Expected finite ${key}, got ${r[key]}`);
    }
  }
  engine.reset();
  assert.ok(engine._ring.every((v) => v === 0), "Expected _ring to be zeroed after reset()");
});
