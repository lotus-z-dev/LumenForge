/**
 * LumenStudio — Privacy-First Matter Hyper-Engine Lovelace Card (LumenForge)
 *
 * Security & Performance guarantees:
 * - Zero external dependencies; strictly uses DOM/textContent APIs (ZERO dynamic innerHTML).
 * - Off-main-thread AudioWorklet LumenDSP + NeuralBeat (automatic AnalyserNode fallback).
 * - Zero audio bytes ever leave browser RAM; only bounded DSP telemetry floats are sent.
 * - Three progressive tiers: Simple, Advanced, Laboratory + 11-step accessible Setup Wizard.
 * - Keyboard navigation (tablist), dark mode, EN/FR i18n, and prefers-reduced-motion support.
 */

const WORKLET_URL = "/local/lumen-dsp-worklet.js?v=3.7.1";

const EFFECTS = [
  { id: "ai_director", cat: "show", label: "Auto", label_fr: "Auto" },
  { id: "neon_pulse", cat: "show", label: "Neon Violet & White", label_fr: "Néon Mauve & Blanc" },
  { id: "wave_cascade", cat: "show", label: "Domino Wave", label_fr: "Vague Domino" },
  { id: "contrast_surge", cat: "show", label: "Contrast Surge", label_fr: "Choc Contraste" },
  { id: "police_laser", cat: "show", label: "Laser Double-Flash", label_fr: "Laser Club (Rouge / Bleu)" },
  { id: "lightning_storm", cat: "show", label: "Lightning Storm", label_fr: "Orage & Foudre" },
  { id: "hyper_strobe", cat: "show", label: "Pure Strobe", label_fr: "Stroboscope Pur" },
  { id: "concert_drop", cat: "show", label: "Concert Drop", label_fr: "Drop Concert" },
  { id: "cyberpunk_overdrive", cat: "show", label: "Cyberpunk Neon", label_fr: "Cyberpunk Néon" },
  { id: "christmas_magic", cat: "holiday", label: "Christmas Magic", label_fr: "Noël Féerique" },
  { id: "valentine_passion", cat: "holiday", label: "Valentine Heartbeat", label_fr: "Saint-Valentin" },
  { id: "saint_jean", cat: "holiday", label: "Saint-Jean (Blue & White)", label_fr: "Saint-Jean-Baptiste" },
  { id: "halloween_haunt", cat: "holiday", label: "Halloween Haunt", label_fr: "Halloween" },
  { id: "hypnotic_abyss", cat: "hypno", label: "Hypnotic Abyss", label_fr: "Abysse Hypnotique" },
  { id: "pendulum_trance", cat: "hypno", label: "Hypnotic Pendulum", label_fr: "Pendule Hypnotique" },
  { id: "aurora_breath", cat: "hypno", label: "Aurora Breath 0.1Hz", label_fr: "Aurore & Respiration 0.1 Hz" },
  { id: "cinema_ambient", cat: "hypno", label: "Cinema", label_fr: "Cinéma" },
];

const SPATIAL_MODES = [
  { id: "ordered", label: "Order / Wave", label_fr: "Ordre / Vague" },
  { id: "uniform", label: "All Identical", label_fr: "Toutes pareilles" },
  { id: "groups", label: "Light Groups", label_fr: "Groupes" },
  { id: "ha_areas", label: "HA Areas", label_fr: "Pièces HA" },
];

const PALETTES = [
  "ai_auto",
  "violet_white",
  "christmas",
  "valentine",
  "saint_jean",
  "halloween",
  "optical_opponent",
  "psychedelic_prism",
  "hypnagogic_aura",
  "aurora",
  "cyberpunk",
  "inferno",
  "club_neon",
  "sunset_vapor",
  "deep_ocean",
  "monochrome_strobe",
];

const PERF_PROFILES = ["eco", "balanced", "quality", "adaptive"];

const I18N = {
  en: {
    title: "LumenStudio — LumenForge",
    subtitle_idle: "Ready and idle (zero wasted packets)",
    tab_simple: "Effects",
    tab_layout: "Order & Groups",
    tab_advanced: "Advanced",
    tab_lab: "Laboratory",
    tab_wizard: "Setup Wizard",
    sec_spatial: "Spatial Mode (Wave / Uniform / Groups)",
    sec_layout_order: "Numbered Light Order & Custom Groups",
    layout_hint: "Use ▲/▼ to number lights (#1 -> #N) for wave choreography. Give lights the same Group name (e.g. Salon, Cuisine) so they change together in Groups mode.",
    sec_group_order: "Group Wave Order",
    btn_save_layout: "Save Order & Groups",
    btn_reload_layout: "Reload",
    layout_saved: "Order and groups saved live!",
    group_placeholder: "Group (optional)",
    btn_start: "Enable LumenForge",
    btn_stop_show: "Stop LumenForge",
    btn_show: "Live Show",
    btn_calibrate: "Calibrate",
    btn_guard: "Photosensitive Guard",
    guard_warning: "Effects can flash rapidly, even with the limiter on. Keep shows off around people sensitive to flashing lights.",
    btn_tab_audio: "PC / Tab Audio (No Mic)",
    btn_mic_audio: "Room Mic (Local Only)",
    btn_stop_audio: "Stop Audio",
    btn_reset: "Reset Defaults",
    btn_export: "Download Anonymized Diagnostics (JSON)",
    sec_mood: "Signature Shows & Rhythm",
    sec_holidays: "Holidays & Seasonal Themes",
    sec_hypno: "Hypnosis & High-Contrast Contemplation",
    sec_palette: "Color Palette",
    sec_animation: "Animation Controls",
    effect_brightness: "Brightness",
    effect_speed: "Speed",
    effect_contrast: "Brightness Contrast",
    sec_preview: "Home Assistant Room Layout",
    rooms: "Rooms",
    unassigned_lights: "Unassigned lights",
    sec_perf: "Adaptive Performance Profile",
    sec_telemetry: "Engine & Matter Instrumentation",
    sec_wizard: "11-Step First-Use Setup Wizard",
    sync_ahead_behind: "Timing helper: negative = my lights seem behind -> shift earlier; positive = my lights seem ahead -> shift later",
    mic_banner: "MICROPHONE ACTIVE — 100% LOCAL BROWSER RAM DSP (ZERO AUDIO RECORDED OR UPLOADED)",
    nix_banner: "SECURITY ALERT ACTIVE — LUMENFORGE YIELDED IMMEDIATELY",
    audio_note: "Honest audio note: Browser tab capture works best on desktop Chromium/Edge; native Spotify/Google Cast speakers do not expose raw PCM to a webpage (use Room Mic or linux_audio_bridge.py).",
    wizard_prev: "Previous",
    wizard_next: "Next",
  },
  fr: {
    title: "LumenStudio — LumenForge",
    subtitle_idle: "Prêt au repos (zéro trafic inutile)",
    tab_simple: "Effets",
    tab_layout: "Ordre & Groupes",
    tab_advanced: "Avancé",
    tab_lab: "Laboratoire",
    tab_wizard: "Assistant",
    sec_spatial: "Mode Spatial (Vague / Pareilles / Groupes)",
    sec_layout_order: "Numérotation, Ordre des Vagues et Groupes",
    layout_hint: "Utilisez ▲/▼ pour numéroter vos lumières (#1 -> #N) pour les effets de vague. Donnez le même nom de groupe (ex. Salon, Cuisine) aux ampoules qui doivent changer ensemble.",
    sec_group_order: "Ordre des Groupes (Vague)",
    btn_save_layout: "Enregistrer l'ordre et les groupes",
    btn_reload_layout: "Recharger",
    layout_saved: "Ordre et groupes enregistrés en direct !",
    group_placeholder: "Groupe (optionnel)",
    btn_start: "Activer LumenForge",
    btn_stop_show: "Arrêter LumenForge",
    btn_show: "Spectacle Live",
    btn_calibrate: "Calibrer",
    btn_guard: "Limiteur photosensible",
    guard_warning: "Les effets peuvent clignoter rapidement, même avec le limiteur actif. Laissez les animations éteintes en présence de personnes sensibles aux flashs.",
    btn_tab_audio: "Audio Onglet / PC (Sans Micro)",
    btn_mic_audio: "Micro Pièce (100% Local)",
    btn_stop_audio: "Arrêter Audio",
    btn_reset: "Réinitialiser",
    btn_export: "Télécharger Diagnostic Anonymisé (JSON)",
    sec_mood: "Spectacles & Rythme",
    sec_holidays: "Fêtes & Thèmes Saisonniers",
    sec_hypno: "Hypnose & Contemplation (Fort Contraste)",
    sec_palette: "Palette de Couleurs",
    sec_animation: "Réglages de l’animation",
    effect_brightness: "Luminosité",
    effect_speed: "Vitesse",
    effect_contrast: "Contraste lumineux",
    sec_preview: "Pièces Home Assistant",
    rooms: "Pièces",
    unassigned_lights: "Lumières sans pièce",
    sec_perf: "Profil de Performance Adaptatif",
    sec_telemetry: "Instrumentation Moteur et Matter",
    sec_wizard: "Assistant de Première Utilisation (11 Étapes)",
    sync_ahead_behind: "Aide au calage : négatif = lumières en retard -> avancer ; positif = lumières en avance -> retarder",
    mic_banner: "MICROPHONE ACTIF — ANALYSE 100% EN RAM LOCALE (ZÉRO AUDIO ENREGISTRÉ NI ENVOYÉ)",
    nix_banner: "ALERTE SÉCURITÉ ACTIVE — LUMENFORGE S'EST EFFACÉ IMMÉDIATEMENT",
    audio_note: "Transparence audio : la capture d'onglet fonctionne surtout sur Chromium/Edge bureau ; Google Cast et enceintes fermées n'exposent pas leur flux au navigateur (utilisez Micro local ou linux_audio_bridge.py).",
    wizard_prev: "Précédent",
    wizard_next: "Suivant",
  },
};

export function getLocalizedStrings(lang = "en") {
  const code = String(lang || "en").toLowerCase().startsWith("fr") ? "fr" : "en";
  return I18N[code];
}

