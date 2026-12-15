# LumenForge — Passation & Suivi de Projet (CONTEXTE.md)

- **Dépôt local :** `~/IA-DATA/ha-ai-lights` (`git@github.com:lotus-z-dev/LumenForge.git`)
- **Branche active :** `feat/nextgen-phase1-foundation` (créée depuis `main` @ `1c5ede1`)
- **Tag & Archive de secours (v2.0.0) :**
  - Tag Git local : `backup/v2.0.0-pre-nextgen` (`1c5ede1`)
  - Archive vérifiée sur `crostini-brya` (`0600`) : `~/IA-DATA/staging/lumenforge-backup-v2.0.0-1c5ede1.tar.gz` (SHA-256 : `ef8ad3dc4211b740ccab4d8eeb153616cf3d8b7c3f0f5556b7b91a3a3aa3da8d`)
- **Version courante :** `2.1.0-dev` (Phase 1 — Foundation complétée hors-ligne, en attente de validation Maître avant merge dans `main` / déploiement `nixcenter`).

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

3. **Validation & Baseline (`SIMULATED_OFFLINE` uniquement) :**
   - `python3 -m unittest discover -s tests -v` : 19/19 PASS.
   - `node --check www/ai-music-lights-card.js` + `node --test tests/test_card_dsp.mjs` : 3/3 PASS.
   - `python3 benchmarks/run_baseline.py` : 0% perte de beats à 25 Hz, 0% livraison de commandes périmées sous contention, <= 2.5 Hz plafond photosensible, 0 écriture Recorder volatile.
   - **Limitation restante :** aucune validation sur matériel réel Matter / `nixcenter` effectuée à ce stade (statut matériel réel : `UNKNOWN`).

## Prochaines étapes prioritaires

1. Validation par Maître du bilan Phase 1 (merge sur `main` / test contrôlé sur `nixcenter` ou poursuite vers Phase 2).
2. Phase 2 — Audio Intelligence (`AudioWorklet`, bancs Mel, SuperFlux causal, NeuralBeat PLL/autocorrélation et score de confiance).
