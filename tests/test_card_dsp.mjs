import assert from "node:assert/strict";
import test from "node:test";
import {
  computeSpectrumFeatures,
  discoverLumenForgeEntities,
  hzToBin,
} from "../www/ai-music-lights-card.js";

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

test("discoverLumenForgeEntities finds entities dynamically and honors overrides", () => {
  const states = {
    "switch.lumenforge_master": { state: "on", attributes: {} },
    "switch.lumenforge_live_show_mode": { state: "off", attributes: {} },
    "button.lumenforge_calibrate": { state: "unknown", attributes: {} },
    "select.lumenforge_effect": { state: "spatial_strobe", attributes: {} },
    "select.lumenforge_palette": { state: "aurora", attributes: {} },
    "number.lumenforge_intensity": { state: "90", attributes: {} },
    "number.lumenforge_speed": { state: "1.2", attributes: {} },
    "number.lumenforge_matter_budget": { state: "28", attributes: {} },
    "sensor.custom_music_status": {
      state: "idle",
      attributes: { ai_backend: "deterministic_local", security_preempted: false },
    },
  };
  const found = discoverLumenForgeEntities(states);
  assert.equal(found.master_switch, "switch.lumenforge_master");
  assert.equal(found.live_show_switch, "switch.lumenforge_live_show_mode");
  assert.equal(found.calibrate_button, "button.lumenforge_calibrate");
  assert.equal(found.effect_select, "select.lumenforge_effect");
  assert.equal(found.palette_select, "select.lumenforge_palette");
  assert.equal(found.intensity_number, "number.lumenforge_intensity");
  assert.equal(found.speed_number, "number.lumenforge_speed");
  assert.equal(found.budget_number, "number.lumenforge_matter_budget");
  assert.equal(found.status_sensor, "sensor.custom_music_status");

  const overridden = discoverLumenForgeEntities(states, { master_switch: "switch.my_override" });
  assert.equal(overridden.master_switch, "switch.my_override");
});