export function buildSetupWizardSteps(lang = "en", context = {}) {
  const isFr = String(lang || "en").toLowerCase().startsWith("fr");
  const lightCount = Number(context.lightCount || 0);
  const audioSource = String(context.audioSource || "none");
  const mode = String(context.transportMode || "universal");

  if (isFr) {
    return [
      { step: 1, title: "1. Bienvenue dans LumenForge", body: "Moteur local zéro cloud qui transforme votre musique en lumière fluide sans sacrifier votre vie privée." },
      { step: 2, title: "2. Découverte des appareils", body: `${lightCount} lumière(s) détectée(s) dans le statut courant Home Assistant.` },
      { step: 3, title: "3. Sélection des lumières", body: "Choisissez vos ampoules Matter dans Paramètres -> Appareils et services -> LumenForge -> Configurer." },
      { step: 4, title: "4. Vérification de compatibilité", body: `Transport actif : ${mode}. Les ampoules sans couleurs restent sûres (luminosité ou blanc) et les interrupteurs ne clignotent jamais.` },
      { step: 5, title: "5. Source audio", body: `Source actuelle : ${audioSource}. Onglet Chromium (PC), Micro local (téléphone) ou pont monitor Linux (PipeWire/Pulse sans micro).` },
      { step: 6, title: "6. Organisation de la pièce", body: "Les éclairages sélectionnés sont regroupés selon leurs pièces dans Home Assistant. Une lumière sans pièce reste indépendante." },
      { step: 7, title: "7. Transitions douces & sécurité visuelle", body: "Le limiteur optionnel atténue les changements rapides de couleur et de luminosité. Les effets peuvent encore clignoter." },
      { step: 8, title: "8. Calibration temporelle", body: "Appuyez sur 'Calibrer' pour mesurer la latence réelle de chaque ampoule, puis ajustez le curseur en langage simple." },
      { step: 9, title: "9. Choix d'une ambiance", body: "Sélectionnez 'Flux Ambiant' ou 'Aurore' pour un rendu soyeux, ou 'Ambiance Auto' pour suivre vos morceaux." },
      { step: 10, title: "10. Première session", body: "Activez 'Marche / Arrêt' et lancez une source audio locale : vos lumières suivent le vrai rythme en temps réel." },
      { step: 11, title: "11. Conseils personnalisés", body: lightCount >= 4 ? "Avec 4+ ampoules, activez le profil 'adaptive' et testez 'Vagues Couleur' ou 'Pièce Immersive'." : "Avec 1-3 ampoules, privilégiez 'Flux Ambiant' ou 'Aurore' pour exploiter l'interpolation matérielle des ampoules." },
    ];
  }

  return [
    { step: 1, title: "1. Welcome to LumenForge", body: "Zero-cloud local lighting engine that synchronizes Matter bulbs to real audio with privacy first." },
    { step: 2, title: "2. Device Discovery", body: `${lightCount} configured light state(s) currently visible via Home Assistant telemetry.` },
    { step: 3, title: "3. Select Lights", body: "Pick your Matter bulbs under Settings -> Devices & Services -> LumenForge -> Configure." },
    { step: 4, title: "4. Compatibility Check", body: `Active transport: ${mode}. Monochrome/CT bulbs gracefully use safe curves and switches/relays are protected from strobing.` },
    { step: 5, title: "5. Audio Source", body: `Current source: ${audioSource}. Use Chromium Tab Audio (desktop), local Room Mic, or linux_audio_bridge.py (monitor-only).` },
    { step: 6, title: "6. Room Layout", body: "Selected lights are grouped by their Home Assistant areas. A light without an area is handled individually." },
    { step: 7, title: "7. Smooth Transitions & Visual Safety", body: "The optional limiter dampens rapid color and brightness changes. Effects may still flash." },
    { step: 8, title: "8. Time Calibration", body: "Press 'Calibrate' to probe real bulb response times, then fine-tune if lights feel ahead or behind the beat." },
    { step: 9, title: "9. Choose a Mood", body: "Try 'Ambient Flow' or 'Aurora' for silky transitions, or 'Auto Mood' for automatic track matching." },
    { step: 10, title: "10. First Session", body: "Turn on Start/Stop and start audio capture to watch real-time BPM lock and OKLab transitions." },
    { step: 11, title: "11. Personalized Tips", body: lightCount >= 4 ? "With 4+ lights, keep profile 'adaptive' and enjoy 'Color Waves' or 'Immersive Room'." : "With 1-3 lights, 'Ambient Flow' or 'Aurora' maximizes native hardware smoothing." },
  ];
}

export function buildAnonymizedExportBlob(diagData) {
  return JSON.stringify(
    {
      exported_at_utc: new Date().toISOString(),
      upload_policy: "manual_local_export_only",
      diagnostics: diagData || {},
    },
    null,
    2
  );
}

export function hzToBin(freqHz, sampleRate, fftSize) {
  const sr = Math.max(8000, Number(sampleRate) || 48000);
  const size = Math.max(256, Number(fftSize) || 2048);
  const binCount = Math.floor(size / 2);
  const binHz = sr / size;
  return Math.max(0, Math.min(binCount - 1, Math.round(freqHz / binHz)));
}

export function computeSpectrumFeatures(bins, prevSpectrum, sampleRate, fftSize) {
  const sr = Math.max(8000, Number(sampleRate) || 48000);
  const size = Math.max(256, Number(fftSize) || bins.length * 2);

  const avgBins = (loHz, hiHz) => {
    const lo = Math.max(1, hzToBin(loHz, sr, size));
    const hi = Math.min(bins.length, Math.max(lo + 1, hzToBin(hiHz, sr, size) + 1));
    let sum = 0;
    for (let i = lo; i < hi; i++) sum += bins[i];
    return Math.min(1, sum / Math.max(1, (hi - lo) * 255));
  };

  const bass = avgBins(20, 180);
  const mid = avgBins(180, 2200);
  const high = avgBins(2200, Math.min(11000, sr * 0.45));
  const energy = Math.min(1, bass * 0.55 + mid * 0.30 + high * 0.15);

  const fluxLo = Math.max(1, hzToBin(20, sr, size));
  const fluxHi = Math.min(bins.length, Math.max(fluxLo + 1, hzToBin(8000, sr, size) + 1));
  let fluxSum = 0;
  for (let i = fluxLo; i < fluxHi; i++) {
    const cur = bins[i] / 255;
    const prev = prevSpectrum ? prevSpectrum[i] : cur;
    const diff = cur - prev;
    if (diff > 0) fluxSum += diff;
    if (prevSpectrum) prevSpectrum[i] = cur;
  }
  const flux = Math.min(1, (fluxSum / Math.max(1, fluxHi - fluxLo)) * 6.0);

  return { bass, mid, high, energy, flux };
}

const VALID_ENTITY_RE = /^[a-z0-9_]+\.[a-z0-9_]+$/;
const VALID_LIGHT_RE = /^light\.[a-z0-9_]+$/;
const EXPECTED_DOMAINS = Object.freeze({
  master_switch: "switch",
  live_show_switch: "switch",
  guard_switch: "switch",
  calibrate_button: "button",
  effect_select: "select",
  palette_select: "select",
  spatial_mode_select: "select",
  perf_profile_select: "select",
  intensity_number: "number",
  contrast_number: "number",
  speed_number: "number",
  budget_number: "number",
  sync_offset_number: "number",
  status_sensor: "sensor",
});

function getOwnState(states, entityId) {
  if (!states || typeof entityId !== "string" || !VALID_ENTITY_RE.test(entityId)) return undefined;
  return Object.prototype.hasOwnProperty.call(states, entityId) ? states[entityId] : undefined;
}

function isLumenForgeEntityId(eid) {
  if (typeof eid !== "string" || !VALID_ENTITY_RE.test(eid)) return false;
  const obj = eid.slice(eid.indexOf(".") + 1).toLowerCase();
  return obj.startsWith("ai_music_lights") || obj.startsWith("lumenforge") || obj.includes("ai_music_lights") || obj.includes("lumenforge");
}

function clampFinite(val, lo, hi, fallback) {
  const n = Number(val);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(lo, Math.min(hi, n));
}

function sanitizeLabel(raw, maxLen = 32) {
  if (typeof raw !== "string") return "";
  let out = "";
  for (let i = 0; i < raw.length && out.length < maxLen; i++) {
    const code = raw.charCodeAt(i);
    if (code >= 32 && code !== 127) out += raw[i];
  }
  return out.trim();
}

function generateSessionId() {
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    return `card_${Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")}`;
  }
  return `card_${Date.now().toString(16)}_${Math.floor(performance.now() * 1000).toString(16)}`;
}

export function discoverLumenForgeEntities(states, overrides = {}) {
  const safeStates = states && typeof states === "object" ? states : {};
  const safeOverrides = overrides && typeof overrides === "object" ? overrides : {};
  const resolved = {};
  for (const [key, domain] of Object.entries(EXPECTED_DOMAINS)) {
    const cand = Object.prototype.hasOwnProperty.call(safeOverrides, key) ? safeOverrides[key] : null;
    if (
      typeof cand === "string" &&
      VALID_ENTITY_RE.test(cand) &&
      cand.startsWith(`${domain}.`) &&
      isLumenForgeEntityId(cand) &&
      getOwnState(safeStates, cand) !== undefined
    ) {
      resolved[key] = cand;
    } else {
      resolved[key] = null;
    }
  }

  for (const eid of Object.keys(safeStates)) {
    if (!isLumenForgeEntityId(eid)) continue;
    const low = eid.toLowerCase();
    if (low.startsWith("switch.")) {
      if (low.includes("photosensitive_guard")) {
        resolved.guard_switch = resolved.guard_switch || eid;
      } else if (low.includes("live_show") || low.includes("force_show")) {
        resolved.live_show_switch = resolved.live_show_switch || eid;
      } else {
        resolved.master_switch = resolved.master_switch || eid;
      }
    } else if (low.startsWith("button.") && low.includes("calibrate")) {
      resolved.calibrate_button = resolved.calibrate_button || eid;
    } else if (low.startsWith("select.")) {
      if (low.includes("effect")) resolved.effect_select = resolved.effect_select || eid;
      else if (low.includes("palette")) resolved.palette_select = resolved.palette_select || eid;
      else if (low.includes("spatial")) resolved.spatial_mode_select = resolved.spatial_mode_select || eid;
      else if (low.includes("profile") || low.includes("perf")) {
        resolved.perf_profile_select = resolved.perf_profile_select || eid;
      }
    } else if (low.startsWith("number.")) {
      if (low.includes("intensity")) resolved.intensity_number = resolved.intensity_number || eid;
      else if (low.includes("contrast")) resolved.contrast_number = resolved.contrast_number || eid;
      else if (low.includes("speed")) resolved.speed_number = resolved.speed_number || eid;
      else if (low.includes("budget")) resolved.budget_number = resolved.budget_number || eid;
      else if (low.includes("sync")) resolved.sync_offset_number = resolved.sync_offset_number || eid;
    } else if (low.startsWith("sensor.")) {
      resolved.status_sensor = resolved.status_sensor || eid;
    }
  }
  return resolved;
}

