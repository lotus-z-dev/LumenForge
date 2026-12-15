# LumenForge — Passation & Suivi de Projet (CONTEXTE.md)

- **Dépôt local :** `~/IA-DATA/ha-ai-lights` (`git@github.com:lotus-z-dev/LumenForge.git`)
- **Branche active :** `feat/nextgen-phases-2-4` (créée depuis `checkpoint/phase1-foundation` @ `b6b1633`; `main` @ `1c5ede1` intact)
- **Tags & Archive de secours :**
  - `backup/v2.0.0-pre-nextgen` (`1c5ede1`)
  - `checkpoint/phase1-foundation` (`b6b1633`)
  - `checkpoint/phase2-audio` (`a771f0c`)
  - `checkpoint/phase3-clock` (`c4b21d7`)
  - Archive vérifiée sur `crostini-brya` (`0600`) : `~/IA-DATA/staging/lumenforge-backup-v2.0.0-1c5ede1.tar.gz` (SHA-256 : `ef8ad3dc4211b740ccab4d8eeb153616cf3d8b7c3f0f5556b7b91a3a3aa3da8d`)
- **Version courante :** `2.4.0-dev` (Phases 1 à 4 complétées hors-ligne; en attente d'entrée en Phase 5 / vérification `matterjs-server` sur `nixcenter`)

## Etat vérifié (15 décembre 2026)

1. **Sécurité & Confidentialité (`PASS` hors-ligne) :**
   - `lumen_guard.py` : `PhotosensitiveGuard` centralisé non contournable (plafond strict `<= 2.5 Hz` sur les transitions lumineuses à fort contraste `>= 25%`).
   - `preemption.py` : politique strictement fail-closed si une entité de préemption configurée est `None`, `unknown`, `unavailable` ou incohérente (sans bloquer les installations sans NIX-SOC) ; blocage de restauration d'une ancienne scène après une alerte ; barrière d'annulation des appels en vol.
   - `director.py` : `ollama_enabled=False` par défaut (opt-in explicite), garde SSRF stricte (ports système/locaux bloqués, zéro userinfo/path/query, résolution DNS IP vérifiée loopback, plafond `65536` octets, `allow_redirects=False`), aucun BPM inventé par LLM.
   - `audio_ws.py` : ingestion audio ouverte aux administrateurs OU aux utilisateurs non-admin listés dans `audio_allowed_users` (moindre privilège), verrouillage d'événements `beat` sans perte sous plafond 20 Hz, rejet des rejeux `seq` par session.
   - `clients/linux_audio_bridge.py` : sélection stricte d'un monitor de sortie vérifié (`pactl` `.monitor` ou `pw-dump` `Audio/Sink` avec `--target` + `stream.capture.sink=true`), arrêt fail-closed si aucun monitor valide (zéro capture microphone accidentelle), client WebSocket RFC 6455 pur stdlib et FFT Radix-2 pur stdlib (zéro dépendance pip externe).

2. **Ordonnanceur, Métriques, Recorder & Frontend (`PASS` hors-ligne) :**
   - `scheduler.py` : boîtes `latest-wins` lues après acquisition du token bucket, échéances (`deadline`), générations et `session_id`, vrai AIMD individuel par ampoule, percentiles `P50/P95/P99` + jitter par ampoule, isolation des ampoules lentes, timeouts individuels en calibration.
   - `__init__.py` + `sensor.py`/`switch.py`/`select.py`/`number.py` : boucle à échéance monotone anti-dérive, suppression des attributs volatils sur `sensor.ai_music_lights_status` et déduplication des écritures d'état (0 écriture Recorder volatile en régime permanent).
   - `effects.py` + `media_watcher.py` + `www/ai-music-lights-card.js` : suppression des noms de pièces personnels et `entity_id` codés en dur, découverte dynamique des entités, calcul de bins adapté au `sampleRate` réel, vrai Spectral Flux multi-bins, bannière d'erreur explicite.

3. **Validation & Baseline (`SIMULATED_OFFLINE` uniquement — Phases 1 à 4) :**
   - `python3 -m unittest discover -s tests -v` : 28/28 PASS.
   - `node --check` sur `www/{lumen-dsp-core,lumen-dsp-worklet,ai-music-lights-card}.js` : PASS.
   - `node --test tests/test_card_dsp.mjs` : 4/4 PASS (parité Python/JS confirmée).
   - `python3 benchmarks/run_baseline.py` (`benchmarks/results/phase1_4_baseline_simulated.{json,csv,md}`) : 0% perte de beats à 25 Hz, 0% livraison de commandes périmées, 1.75 Hz <= 2.5 Hz plafond photosensible, 0 écriture Recorder volatile, `lumen_dsp_120bpm` à 1.087 ms/hop (`0.2 BPM` d'erreur, 0 faux beats vibrato), `lumen_clock_jitter` à `0.5 ms` d'erreur d'écart, `75.8%` de suppression prédictive imperceptible.
   - **Limitation restante :** aucune validation sur matériel réel Matter / `nixcenter` effectuée à ce stade (statut matériel réel : `UNKNOWN`).

4. **Phase 2 — Audio Intelligence (`v2.2.0-dev`, `PASS` hors-ligne simulé / `UNKNOWN` matériel réel) :**
   - `lumen_dsp.py` + `www/lumen-dsp-core.js` + `www/lumen-dsp-worklet.js` : moteur DSP causal sans dépendances tierces (FFT Radix-2 + fenêtre de Hann avec tables précalculées, bancs Mel 24 bandes, SuperFlux multi-trames anti-vibrato, centroïde/rolloff/chroma/nouveauté structurelle, plancher de bruit adaptatif et détection silence `0.9 s`, autocorrélation + PLL NeuralBeat `60..190 BPM`).
   - `audio_ws.py` + `effects.py` : extension stricte de `AudioFrame` (`beat_phase`, `downbeat`, `beat_in_bar`, `onset_strength`, `spectral_*`, `harmonic_change`, `dominant_chroma`, `section_change`, `is_silent`, `loudness`) et verrouillage sans perte des `beat` et `downbeat` sous plafond 20 Hz.
   - `clients/linux_audio_bridge.py` + `www/ai-music-lights-card.js` : pont Linux et carte Lovelace unifiés sur `LumenDspEngine` (`AudioWorkletNode` hors thread UI avec repli automatique `AnalyserNode`).

5. **Phase 3 — Temporal Engine (`v2.3.0-dev`, `PASS` hors-ligne simulé / `UNKNOWN` matériel réel) :**
   - `lumen_clock.py` : référence temporelle monotone `LumenClock`, estimateur d'écart/dérive NTP minimum-delay (ppM borné, réinitialisation automatique sur changement de session/discontinuité `> 500 ms`/silence `> 1.5 s`, rejet des trames tardives), modèle explicite des 6 étages de latence + réglage utilisateur `[-250, +250] ms`.
   - `number.py`, `config_flow.py`, `translations/{en,fr}.json`, `__init__.py`, `www/ai-music-lights-card.js` : entité `Music Sync Offset` et curseur accessible dans la carte.

6. **Phase 4 — Adaptive Rendering (`v2.4.0-dev`, `PASS` hors-ligne simulé / `UNKNOWN` matériel réel) :**
   - `lumen_render.py` : colorimétrie perceptuelle OKLab/OKLCH exacte + `gamut_clip_oklch` sRGB strict + `oklch_to_xy` D65 + courbe de luminance perceptuelle, `VirtualCanvas` 2D agnostique, nouveaux effets musicaux (`ambient_flow`, `harmonic_flow`, `chill`, `jazz_lounge`, `classical`, `electronic`, `immersive_room`, `custom_choreography`) et repli doux sans flashs en silence ou confiance rythmique faible (`< 0.25`).
   - `lumen_predict.py` : `PredictiveTransitionOptimizer` (filtrage des variations imperceptibles `delta_E < 0.015` et quantification des transitions matérielles Matter au dixième de seconde `0.1 s`), tout en maintenant `PhotosensitiveGuard` 100% non contournable.

## Prochaines étapes prioritaires

1. Phase 5 — Matter Native Mode (vérification de `matterjs-server` et Home Assistant sur `nixcenter` après bascule tailnet et accord explicite de Maître, évaluation de mise à jour pour support Groupcast).
2. Phase 6 — Groupcast (après inspection de la version réelle de `matterjs-server`).