const BaseElement = typeof HTMLElement !== "undefined" ? HTMLElement : class {};

export class AiMusicLightsCard extends BaseElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._config = {};
    this._built = false;
    this._inViewport = true;
    this._docVisible = typeof document !== "undefined" ? !document.hidden : true;
    this._visible = this._inViewport && this._docVisible;
    this._telemetryTimer = null;
    this._telemetryPending = false;
    this._rejectedTelemetryConnection = null;
    this._rafId = null;
    this._entities = {};
    this._lastError = "";
    this._activeTier = "simple";
    this._wizardIdx = 0;
    this._lang = typeof navigator !== "undefined" && String(navigator.language || "").startsWith("fr") ? "fr" : "en";
    this._lastTelemetry = null;
    this._layoutDraft = null;
    this._layoutDirty = false;
    this._layoutStatus = "";

    // Local Web Audio DSP state
    this._audioCtx = null;
    this._analyser = null;
    this._workletNode = null;
    this._mediaSource = null;
    this._mediaStream = null;
    this._captureRequest = 0;
    this._audioSourceMode = "none";
    this._audioInFlight = 0;
    this._audioConsecutiveErrors = 0;
    this._securityPreempted = false;
    this._dspTimer = null;
    this._prevSpectrum = null;
    this._fluxHistory = [];
    this._beatTimestamps = [];
    this._lastBeatTime = 0;
    this._quietSince = null;
    this._beatInBar = 0;
    this._bpm = 124;
    this._frameSeq = 0;
    this._sessionId = generateSessionId();
    this._bands = { bass: 0, mid: 0, high: 0, energy: 0, beat: false };

    this._els = {};
  }

  setConfig(config) {
    this._config = config || {};
    if (!this._built) this._buildDom();
    this._syncFromHass();
  }

  getCardSize() {
    return 7;
  }

  set hass(hass) {
    const previous = this._hass;
    this._hass = hass;
    if (previous?.connection !== hass?.connection || previous?.user?.id !== hass?.user?.id) {
      this._rejectedTelemetryConnection = null;
      this._stopTelemetryPoll();
      if (this.isConnected && this._visible) this._startTelemetryPoll();
    }
    if (!this._built) this._buildDom();
    this._syncFromHass();
  }

  connectedCallback() {
    this._viewportHandler = (ev) => {
      this._inViewport = !ev.skipped;
      this._visible = this._inViewport && this._docVisible;
      this._handleVisibilityChange();
    };
    this.addEventListener("contentvisibilityautostatechange", this._viewportHandler);
    this._visHandler = () => {
      this._docVisible = !document.hidden;
      this._visible = this._inViewport && this._docVisible;
      this._handleVisibilityChange();
    };
    document.addEventListener("visibilitychange", this._visHandler);
    this._pageHideHandler = () => this._stopAudioCapture();
    window.addEventListener("pagehide", this._pageHideHandler);
    this._visHandler();
  }

  disconnectedCallback() {
    this.removeEventListener("contentvisibilityautostatechange", this._viewportHandler);
    if (this._visHandler) document.removeEventListener("visibilitychange", this._visHandler);
    if (this._pageHideHandler) window.removeEventListener("pagehide", this._pageHideHandler);
    this._stopTelemetryPoll();
    this._stopCanvasLoop();
    this._stopAudioCapture();
  }

  _handleVisibilityChange() {
    if (this._visible) {
      this._startTelemetryPoll();
      this._startCanvasLoop();
    } else {
      this._stopTelemetryPoll();
      this._stopCanvasLoop();
    }
  }

  _el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  _setError(msg) {
    this._lastError = msg || "";
    if (!this._built || !this._els.errorBanner) return;
    if (this._lastError) {
      this._els.errorBanner.textContent = this._lastError;
      this._els.errorBanner.className = "banner err";
    } else {
      this._els.errorBanner.textContent = "";
      this._els.errorBanner.className = "banner";
    }
  }

  _applyTier(tier) {
    this._activeTier = tier;
    for (const [key, panel] of Object.entries(this._els.panels)) {
      panel.hidden = key !== tier;
    }
    for (const [key, btn] of Object.entries(this._els.tierTabs)) {
      const sel = key === tier;
      btn.classList.toggle("active", sel);
      btn.setAttribute("aria-selected", sel ? "true" : "false");
    }
    if (tier === "wizard") this._renderWizard();
    if (tier === "layout") this._renderLayoutEditor();
  }

  _renderWizard() {
    if (!this._els.wizTitle || !this._els.wizBody) return;
    const t = this._lastTelemetry || {};
    const steps = buildSetupWizardSteps(this._lang, {
      lightCount: t.total_lights || 0,
      audioSource: this._audioSourceMode !== "none" ? this._audioSourceMode : t.audio_source || "none",
      transportMode: t.matter_native?.mode_active || "universal",
    });
    const idx = Math.max(0, Math.min(steps.length - 1, this._wizardIdx));
    this._wizardIdx = idx;
    this._els.wizTitle.textContent = steps[idx].title;
    this._els.wizBody.textContent = steps[idx].body;
    this._els.wizProgress.textContent = `${idx + 1} / ${steps.length}`;
  }

  _refreshLanguage() {
    const tr = getLocalizedStrings(this._lang);
    this._els.title.textContent = tr.title;
    this._syncMasterControl();
    this._els.btnShow.textContent = tr.btn_show;
    this._els.btnCalibrate.textContent = tr.btn_calibrate;
    this._els.btnGuard.textContent = tr.btn_guard;
    this._els.guardWarning.textContent = tr.guard_warning;
    this._els.btnTabAudio.textContent = tr.btn_tab_audio;
    this._els.btnMicAudio.textContent = tr.btn_mic_audio;
    this._els.btnStopAudio.textContent = tr.btn_stop_audio;
    this._els.tierTabs.simple.textContent = tr.tab_simple;
    this._els.tierTabs.layout.textContent = tr.tab_layout;
    this._els.tierTabs.advanced.textContent = tr.tab_advanced;
    this._els.tierTabs.lab.textContent = tr.tab_lab;
    this._els.tierTabs.wizard.textContent = tr.tab_wizard;
    this._els.lblMood.textContent = tr.sec_mood;
    this._els.lblHolidays.textContent = tr.sec_holidays;
    this._els.lblHypno.textContent = tr.sec_hypno;
    this._els.lblPalette.textContent = tr.sec_palette;
    this._els.lblSpatial.textContent = tr.sec_spatial;
    this._els.lblLayoutOrder.textContent = tr.sec_layout_order;
    this._els.layoutHint.textContent = tr.layout_hint;
    this._els.lblGroupOrder.textContent = tr.sec_group_order;
    this._els.btnSaveLayout.textContent = tr.btn_save_layout;
    this._els.btnReloadLayout.textContent = tr.btn_reload_layout;
    this._els.lblAnimation.textContent = tr.sec_animation;
    for (const [slider, label] of [
      [this._els.slIntensity, tr.effect_brightness],
      [this._els.slSpeed, tr.effect_speed],
      [this._els.slContrast, tr.effect_contrast],
    ]) {
      slider.label.textContent = label;
      slider.input.setAttribute("aria-label", label);
    }
    this._els.lblPreview.textContent = tr.sec_preview;
    this._els.lblPerf.textContent = tr.sec_perf;
    this._els.lblTelem.textContent = tr.sec_telemetry;
    this._els.lblWizard.textContent = tr.sec_wizard;
    this._els.syncHint.textContent = tr.sync_ahead_behind;
    this._els.audioNote.textContent = tr.audio_note;
    this._els.micBanner.textContent = tr.mic_banner;
    this._els.nixBanner.textContent = tr.nix_banner;
    this._els.btnReset.textContent = tr.btn_reset;
    this._els.btnExport.textContent = tr.btn_export;
    this._els.btnWizPrev.textContent = tr.wizard_prev;
    this._els.btnWizNext.textContent = tr.wizard_next;
    for (const eff of EFFECTS) {
      const b = this._els.effectBtns[eff.id];
      if (b) b.textContent = this._lang === "fr" ? eff.label_fr : eff.label;
    }
    for (const sm of SPATIAL_MODES) {
      const b = this._els.spatialBtns[sm.id];
      if (b) b.textContent = this._lang === "fr" ? sm.label_fr : sm.label;
    }
    this._renderWizard();
    if (this._activeTier === "layout") this._renderLayoutEditor();
  }

  _buildDom() {
    this._built = true;
    const tr = getLocalizedStrings(this._lang);
    const root = this.shadowRoot;
    while (root.firstChild) root.removeChild(root.firstChild);

    const style = document.createElement("style");
    style.textContent = `
      :host {
        display: block;
        content-visibility: auto;
        contain-intrinsic-size: auto 520px;
        font-family: var(--paper-font-body1_-_font-family, system-ui, sans-serif);
      }
      ha-card {
        padding: 16px;
        border-radius: var(--ha-card-border-radius, 14px);
        background: var(--ha-card-background, var(--card-background-color, #16181f));
        color: var(--primary-text-color, #f1f5f9);
      }
      .hdr { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 10px; }
      .title { font-size: 1.08rem; font-weight: 700; }
      .sub { font-size: 0.78rem; opacity: 0.76; line-height: 1.35; }
      .row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
      button {
        cursor: pointer; border: 1px solid rgba(255,255,255,0.16);
        background: rgba(255,255,255,0.06); color: inherit;
        border-radius: 10px; padding: 7px 11px; font-size: 0.81rem; font-weight: 600;
        transition: transform 0.08s ease, background 0.15s ease;
      }
      button:focus-visible, input:focus-visible { outline: 2px solid #38bdf8; outline-offset: 2px; }
      button:active { transform: scale(0.97); }
      button.active { background: var(--primary-color, #0284c7); color: #fff; border-color: transparent; }
      button.danger { background: #b91c1c; color: #fff; border-color: transparent; }
      .tabs { border-bottom: 1px solid rgba(255,255,255,0.12); padding-bottom: 8px; margin-bottom: 12px; }
      .banner { display: none; padding: 8px 12px; border-radius: 8px; font-size: 0.8rem; font-weight: 600; margin-bottom: 10px; }
      .banner.mic { display: block; background: rgba(220, 38, 38, 0.2); border: 1px solid #ef4444; color: #fecaca; }
      .banner.nixsoc { display: block; background: rgba(245, 158, 11, 0.2); border: 1px solid #f59e0b; color: #fde68a; }
      .banner.err { display: block; background: rgba(239, 68, 68, 0.16); border: 1px solid #f87171; color: #fecaca; font-weight: 500; }
      .metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin-bottom: 10px; }
      @media (max-width: 600px) { .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
      .metric { background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; padding: 8px; text-align: center; }
      .metric-val { font-size: 0.92rem; font-weight: 700; }
      .metric-lbl { font-size: 0.69rem; opacity: 0.72; }
      .sliders { display: grid; gap: 8px; margin-bottom: 10px; }
      .slider-row { display: grid; grid-template-columns: 112px 1fr 58px; align-items: center; gap: 8px; font-size: 0.82rem; }
      input[type="range"] { width: 100%; }
      canvas { width: 100%; height: 54px; border-radius: 10px; background: rgba(0,0,0,0.28); display: block; margin-bottom: 10px; }
      .sec-lbl { font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.06em; opacity: 0.72; margin: 8px 0 6px; }
      .card-box { background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; padding: 10px; margin-bottom: 10px; }
      .layout-row { display: grid; grid-template-columns: 36px 14px 1fr 122px 66px; align-items: center; gap: 6px; padding: 6px 4px; border-bottom: 1px solid rgba(255,255,255,0.07); font-size: 0.81rem; }
      .layout-row:last-child { border-bottom: none; }
      .pos-badge { display: inline-flex; align-items: center; justify-content: center; background: rgba(56,189,248,0.18); color: #7dd3fc; border-radius: 6px; padding: 2px 6px; font-weight: 700; font-size: 0.76rem; }
      .dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
      .dot.ok { background: #22c55e; }
      .dot.warn { background: #f59e0b; }
      .dot.off { background: #64748b; }
      .grp-input { width: 100%; box-sizing: border-box; background: rgba(255,255,255,0.07); color: inherit; border: 1px solid rgba(255,255,255,0.18); border-radius: 7px; padding: 4px 7px; font-size: 0.78rem; }
      .mini-btns { display: flex; gap: 4px; }
      .mini-btn { padding: 3px 7px; font-size: 0.74rem; border-radius: 6px; }
      .grp-chip { display: inline-flex; align-items: center; gap: 5px; background: rgba(168,85,247,0.18); border: 1px solid rgba(168,85,247,0.45); border-radius: 999px; padding: 4px 9px; font-size: 0.77rem; font-weight: 600; }
      .banner.ok { display: block; background: rgba(34, 197, 94, 0.16); border: 1px solid #22c55e; color: #bbf7d0; }
      .wiz-title { font-weight: 700; font-size: 0.92rem; margin-bottom: 4px; }
      pre.telem { margin: 0; font-size: 0.72rem; line-height: 1.35; white-space: pre-wrap; max-height: 220px; overflow: auto; opacity: 0.9; }
      @media (prefers-reduced-motion: reduce) {
        * { transition: none !important; animation: none !important; }
      }
    `;
    root.appendChild(style);

    const card = document.createElement("ha-card");

    const hdr = this._el("div", "hdr");
    const hdrLeft = this._el("div");
    this._els.title = this._el("div", "title", tr.title);
    this._els.subtitle = this._el("div", "sub", tr.subtitle_idle);
    hdrLeft.append(this._els.title, this._els.subtitle);

    const hdrBtns = this._el("div", "row");
    hdrBtns.style.marginBottom = "0";
    this._els.btnMaster = this._el("button", "", tr.btn_start);
    this._els.btnMaster.addEventListener("click", () => this._setMasterEnabled(this._masterState() === "off"));
    this._els.btnShow = this._el("button", "", tr.btn_show);
    this._els.btnShow.addEventListener("click", () => this._toggleSwitch(this._entities.live_show_switch, "Live Show switch"));
    this._els.btnLang = this._el("button", "", this._lang.toUpperCase());
    this._els.btnLang.addEventListener("click", () => {
      this._lang = this._lang === "en" ? "fr" : "en";
      this._els.btnLang.textContent = this._lang.toUpperCase();
      this._refreshLanguage();
    });
    hdrBtns.append(this._els.btnMaster, this._els.btnShow, this._els.btnLang);
    hdr.append(hdrLeft, hdrBtns);
    card.appendChild(hdr);

    this._els.nixBanner = this._el("div", "banner", tr.nix_banner);
    this._els.micBanner = this._el("div", "banner", tr.mic_banner);
    this._els.errorBanner = this._el("div", "banner", "");
    this._els.errorBanner.setAttribute("role", "alert");
    card.append(this._els.nixBanner, this._els.micBanner, this._els.errorBanner);

    // Accessible tablist for 3 tiers + setup wizard
    const tabRow = this._el("div", "row tabs");
    tabRow.setAttribute("role", "tablist");
    const tierOrder = [
      ["simple", tr.tab_simple],
      ["layout", tr.tab_layout],
      ["advanced", tr.tab_advanced],
      ["lab", tr.tab_lab],
      ["wizard", tr.tab_wizard],
    ];
    this._els.tierTabs = {};
    tierOrder.forEach(([key, lbl], idx) => {
      const b = this._el("button", key === "simple" ? "active" : "", lbl);
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", key === "simple" ? "true" : "false");
      b.addEventListener("click", () => this._applyTier(key));
      b.addEventListener("keydown", (ev) => {
        if (ev.key === "ArrowRight") {
          const nxt = tierOrder[(idx + 1) % tierOrder.length][0];
          this._applyTier(nxt);
          this._els.tierTabs[nxt].focus();
        } else if (ev.key === "ArrowLeft") {
          const prv = tierOrder[(idx - 1 + tierOrder.length) % tierOrder.length][0];
          this._applyTier(prv);
          this._els.tierTabs[prv].focus();
        }
      });
      this._els.tierTabs[key] = b;
      tabRow.appendChild(b);
    });
    card.appendChild(tabRow);

    // Shared compact metrics strip
    const metrics = this._el("div", "metrics");
    this._els.mRtt = this._makeMetric(metrics, "HA Call P50/P95");
    this._els.mHz = this._makeMetric(metrics, "Actual TX/s");
    this._els.mDelta = this._makeMetric(metrics, "Cluster Saved");
    this._els.mBpm = this._makeMetric(metrics, "Audio BPM");
    card.appendChild(metrics);

    this._els.canvas = document.createElement("canvas");
    this._els.canvas.width = 480;
    this._els.canvas.height = 54;
    card.appendChild(this._els.canvas);

    const audioRow = this._el("div", "row");
    this._els.btnTabAudio = this._el("button", "", tr.btn_tab_audio);
    this._els.btnTabAudio.addEventListener("click", () => this._startTabCapture());
    this._els.btnMicAudio = this._el("button", "", tr.btn_mic_audio);
    this._els.btnMicAudio.addEventListener("click", () => this._startMicCapture());
    this._els.btnStopAudio = this._el("button", "danger", tr.btn_stop_audio);
    this._els.btnStopAudio.style.display = "none";
    this._els.btnStopAudio.addEventListener("click", () => this._stopAudioCapture());
    audioRow.append(this._els.btnTabAudio, this._els.btnMicAudio, this._els.btnStopAudio);
    card.appendChild(audioRow);

    // Tier 1: Simple Panel (3 clear curated effect categories)
    const pSimple = this._el("div", "");
    this._els.effectBtns = {};
    const addEffectGroup = (labelKey, catId) => {
      const lbl = this._el("div", "sec-lbl", tr[labelKey]);
      pSimple.appendChild(lbl);
      const row = this._el("div", "row");
      for (const eff of EFFECTS.filter((e) => e.cat === catId)) {
        const b = this._el("button", "", this._lang === "fr" ? eff.label_fr : eff.label);
        b.addEventListener("click", () =>
          this._callEntityService("select", "select_option", this._entities.effect_select, "Effect selector", { option: eff.id })
        );
        this._els.effectBtns[eff.id] = b;
        row.appendChild(b);
      }
      pSimple.appendChild(row);
      return lbl;
    };
    this._els.lblMood = addEffectGroup("sec_mood", "show");
    this._els.lblHolidays = addEffectGroup("sec_holidays", "holiday");
    this._els.lblHypno = addEffectGroup("sec_hypno", "hypno");
    this._els.guardWarning = this._el("div", "sub", tr.guard_warning);
    pSimple.appendChild(this._els.guardWarning);

    this._els.lblPalette = this._el("div", "sec-lbl", tr.sec_palette);
    pSimple.appendChild(this._els.lblPalette);
    const palRow = this._el("div", "row");
    this._els.paletteBtns = {};
    for (const pal of PALETTES) {
      const b = this._el("button", "", pal.replace("_", " "));
      b.addEventListener("click", () =>
        this._callEntityService("select", "select_option", this._entities.palette_select, "Palette selector", { option: pal })
      );
      this._els.paletteBtns[pal] = b;
      palRow.appendChild(b);
    }
    pSimple.appendChild(palRow);

    this._els.lblSpatial = this._el("div", "sec-lbl", tr.sec_spatial);
    pSimple.appendChild(this._els.lblSpatial);
    const spRow = this._el("div", "row");
    this._els.spatialBtns = {};
    for (const sm of SPATIAL_MODES) {
      const b = this._el("button", "", this._lang === "fr" ? sm.label_fr : sm.label);
      b.addEventListener("click", () => {
        if (this._entities.spatial_mode_select) {
          this._callEntityService("select", "select_option", this._entities.spatial_mode_select, "Spatial Mode", { option: sm.id });
        } else if (this._hass) {
          this._hass.callService("ai_music_lights", "set_spatial_mode", { spatial_mode: sm.id }).catch((err) => {
            this._setError(`Spatial mode failed: ${err?.message || "unknown error"}`);
          });
        }
      });
      this._els.spatialBtns[sm.id] = b;
      spRow.appendChild(b);
    }
    pSimple.appendChild(spRow);

    this._els.lblAnimation = this._el("div", "sec-lbl", tr.sec_animation);
    pSimple.appendChild(this._els.lblAnimation);
    const sSliders = this._el("div", "sliders");
    this._els.slIntensity = this._makeSlider(sSliders, tr.effect_brightness, 10, 100, 5, "%", () => this._entities.intensity_number, "Brightness");
    this._els.slSpeed = this._makeSlider(sSliders, tr.effect_speed, 0.5, 2.5, 0.1, "x", () => this._entities.speed_number, "Speed");
    this._els.slContrast = this._makeSlider(sSliders, tr.effect_contrast, 0, 200, 5, "%", () => this._entities.contrast_number, "Brightness Contrast");
    this._els.slContrast.input.disabled = true;
    pSimple.appendChild(sSliders);
    card.appendChild(pSimple);

    // Order & Groups Panel
    const pLayout = this._el("div", "");
    pLayout.hidden = true;
    this._els.lblLayoutOrder = this._el("div", "sec-lbl", tr.sec_layout_order);
    this._els.layoutHint = this._el("div", "sub", tr.layout_hint);
    this._els.layoutHint.style.marginBottom = "8px";
    this._els.layoutListBox = this._el("div", "card-box");
    this._els.lblGroupOrder = this._el("div", "sec-lbl", tr.sec_group_order);
    this._els.groupOrderRow = this._el("div", "row");
    this._els.layoutStatusBanner = this._el("div", "banner", "");
    const layoutBtns = this._el("div", "row");
    this._els.btnSaveLayout = this._el("button", "active", tr.btn_save_layout);
    this._els.btnSaveLayout.addEventListener("click", () => this._saveLayoutDraft());
    this._els.btnReloadLayout = this._el("button", "", tr.btn_reload_layout);
    this._els.btnReloadLayout.addEventListener("click", () => {
      this._layoutDirty = false;
      this._layoutDraft = null;
      this._layoutStatus = "";
      this._syncLayoutDraftFromTelemetry();
      this._renderLayoutEditor();
    });
    layoutBtns.append(this._els.btnSaveLayout, this._els.btnReloadLayout);
    pLayout.append(
      this._els.lblLayoutOrder,
      this._els.layoutHint,
      this._els.layoutListBox,
      this._els.lblGroupOrder,
      this._els.groupOrderRow,
      this._els.layoutStatusBanner,
      layoutBtns
    );
    card.appendChild(pLayout);

    // Tier 2: Advanced Panel
    const pAdv = this._el("div", "");
    pAdv.hidden = true;
    this._els.lblPreview = this._el("div", "sec-lbl", tr.sec_preview);
    const advBox = this._el("div", "card-box");
    this._els.roomPreview = this._el("div", "sub", "");
    advBox.appendChild(this._els.roomPreview);
    pAdv.append(this._els.lblPreview, advBox);

    const aSliders = this._el("div", "sliders");
    this._els.slBudget = this._makeSlider(aSliders, "Matter Budget", 8, 80, 1, " cmd/s", () => this._entities.budget_number, "Matter budget slider");
    this._els.slSync = this._makeSlider(aSliders, "Music Sync", -250, 250, 10, " ms", () => this._entities.sync_offset_number, "Music Sync Timing");
    this._els.syncHint = this._el("div", "sub", tr.sync_ahead_behind);
    aSliders.appendChild(this._els.syncHint);
    pAdv.appendChild(aSliders);

    this._els.lblPerf = this._el("div", "sec-lbl", tr.sec_perf);
    pAdv.appendChild(this._els.lblPerf);
    const profRow = this._el("div", "row");
    this._els.profileBtns = {};
    for (const prof of PERF_PROFILES) {
      const b = this._el("button", "", prof.toUpperCase());
      b.addEventListener("click", () =>
        this._callEntityService("select", "select_option", this._entities.perf_profile_select, "Performance Profile", { option: prof })
      );
      this._els.profileBtns[prof] = b;
      profRow.appendChild(b);
    }
    pAdv.appendChild(profRow);

    const advBtns = this._el("div", "row");
    this._els.btnCalibrate = this._el("button", "", tr.btn_calibrate);
    this._els.btnCalibrate.addEventListener("click", () =>
      this._callEntityService("button", "press", this._entities.calibrate_button, "Calibrate button", {})
    );
    this._els.btnReset = this._el("button", "", tr.btn_reset);
    this._els.btnReset.addEventListener("click", () => this._resetDefaults());
    this._els.btnGuard = this._el("button", "", tr.btn_guard);
    this._els.btnGuard.setAttribute("aria-pressed", "false");
    this._els.btnGuard.addEventListener("click", () =>
      this._toggleSwitch(this._entities.guard_switch, tr.btn_guard)
    );
    advBtns.append(this._els.btnCalibrate, this._els.btnGuard, this._els.btnReset);
    pAdv.appendChild(advBtns);
    card.appendChild(pAdv);

    // Tier 3: Laboratory Panel
    const pLab = this._el("div", "");
    pLab.hidden = true;
    this._els.lblTelem = this._el("div", "sec-lbl", tr.sec_telemetry);
    const labBox = this._el("div", "card-box");
    this._els.labPre = this._el("pre", "telem", "Waiting for telemetry snapshot...");
    labBox.appendChild(this._els.labPre);
    this._els.btnExport = this._el("button", "", tr.btn_export);
    this._els.btnExport.addEventListener("click", () => this._downloadDiagnostics());
    pLab.append(this._els.lblTelem, labBox, this._els.btnExport);
    card.appendChild(pLab);

    // 11-Step Wizard Panel
    const pWiz = this._el("div", "");
    pWiz.hidden = true;
    this._els.lblWizard = this._el("div", "sec-lbl", tr.sec_wizard);
    const wizBox = this._el("div", "card-box");
    this._els.wizTitle = this._el("div", "wiz-title", "");
    this._els.wizBody = this._el("div", "sub", "");
    this._els.audioNote = this._el("div", "sub", tr.audio_note);
    this._els.audioNote.style.marginTop = "8px";
    wizBox.append(this._els.wizTitle, this._els.wizBody, this._els.audioNote);
    const wizNav = this._el("div", "row");
    this._els.btnWizPrev = this._el("button", "", tr.wizard_prev);
    this._els.btnWizPrev.addEventListener("click", () => {
      this._wizardIdx = Math.max(0, this._wizardIdx - 1);
      this._renderWizard();
    });
    this._els.wizProgress = this._el("span", "sub", "1 / 11");
    this._els.wizProgress.style.alignSelf = "center";
    this._els.btnWizNext = this._el("button", "active", tr.wizard_next);
    this._els.btnWizNext.addEventListener("click", () => {
      this._wizardIdx = Math.min(10, this._wizardIdx + 1);
      this._renderWizard();
    });
    wizNav.append(this._els.btnWizPrev, this._els.wizProgress, this._els.btnWizNext);
    pWiz.append(this._els.lblWizard, wizBox, wizNav);
    card.appendChild(pWiz);

    this._els.panels = { simple: pSimple, layout: pLayout, advanced: pAdv, lab: pLab, wizard: pWiz };
    this._renderWizard();
    root.appendChild(card);
  }

  async _resetDefaults() {
    if (this._entities.intensity_number) await this._callEntityService("number", "set_value", this._entities.intensity_number, "Intensity", { value: 95 });
    if (this._entities.contrast_number) await this._callEntityService("number", "set_value", this._entities.contrast_number, "Brightness Contrast", { value: 100 });
    if (this._entities.speed_number) await this._callEntityService("number", "set_value", this._entities.speed_number, "Speed", { value: 1.0 });
    if (this._entities.sync_offset_number) await this._callEntityService("number", "set_value", this._entities.sync_offset_number, "Music Sync", { value: 0 });
    if (this._entities.perf_profile_select) await this._callEntityService("select", "select_option", this._entities.perf_profile_select, "Performance Profile", { option: "adaptive" });
  }

  async _downloadDiagnostics() {
    if (!this._hass?.connection) {
      this._setError("Problem: HA WebSocket offline. Cause: connection closed. Fix: reload the dashboard while logged in as admin.");
      return;
    }
    try {
      const data = await this._hass.connection.sendMessagePromise({ type: "ai_music_lights/export_diagnostics" });
      const blob = new Blob([buildAnonymizedExportBlob(data)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "lumenforge-diagnostics-anonymized.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      this._setError("");
    } catch (err) {
      const detail = err?.message || String(err || "unknown");
      this._setError(`Problem: Export failed (${detail}). Cause: admin session required. Fix: sign in as an HA administrator.`);
    }
  }

  _makeMetric(parent, label) {
    const box = this._el("div", "metric");
    const val = this._el("div", "metric-val", "--");
    const lbl = this._el("div", "metric-lbl", label);
    box.append(val, lbl);
    parent.appendChild(box);
    return val;
  }

  _makeSlider(parent, label, min, max, step, unit, getEntityId, friendlyName) {
    const row = this._el("div", "slider-row");
    const lbl = this._el("span", "", label);
    const input = document.createElement("input");
    input.type = "range";
    input.setAttribute("aria-label", label);
    input.min = String(min);
    input.max = String(max);
    input.step = String(step);
    const valLbl = this._el("span", "", "--");
    input.addEventListener("change", () => {
      const n = Number(input.value);
      if (!Number.isFinite(n)) return;
      const clamped = Math.max(min, Math.min(max, n));
      this._callEntityService("number", "set_value", getEntityId(), friendlyName, { value: clamped });
    });
    input.addEventListener("input", () => {
      valLbl.textContent = `${input.value}${unit}`;
    });
    row.append(lbl, input, valLbl);
    parent.appendChild(row);
    return { input, valLbl, unit, label: lbl };
  }

  async _callEntityService(domain, service, entityId, friendlyName, extraData) {
    if (!this._hass) {
      this._setError("Problem: Home Assistant connection not ready. Cause: page initializing. Fix: wait 2 seconds and retry.");
      return;
    }
    if (!entityId) {
      this._setError(`Problem: '${friendlyName}' entity missing. Cause: integration not configured. Fix: Settings -> Devices & Services -> LumenForge.`);
      return;
    }
    if (typeof entityId !== "string" || !VALID_ENTITY_RE.test(entityId) || !entityId.startsWith(`${domain}.`) || !isLumenForgeEntityId(entityId)) {
      this._setError(`Problem: Blocked invalid entity target for '${friendlyName}'.`);
      return;
    }
    try {
      await this._hass.callService(domain, service, { entity_id: entityId, ...extraData });
      this._setError("");
    } catch (err) {
      const detail = err?.message || String(err || "unknown error");
      this._setError(`Problem: Action '${friendlyName}' failed (${detail}). Cause: permission or unavailable backend. Fix: verify admin role and integration health.`);
    }
  }

  _toggleSwitch(entityId, friendlyName) {
    if (!this._hass || !entityId) {
      this._callEntityService("switch", "toggle", entityId, friendlyName, {});
      return;
    }
    const st = getOwnState(this._hass.states, entityId);
    const svc = st && st.state === "on" ? "turn_off" : "turn_on";
    this._callEntityService("switch", svc, entityId, friendlyName, {});
  }

  _masterState() {
    return getOwnState(this._hass?.states, this._entities.master_switch)?.state;
  }

  _syncMasterControl() {
    const tr = getLocalizedStrings(this._lang);
    const state = this._masterState();
    this._els.btnMaster.textContent = state === "off" ? tr.btn_start : tr.btn_stop_show;
    this._els.btnMaster.classList.toggle("active", state === "on");
  }

  async _setMasterEnabled(enabled) {
    if (!this._hass) return;
    try {
      await this._hass.callService("ai_music_lights", enabled ? "enable" : "disable");
      if (!enabled) this._stopAudioCapture();
      this._setError("");
    } catch (err) {
      const detail = err?.message || String(err);
      this._setError(`${getLocalizedStrings(this._lang)[enabled ? "btn_start" : "btn_stop_show"]}: ${detail}`);
    }
  }

  _syncFromHass() {
    if (!this._hass || !this._built) return;
    const s = this._hass.states || {};
    this._entities = discoverLumenForgeEntities(s, this._config.entities || {});
    this._syncMasterControl();

    if (!this._entities.master_switch && !this._entities.status_sensor) {
      this._setError("Problem: LumenForge entities not found. Cause: integration not added. Fix: Settings -> Devices & Services -> Add Integration -> LumenForge.");
      return;
    }

    const isAdmin = this._hass?.user?.is_admin === true;
    const showOn = Boolean(this._entities.live_show_switch && getOwnState(s, this._entities.live_show_switch)?.state === "on");
    this._els.btnShow.classList.toggle("active", showOn);
    const guard = getOwnState(s, this._entities.guard_switch);
    this._els.btnGuard.hidden = !guard;
    this._els.btnGuard.disabled = !guard || !["on", "off"].includes(guard.state) || !isAdmin;
    this._els.btnGuard.classList.toggle("active", guard?.state === "on");
    this._els.btnGuard.setAttribute("aria-pressed", String(guard?.state === "on"));

    const eff = this._entities.effect_select ? getOwnState(s, this._entities.effect_select)?.state : null;
    for (const [id, btn] of Object.entries(this._els.effectBtns)) btn.classList.toggle("active", id === eff);

    const pal = this._entities.palette_select ? getOwnState(s, this._entities.palette_select)?.state : null;
    for (const [id, btn] of Object.entries(this._els.paletteBtns)) btn.classList.toggle("active", id === pal);

    const sp = this._entities.spatial_mode_select
      ? getOwnState(s, this._entities.spatial_mode_select)?.state
      : this._lastTelemetry?.spatial_mode || null;
    for (const [id, btn] of Object.entries(this._els.spatialBtns || {})) btn.classList.toggle("active", id === sp);

    const prof = this._entities.perf_profile_select ? getOwnState(s, this._entities.perf_profile_select)?.state : null;
    for (const [id, btn] of Object.entries(this._els.profileBtns)) btn.classList.toggle("active", id === prof);

    if (this._entities.intensity_number) this._syncSlider(this._els.slIntensity, getOwnState(s, this._entities.intensity_number)?.state);
    const contrastState = getOwnState(s, this._entities.contrast_number)?.state;
    this._els.slContrast.input.disabled = !isAdmin
      || contrastState == null || !Number.isFinite(Number(contrastState));
    if (!this._els.slContrast.input.disabled) this._syncSlider(this._els.slContrast, contrastState);
    if (this._entities.speed_number) this._syncSlider(this._els.slSpeed, getOwnState(s, this._entities.speed_number)?.state);
    if (this._entities.budget_number) this._syncSlider(this._els.slBudget, getOwnState(s, this._entities.budget_number)?.state);
    if (this._entities.sync_offset_number) this._syncSlider(this._els.slSync, getOwnState(s, this._entities.sync_offset_number)?.state);

    const status = this._entities.status_sensor ? getOwnState(s, this._entities.status_sensor) : null;
    if (status) {
      const a = status.attributes || {};
      this._els.subtitle.textContent = `${status.state} | ${a.ai_mode || "local"} | ${a.audio_source || "none"}`;
      const preempted = Boolean(a.security_preempted || this._lastTelemetry?.security_preempted);
      this._applySecurityPreemption(preempted);
    }
  }

  _applySecurityPreemption(preempted) {
    this._securityPreempted = Boolean(preempted);
    if (this._els.nixBanner) {
      this._els.nixBanner.className = this._securityPreempted ? "banner nixsoc" : "banner";
    }
    if (this._els.btnTabAudio) this._els.btnTabAudio.disabled = this._securityPreempted;
    if (this._els.btnMicAudio) this._els.btnMicAudio.disabled = this._securityPreempted;
    if (this._securityPreempted && this._audioSourceMode !== "none") {
      this._stopAudioCapture();
    }
  }

  _syncSlider(sl, rawVal) {
    if (rawVal === undefined || rawVal === "unknown" || rawVal === "unavailable") return;
    if (this.shadowRoot?.activeElement !== sl.input) {
      sl.input.value = String(rawVal);
      sl.valLbl.textContent = `${rawVal}${sl.unit}`;
    }
  }

  _startTelemetryPoll() {
    if (this._telemetryTimer || this._hass?.user?.is_admin !== true ||
        (this._rejectedTelemetryConnection && this._rejectedTelemetryConnection === this._hass?.connection)) return;
    this._telemetryTimer = setInterval(async () => {
      const connection = this._hass?.connection;
      const timer = this._telemetryTimer;
      if (!this._visible || !connection || this._telemetryPending) return;
      this._telemetryPending = true;
      try {
        const t = await connection.sendMessagePromise({ type: "ai_music_lights/telemetry" });
        if (t && this._built && timer === this._telemetryTimer) {
          this._lastTelemetry = t;
          const p50 = t.ha_call_latency_p50_ms ?? t.avg_rtt_ms;
          const p95 = t.ha_call_latency_p95_ms ?? p50;
          this._els.mRtt.textContent = p50 !== undefined ? `${p50}/${p95} ms` : "--";
          this._els.mHz.textContent = `${t.actual_tx_rate_hz ?? 0} TX/s`;
          this._els.mDelta.textContent = `${t.delta_savings_pct ?? 0}%`;
          this._els.mBpm.textContent = t.bpm ? `${t.bpm} BPM` : "--";
          this._applySecurityPreemption(Boolean(t.security_preempted));
          const tr = getLocalizedStrings(this._lang);
          const rooms = t.ha_room_count === undefined ? "" :
            `${tr.rooms} ${t.ha_room_count} | ${tr.unassigned_lights} ${t.unassigned_light_count} | `;
          const safeCap = t.effective_budget_cmd_s !== undefined ? ` | Safe cap: ${t.effective_budget_cmd_s} cmd/s` : "";
          this._els.roomPreview.textContent =
            `${rooms}Lights: ${t.online_lights ?? 0}/${t.total_lights ?? 0} | Mode: ${t.spatial_mode || "ordered"} | Transport: ${t.matter_native?.mode_active || "universal"}${safeCap} | Suppress: ${t.render_optimizer?.suppression_pct ?? 0}%`;
          if (!this._layoutDirty) {
            this._syncLayoutDraftFromTelemetry();
            if (this._activeTier === "layout") this._renderLayoutEditor();
          }
          if (this._activeTier === "lab") {
            this._els.labPre.textContent = JSON.stringify(
              {
                effect: t.effect,
                spatial_mode: t.spatial_mode,
                budget_cmd_s: t.budget_cmd_s,
                effective_budget_cmd_s: t.effective_budget_cmd_s,
                bpm: t.bpm,
                clock: t.clock,
                render_optimizer: t.render_optimizer,
                matter_native: t.matter_native,
                groupcast: t.groupcast,
                adaptive: t.adaptive,
              },
              null,
              2
            );
          }
        }
      } catch (err) {
        if (err?.code === "unauthorized" && timer === this._telemetryTimer) {
          this._rejectedTelemetryConnection = connection;
          this._stopTelemetryPoll();
          this._setError("Problem: Telemetry blocked. Cause: non-admin user. Fix: use Simple audio streaming or log in as HA admin for Laboratory metrics.");
        }
      } finally {
        this._telemetryPending = false;
      }
    }, 1500);
  }

  _sanitizeLayoutObject(layout) {
    if (!layout || typeof layout !== "object" || !Array.isArray(layout.lights)) return null;
    const lights = [];
    for (const item of layout.lights.slice(0, 256)) {
      if (!item || typeof item !== "object") continue;
      const eid = typeof item.entity_id === "string" ? item.entity_id.trim() : "";
      if (!VALID_LIGHT_RE.test(eid)) continue;
      lights.push({
        entity_id: eid,
        name: sanitizeLabel(typeof item.name === "string" ? item.name : eid, 64) || eid,
        group: sanitizeLabel(typeof item.group === "string" ? item.group : "", 32),
        available: Boolean(item.available),
        circuit_open: Boolean(item.circuit_open),
        warming_up: Boolean(item.warming_up),
        in_cooldown: Boolean(item.in_cooldown),
      });
    }
    const groupOrder = Array.isArray(layout.group_order)
      ? layout.group_order
          .filter((g) => typeof g === "string")
          .map((g) => sanitizeLabel(g, 32))
          .filter(Boolean)
          .slice(0, 16)
      : [];
    return { lights, group_order: groupOrder };
  }

  _syncLayoutDraftFromTelemetry() {
    const clean = this._sanitizeLayoutObject(this._lastTelemetry?.light_layout);
    if (!clean) return;
    this._layoutDraft = clean;
  }

  _recomputeDraftGroupOrder() {
    if (!this._layoutDraft) return;
    const active = [];
    for (const item of this._layoutDraft.lights) {
      const g = String(item.group || "").trim();
      if (g && !active.includes(g)) active.push(g);
    }
    const nextOrder = this._layoutDraft.group_order.filter((g) => active.includes(g));
    for (const g of active) {
      if (!nextOrder.includes(g)) nextOrder.push(g);
    }
    this._layoutDraft.group_order = nextOrder;
  }

  _renderLayoutEditor() {
    if (!this._built || !this._els.layoutListBox) return;
    const tr = getLocalizedStrings(this._lang);
    const box = this._els.layoutListBox;
    while (box.firstChild) box.removeChild(box.firstChild);

    if (!this._layoutDraft) this._syncLayoutDraftFromTelemetry();
    const draft = this._layoutDraft;
    if (!draft || draft.lights.length === 0) {
      box.appendChild(this._el("div", "sub", "Waiting for light list from Home Assistant..."));
      return;
    }

    draft.lights.forEach((item, idx) => {
      const row = this._el("div", "layout-row");
      const badge = this._el("span", "pos-badge", `#${idx + 1}`);
      const dotClass = !item.available ? "dot off" : (item.circuit_open || item.warming_up || item.in_cooldown ? "dot warn" : "dot ok");
      const dot = this._el("span", dotClass);
      dot.title = !item.available
        ? "Offline"
        : item.warming_up
          ? "Warmup (15s)"
          : item.circuit_open
            ? "Circuit breaker"
            : item.in_cooldown
              ? "Thermal cooldown (0.75 Hz)"
              : "Online";
      const nameLbl = this._el("span", "", item.name);
      nameLbl.style.overflow = "hidden";
      nameLbl.style.textOverflow = "ellipsis";
      nameLbl.style.whiteSpace = "nowrap";
      nameLbl.title = item.entity_id;

      const grpInput = document.createElement("input");
      grpInput.type = "text";
      grpInput.className = "grp-input";
      grpInput.maxLength = 32;
      grpInput.placeholder = tr.group_placeholder;
      grpInput.value = item.group || "";
      grpInput.setAttribute("aria-label", `${item.name} group`);
      grpInput.addEventListener("input", () => {
        item.group = grpInput.value;
        this._layoutDirty = true;
        this._recomputeDraftGroupOrder();
        this._renderGroupOrderChips();
      });

      const moveBox = this._el("div", "mini-btns");
      const upBtn = this._el("button", "mini-btn", "▲");
      upBtn.disabled = idx === 0;
      upBtn.setAttribute("aria-label", `Move ${item.name} up`);
      upBtn.addEventListener("click", () => {
        if (idx <= 0) return;
        const tmp = draft.lights[idx - 1];
        draft.lights[idx - 1] = draft.lights[idx];
        draft.lights[idx] = tmp;
        this._layoutDirty = true;
        this._renderLayoutEditor();
      });
      const dnBtn = this._el("button", "mini-btn", "▼");
      dnBtn.disabled = idx === draft.lights.length - 1;
      dnBtn.setAttribute("aria-label", `Move ${item.name} down`);
      dnBtn.addEventListener("click", () => {
        if (idx >= draft.lights.length - 1) return;
        const tmp = draft.lights[idx + 1];
        draft.lights[idx + 1] = draft.lights[idx];
        draft.lights[idx] = tmp;
        this._layoutDirty = true;
        this._renderLayoutEditor();
      });
      moveBox.append(upBtn, dnBtn);
      row.append(badge, dot, nameLbl, grpInput, moveBox);
      box.appendChild(row);
    });

    this._recomputeDraftGroupOrder();
    this._renderGroupOrderChips();
    if (this._layoutStatus) {
      this._els.layoutStatusBanner.textContent = this._layoutStatus;
      this._els.layoutStatusBanner.className = "banner ok";
    } else {
      this._els.layoutStatusBanner.textContent = "";
      this._els.layoutStatusBanner.className = "banner";
    }
  }

  _renderGroupOrderChips() {
    const row = this._els.groupOrderRow;
    if (!row || !this._layoutDraft) return;
    while (row.firstChild) row.removeChild(row.firstChild);
    const groups = this._layoutDraft.group_order || [];
    if (groups.length === 0) {
      row.appendChild(this._el("span", "sub", "—"));
      return;
    }
    groups.forEach((grp, idx) => {
      const chip = this._el("span", "grp-chip");
      const leftBtn = this._el("button", "mini-btn", "◀");
      leftBtn.disabled = idx === 0;
      leftBtn.addEventListener("click", () => {
        if (idx <= 0) return;
        const tmp = groups[idx - 1];
        groups[idx - 1] = groups[idx];
        groups[idx] = tmp;
        this._layoutDirty = true;
        this._renderGroupOrderChips();
      });
      const rightBtn = this._el("button", "mini-btn", "▶");
      rightBtn.disabled = idx === groups.length - 1;
      rightBtn.addEventListener("click", () => {
        if (idx >= groups.length - 1) return;
        const tmp = groups[idx + 1];
        groups[idx + 1] = groups[idx];
        groups[idx] = tmp;
        this._layoutDirty = true;
        this._renderGroupOrderChips();
      });
      const lbl = this._el("span", "", `${idx + 1}. ${grp}`);
      chip.append(leftBtn, lbl, rightBtn);
      row.appendChild(chip);
    });
  }

  async _saveLayoutDraft() {
    if (!this._hass?.connection || !this._layoutDraft) {
      this._setError("Problem: HA WebSocket offline. Cause: connection closed. Fix: reload the dashboard as admin.");
      return;
    }
    const tr = getLocalizedStrings(this._lang);
    const lightOrder = [];
    const lightGroups = Object.create(null);
    const distinctGroups = new Set();
    for (const item of this._layoutDraft.lights.slice(0, 64)) {
      if (!VALID_LIGHT_RE.test(item.entity_id)) continue;
      lightOrder.push(item.entity_id);
      const g = sanitizeLabel(item.group, 32);
      if (g) {
        if (!distinctGroups.has(g) && distinctGroups.size >= 16) {
          this._setError("Problem: At most 16 distinct light groups are allowed.");
          return;
        }
        distinctGroups.add(g);
        lightGroups[item.entity_id] = g;
      }
      item.group = g;
    }
    this._recomputeDraftGroupOrder();
    try {
      const updated = await this._hass.connection.sendMessagePromise({
        type: "ai_music_lights/set_light_layout",
        light_order: lightOrder,
        light_groups: lightGroups,
        group_order: this._layoutDraft.group_order.slice(0, 16),
      });
      this._layoutDirty = false;
      const validUpdated = this._sanitizeLayoutObject(updated);
      if (this._lastTelemetry && validUpdated) this._lastTelemetry.light_layout = validUpdated;
      this._syncLayoutDraftFromTelemetry();
      this._layoutStatus = tr.layout_saved;
      this._setError("");
      this._renderLayoutEditor();
    } catch (err) {
      const detail = err?.message || String(err || "unknown");
      this._setError(`Problem: Failed to save layout (${detail}). Cause: admin role or validation error. Fix: sign in as HA admin.`);
    }
  }

  _stopTelemetryPoll() {
    if (this._telemetryTimer) {
      clearInterval(this._telemetryTimer);
      this._telemetryTimer = null;
    }
  }

  async _startTabCapture() {
    if (this._securityPreempted) {
      this._setError("Security alert active: audio capture is disabled until cleared.");
      return;
    }
    this._stopAudioCapture();
    this._sessionId = generateSessionId();
    this._frameSeq = 0;
    const request = this._captureRequest;
    if (!navigator.mediaDevices?.getDisplayMedia) {
      this._setError("Problem: Tab capture unsupported here. Cause: mobile/WebView browser limitation. Fix: use desktop Chromium or linux_audio_bridge.py.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({ audio: true, video: true });
      if (request !== this._captureRequest || this._securityPreempted) {
        for (const track of stream.getTracks()) track.stop();
        return;
      }
      for (const vt of stream.getVideoTracks()) {
        vt.stop();
        stream.removeTrack(vt);
      }
      if (stream.getAudioTracks().length === 0) {
        for (const track of stream.getTracks()) track.stop();
        this._setError("Problem: No audio track shared. Cause: 'Share audio' toggle was left off. Fix: retry and tick 'Also share tab/system audio'.");
        return;
      }
      this._setError("");
      await this._attachDspStream(stream, "tab");
    } catch (err) {
      if (request !== this._captureRequest) return;
      this._stopAudioCapture();
      this._setError(`Problem: Tab capture cancelled (${err?.message || "denied"}). Cause: permission prompt dismissed. Fix: retry and confirm audio share.`);
    }
  }

  async _startMicCapture() {
    if (this._securityPreempted) {
      this._setError("Security alert active: microphone capture is disabled until cleared.");
      return;
    }
    this._stopAudioCapture();
    this._sessionId = generateSessionId();
    this._frameSeq = 0;
    const request = this._captureRequest;
    if (!navigator.mediaDevices?.getUserMedia) {
      this._setError("Problem: Microphone API unavailable. Cause: insecure HTTP context. Fix: access Home Assistant over HTTPS or Tailscale.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
      if (request !== this._captureRequest || this._securityPreempted) {
        for (const track of stream.getTracks()) track.stop();
        return;
      }
      this._setError("");
      await this._attachDspStream(stream, "mic");
    } catch (err) {
      if (request !== this._captureRequest) return;
      this._stopAudioCapture();
      this._setError(`Problem: Mic capture failed (${err?.message || "permission denied"}). Cause: browser blocked mic access. Fix: allow microphone in site permissions.`);
    }
  }

  async _attachDspStream(stream, mode) {
    this._mediaStream = stream;
    this._audioSourceMode = mode;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const context = new AudioCtx();
    this._audioCtx = context;
    const src = context.createMediaStreamSource(stream);
    this._mediaSource = src;

    this._els.btnStopAudio.style.display = "inline-block";
    this._els.btnTabAudio.classList.toggle("active", mode === "tab");
    this._els.btnMicAudio.classList.toggle("active", mode === "mic");
    this._els.micBanner.className = mode === "mic" ? "banner mic" : "banner";

    for (const track of stream.getAudioTracks()) {
      track.addEventListener("ended", () => {
        if (this._mediaStream === stream) this._stopAudioCapture();
      }, { once: true });
    }

    if (context.audioWorklet && typeof AudioWorkletNode !== "undefined") {
      try {
        await context.audioWorklet.addModule(WORKLET_URL);
        if (this._audioCtx !== context) return;
        const worklet = new AudioWorkletNode(context, "lumen-dsp-worklet");
        worklet.onprocessorerror = () => {
          if (this._workletNode === worklet) {
            this._stopAudioCapture();
            this._setError("Problem: Audio DSP processor stopped unexpectedly. Capture terminated.");
          }
        };
        worklet.port.onmessage = (ev) => {
          if (!ev?.data || this._audioCtx !== context) return;
          if (ev.data.type === "processor_error") {
            this._stopAudioCapture();
            this._setError("Problem: Audio DSP processor encountered an error. Capture terminated.");
            return;
          }
          this._sendDspTelemetry(ev.data);
        };
        src.connect(worklet);
        this._workletNode = worklet;
        return;
      } catch (_err) {
        // Automatic fallback below
      }
    }

    if (this._audioCtx !== context) return;
    this._analyser = context.createAnalyser();
    this._analyser.fftSize = 2048;
    this._analyser.smoothingTimeConstant = 0.55;
    src.connect(this._analyser);

    const binCount = this._analyser.frequencyBinCount;
    const bins = new Uint8Array(binCount);
    this._prevSpectrum = new Float32Array(binCount);
    this._dspTimer = setInterval(() => this._processDspFrame(bins), 66);
  }

  _stopAudioCapture() {
    this._captureRequest += 1;
    if (this._dspTimer) {
      clearInterval(this._dspTimer);
      this._dspTimer = null;
    }
    if (this._mediaSource) {
      try {
        this._mediaSource.disconnect();
      } catch (_e) {}
      this._mediaSource = null;
    }
    if (this._workletNode) {
      try {
        this._workletNode.port.postMessage({ type: "stop" });
        this._workletNode.port.onmessage = null;
        this._workletNode.port.close();
        this._workletNode.disconnect();
      } catch (_e) {}
      this._workletNode = null;
    }
    if (this._mediaStream) {
      for (const tr of this._mediaStream.getTracks()) tr.stop();
      this._mediaStream = null;
    }
    if (this._audioCtx) {
      this._audioCtx.close().catch(() => {});
      this._audioCtx = null;
    }
    if (this._prevSpectrum) {
      this._prevSpectrum.fill(0);
      this._prevSpectrum = null;
    }
    this._analyser = null;
    this._fluxHistory = [];
    this._beatTimestamps = [];
    this._lastBeatTime = 0;
    this._beatInBar = 0;
    this._bpm = 124;
    this._audioInFlight = 0;
    this._audioConsecutiveErrors = 0;
    this._audioSourceMode = "none";
    this._quietSince = null;
    this._bands = { bass: 0, mid: 0, high: 0, energy: 0, beat: false };
    if (this._built) {
      this._els.btnStopAudio.style.display = "none";
      this._els.btnTabAudio.classList.remove("active");
      this._els.btnMicAudio.classList.remove("active");
      this._els.micBanner.className = "banner";
    }
  }

  _sendDspTelemetry(res) {
    if (!this._hass?.connection || this._audioSourceMode === "none" || this._securityPreempted) return;
    if (this._audioInFlight >= 2 && !res.beat && !res.downbeat) return;
    const now = performance.now();
    const bass = clampFinite(res.bass, 0, 1, 0);
    const mid = clampFinite(res.mid, 0, 1, 0);
    const high = clampFinite(res.high, 0, 1, 0);
    const energy = clampFinite(res.energy, 0, 1, 0);
    this._bands = { bass, mid, high, energy, beat: Boolean(res.beat) };

    if (this._frameSeq >= 1_999_000_000) {
      this._sessionId = generateSessionId();
      this._frameSeq = 0;
    }
    this._frameSeq += 1;
    const payload = {
      type: "ai_music_lights/audio_frame",
      bass: Number(bass.toFixed(3)),
      mid: Number(mid.toFixed(3)),
      high: Number(high.toFixed(3)),
      energy: Number(energy.toFixed(3)),
      beat: Boolean(res.beat),
      bpm: Number(clampFinite(res.bpm, 40, 240, 122).toFixed(1)),
      next_beat_ms: Math.round(clampFinite(res.next_beat_ms, 0, 2000, 0)),
      source: this._audioSourceMode,
      source_ts_ms: Math.round(clampFinite(now, 0, 1e14, 0)),
      seq: this._frameSeq,
      session_id: this._sessionId,
      confidence: Number(clampFinite(res.bpm_confidence, 0, 1, 0).toFixed(3)),
    };
    if (res.beat_phase !== undefined) {
      payload.beat_phase = Number(clampFinite(res.beat_phase, 0, 1, 0).toFixed(4));
      payload.downbeat = Boolean(res.downbeat);
      payload.beat_in_bar = Math.max(0, Math.min(3, Math.trunc(clampFinite(res.beat_in_bar, 0, 3, 0))));
      payload.onset_strength = Number(clampFinite(res.onset_strength, 0, 1, 0).toFixed(3));
      payload.spectral_centroid = Number(clampFinite(res.spectral_centroid, 0, 1, 0).toFixed(3));
      payload.spectral_rolloff = Number(clampFinite(res.spectral_rolloff, 0, 1, 0).toFixed(3));
      payload.harmonic_change = Number(clampFinite(res.harmonic_change, 0, 1, 0).toFixed(3));
      payload.dominant_chroma = Math.max(0, Math.min(11, Math.trunc(clampFinite(res.dominant_chroma, 0, 11, 0))));
      payload.section_change = Number(clampFinite(res.section_change, 0, 1, 0).toFixed(3));
      payload.is_silent = Boolean(res.is_silent);
      payload.loudness = Number(clampFinite(res.loudness, 0, 1, 0).toFixed(3));
    }

    const request = this._captureRequest;
    this._audioInFlight += 1;
    this._hass.connection.sendMessagePromise(payload).then(() => {
      if (request === this._captureRequest) this._audioConsecutiveErrors = 0;
    }).catch((err) => {
      if (request !== this._captureRequest) return;
      if (err?.code === "unauthorized") {
        this._setError("Problem: Audio telemetry rejected. Cause: user lacks permission. Fix: add this user ID to LumenForge 'audio_allowed_users'.");
        this._stopAudioCapture();
        return;
      }
      this._audioConsecutiveErrors += 1;
      if (this._audioConsecutiveErrors >= 10) {
        this._setError("Problem: Audio telemetry failed repeatedly. Capture stopped.");
        this._stopAudioCapture();
      }
    }).finally(() => {
      if (request === this._captureRequest && this._audioInFlight > 0) this._audioInFlight -= 1;
    });
  }

  _processDspFrame(bins) {
    if (!this._analyser || !this._hass?.connection || !this._audioCtx) return;
    this._analyser.getByteFrequencyData(bins);

    const { bass, mid, high, energy, flux } = computeSpectrumFeatures(
      bins,
      this._prevSpectrum,
      this._audioCtx.sampleRate,
      this._analyser.fftSize
    );

    this._fluxHistory.push(flux);
    if (this._fluxHistory.length > 24) this._fluxHistory.shift();
    const meanFlux = this._fluxHistory.reduce((a, b) => a + b, 0) / this._fluxHistory.length;

    const now = performance.now();
    const onsetRatio = meanFlux > 1e-4 ? flux / meanFlux : 0;
    const onsetStrength = Math.max(0, Math.min(1, (onsetRatio - 1.1) * 0.85));
    const beat = flux > Math.max(0.035, meanFlux * 1.55) && now - this._lastBeatTime > 220;
    if (beat) {
      this._lastBeatTime = now;
      this._beatInBar = (this._beatInBar + 1) % 4;
      this._beatTimestamps.push(now);
      if (this._beatTimestamps.length > 8) this._beatTimestamps.shift();
      if (this._beatTimestamps.length >= 3) {
        const span = this._beatTimestamps[this._beatTimestamps.length - 1] - this._beatTimestamps[0];
        const avgInterval = span / (this._beatTimestamps.length - 1);
        if (avgInterval >= 250 && avgInterval <= 1500) {
          this._bpm = Math.max(40, Math.min(240, Math.round(60000 / avgInterval)));
        }
      }
    }

    this._quietSince = energy < 0.02 ? this._quietSince ?? now : null;
    const beatIntervalMs = 60000 / Math.max(60, this._bpm);
    const elapsedSinceBeat = Math.max(0, now - this._lastBeatTime);
    const beatPhase = (elapsedSinceBeat % beatIntervalMs) / beatIntervalMs;
    const nextBeatMs = Math.max(0, Math.min(2000, beatIntervalMs - (elapsedSinceBeat % beatIntervalMs)));
    this._sendDspTelemetry({
      bass,
      mid,
      high,
      energy,
      beat,
      downbeat: beat && this._beatInBar === 0,
      beat_in_bar: this._beatInBar,
      beat_phase: Number(beatPhase.toFixed(4)),
      onset_strength: Number(onsetStrength.toFixed(3)),
      loudness: energy,
      is_silent: this._quietSince !== null && now - this._quietSince >= 850,
      bpm: this._bpm,
      next_beat_ms: nextBeatMs,
      bpm_confidence: this._beatTimestamps.length >= 3 ? 0.65 : 0.0,
    });
  }

  _startCanvasLoop() {
    if (this._rafId) return;
    const draw = () => {
      if (!this._visible) {
        this._rafId = null;
        return;
      }
      this._drawSpectrum();
      this._rafId = requestAnimationFrame(draw);
    };
    this._rafId = requestAnimationFrame(draw);
  }

  _stopCanvasLoop() {
    if (this._rafId) {
      cancelAnimationFrame(this._rafId);
      this._rafId = null;
    }
  }

  _drawSpectrum() {
    const canvas = this._els.canvas;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const { bass, mid, high, beat } = this._bands;
    const vals = [
      { v: bass, c: "#ff2d78" },
      { v: mid, c: "#00e5ff" },
      { v: high, c: "#a855f7" },
    ];
    const barW = (w - 80) / 3;
    vals.forEach((b, idx) => {
      const x = 12 + idx * (barW + 10);
      const bh = Math.max(4, b.v * (h - 14));
      ctx.fillStyle = b.c;
      ctx.fillRect(x, h - 6 - bh, barW, bh);
    });
    ctx.beginPath();
    ctx.arc(w - 28, h / 2, beat ? 14 : 8, 0, Math.PI * 2);
    ctx.fillStyle = beat ? "#22c55e" : "rgba(255,255,255,0.2)";
    ctx.fill();
  }
}

if (typeof customElements !== "undefined" && !customElements.get("ai-music-lights-card")) {
  customElements.define("ai-music-lights-card", AiMusicLightsCard);
}
if (typeof window !== "undefined") {
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === "ai-music-lights-card")) {
    window.customCards.push({
      type: "ai-music-lights-card",
      name: "LumenStudio — LumenForge Matter Hyper-Engine",
      description: "Zero-cloud local Web Audio DSP and Matter lighting controller.",
    });
  }
}
