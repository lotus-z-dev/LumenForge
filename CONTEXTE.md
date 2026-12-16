# LumenForge — Passation & Suivi de Projet (CONTEXTE.md)

- **Dépôt local :** `~/IA-DATA/ha-ai-lights` (`git@github.com:lotus-z-dev/LumenForge.git`)
- **Branche active :** `main` (fusion *fast-forward* de `feat/nextgen-phases-5-10` complétée)
- **Tags & Archive de secours :**
  - `backup/v2.0.0-pre-nextgen` (`1c5ede1`)
  - `checkpoint/phase1-foundation` (`b6b1633`)
  - `checkpoint/phase2-audio` (`a771f0c`)
  - `checkpoint/phase3-clock` (`c4b21d7`)
  - `checkpoint/phase4-render` (`7e5335e`)
  - `checkpoint/phase5-matter-native` (`d90195d`)
  - `checkpoint/phase6-groupcast` (`3865928`)
  - `checkpoint/phase7-lumenbench` (`a691e1d`)
  - `checkpoint/phase8-hardware-adaptive` (`6d48431`)
  - `checkpoint/phase9-lumenstudio` (`191874f`)
  - `checkpoint/phase10-v3.0.0` (`51095d8`), `v3.0.0`, `v3.1.0` et `v3.2.0` (historique)
  - Archive vérifiée sur `crostini-brya` (`0600`) : `~/IA-DATA/staging/lumenforge-backup-v2.0.0-1c5ede1.tar.gz` (SHA-256 : `ef8ad3dc4211b740ccab4d8eeb153616cf3d8b7c3f0f5556b7b91a3a3aa3da8d`)
- **Version de travail** `3.5.0` sur `main`.

## Stroboscopes Matter 0 ms, garde désactivée par défaut et 3 nouveaux effets d'hypnose scientifiques v3.5.0, 2026-12-16

- **Correctifs d'exécution et suppression des brides cachées :**
  - `PhotosensitiveGuard` passe à `False` par défaut dans `__init__.py`, `config_flow.py` et `scheduler.py` (y compris sur les configurations existantes sans clé explicite) ; il reste disponible en option manuelle sous Avancé.
  - Suppression du repli automatique de `hyper_strobe` / `spatial_strobe` vers `ambient_flow` sur audio à faible confiance dans `lumen_render.py` (seul le silence réel `audio.is_silent` reste calme).
  - `capabilities.py` envoie explicitement `"transition": 0` sur les effets rapides (`is_fast_effect=True`) afin que les ampoules Matter exécutent un saut instantané sans fondu firmware par défaut.
  - `lumen_predict.py` ne supprime plus aucune trame lorsque `is_fast_effect=True`.
  - `scheduler.py` réduit le délai plancher post-ACK à `5 ms` et abaisse `recommended_min_bulb_interval()` à `[0.06, 0.18] s`.
- **20 effets publics distincts exposés dans LumenStudio et `services.yaml` :**
  - Stroboscopes et scène : `hyper_strobe` (0 ms 100 % <-> 1 % + flashs blancs sur temps forts), `spatial_strobe` (teinte sombre constante sur ampoules éteintes pour saut delta), `police_laser` (double-flash rouge/bleu 0 ms), `lightning_storm` (bleu orage 4 % + éclairs blancs 100 % à 0 ms + rémanence violette), `drum_section` (0 ms 100 % <-> 4 %), `concert_drop`, `prism_vortex`, `cymatic_chladni`, `chromatic_mirage`, `cyberpunk_overdrive`, `inferno_ember`, `room_relay`, `color_tide`, `chromatic_counterpoint`, `cinema_ambient`, `ai_director`.
  - Hypnose (4 méthodes distinctes) : `hypnagogic_ganzfeld` corrigé (vortex logarithmique Klüver haute saturation HS >= 85 % et balayage 8 %..98 %), `pendulum_trance` (pendule oculomoteur de Braid/Erickson à ralentissement aux extrêmes), `respiratory_pacer` (cohérence cardiaque 0,1 Hz de Lehrer & Gevirtz : 4 s inspiration / 0,5 s pause / 5 s expiration / 0,5 s repos), et `theta_ganzfeld` (entraînement photique Walter & Walter + battement d'interférence bifréquence 1,25/1,42 Hz en couleurs opposées).
- **Vérification locale (`PASS`) :** `68/68` tests Python (`unittest`) PASS, `6/6` tests JS (`node --test`) PASS, `node --check` PASS sur les 3 fichiers JS, `git diff --check` propre.
- **En attente sur `crostini-brya` / `nixcenter` :** pousser `main` vers GitHub, déployer via `~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` et recharger Home Assistant (`Ctrl+Shift+R`) pour afficher les 20 effets v3.5.0.

## Correctif AIMD Universal Mode, contraste des effets et statuts batch v3.4.4, 2026-12-16

- **Cause racine prouvée par la trace `nixcenter` (`ai_music_lights.trace_effect` sur `drum_section`) :**
  - Les appels Universal Mode réussissaient sans erreur (`universal=7`, `call_returned=7`, `failed=0`) en `220..281 ms`.
  - Dans `scheduler.py`, le seuil de congestion AIMD codé à `0.12 s` (120 ms) interprétait chaque appel sain de ~250 ms comme une congestion, effondrant `aimd_rate_hz` à `1.0 Hz` et ajoutant `1.0 s` de pause après chaque ACK (`~0.87 cmd/s`, `6` trames écrasées sur `15` en file), pendant que `recommended_min_bulb_interval()` (`q25 * 2.0`) ralentissait le rendu à `0.364 s`.
  - Dans `lumen_render.py`, `use_rooms=True` regroupait aussi toutes les ampoules d'une même pièce en un seul `lane 0`, et `drum_section` utilisait des transitions `>= 0.30 s` plus lentes qu'un demi-temps.
- **Correctifs implémentés (v3.4.4) :**
  - `scheduler.py` : seuil de congestion AIMD relevé à `0.55 s` (`550 ms`), cadence calculée depuis le début de l'appel (`started_at`), plafond de `recommended_min_bulb_interval()` à `0.24 s`, ajout de `flush_for_reconfigure()`, et trace `bulb_unavailable`.
  - `lumen_render.py` : séparation par ampoule dans `room_relay` et `chromatic_counterpoint` lorsque toutes les lumières partagent une seule pièce (`len(rooms) > 1`), contraste renforcé sur `drum_section` (`0.1 s`, `is_fast_effect=True`, toujours borné par `PhotosensitiveGuard` si activé), `room_relay`, `chromatic_counterpoint` et `hypnagogic_ganzfeld`.
  - `matter_native.py` & `__init__.py` : détection des statuts non nuls dans les lots `batched_device_commands` (`MatterBatchStatusError` -> repli Universal `300 s`), `flush_for_reconfigure()` sur `set_effect_mode()`/`set_palette_name()`, ajout de `dispatch_blocked` dans la trace, et conservation de `ai_music_lights.trace_effect` (admin uniquement, sans écriture disque/Recorder) pour vérification post-déploiement.
- **Vérification locale (`PASS`) :** `62/62` tests Python (`unittest`) PASS, `6/6` tests JS (`node --test`) PASS, `node --check` PASS sur les 3 fichiers JS, `git diff --check` propre.
- **En attente sur `crostini-brya` / `nixcenter` :** basculer sur le tailnet de `nixcenter`, pousser `main` vers GitHub, déployer via `~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` et vérifier visuellement `Percussions`, `Relais entre les pièces`, `Marée de couleurs` et `Spirale hypnotique` (plus `trace_effect` si besoin).

## Effect selection and dispatch audit, 2026-12-16

- Production observations on nixcenter. The light responded to manual Home Assistant commands and to engine startup, while switching choreography left the visible pattern unchanged. The operator reproduced it via the selector and direct action, in auto and universal modes, including at 12 commands per second. At 19:33 EST on December 15 there were two scheduler circuit openings with TimeoutError, with another at 19:32. No restart or explicit native refusal was seen in that window. Raising the budget earlier may have contributed. The physical cause remains UNKNOWN.
- Audit scope. Reviewed the card and entity action, admin checks, runtime selection and audio activity, manual and automatic rendering, safety guard and alert preemption, perceptual filtering, mailbox, deadline, rate control, payload encoding, native Matter result handling, and Home Assistant dispatch. A simulated Cast with one light produced different outgoing universal commands when switching among Drum Section, Hypnotic Spiral, and Color Tide.
- Findings. The budget bounds dispatch rate and permits concurrent calls and short bursts. Native batches can return per-command failures in a successful RPC envelope. The current scheduler still treats that envelope as a return. Resetting the delta cache on selection does not invalidate an already in-flight command, which may repopulate it. The latter can influence the first change but does not establish the cause of a persistent repeated pattern. These transport and scheduling behaviors were left unchanged for the diagnostic release.
- Version 3.4.3 adds an administrator-only, eight-second, single-light trace via the Home Assistant action `ai_music_lights.trace_effect`. It reports stage counts and first/last samples from rendering to dispatch, including native batch statuses where available. It requires a configured light and does not change the show or write trace data to the journal, Recorder, or disk. It returns data only to the caller. Universal call completion does not prove physical application.
- Pending production verification. Maître deploys manually from `~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` on crostini-brya. Capture the same bulb with Drum Section and Hypnotic Spiral during the same Cast. Compare computed effect and values, queue results, transport and call outcomes before making a scheduler or transport change.

## Effets et panneau LumenStudio v3.4.2

- **PASS local.** Le catalogue expose la Spirale hypnotique dans Home Assistant et LumenStudio. L’effet anime un point de focus et la luminosité par des fondus. Le Relais change de couleur et de niveau même si toutes les ampoules sont dans une seule pièce. Les Percussions utilisent des demi-temps complets, avec une amplitude modulée par l’audio. Le Contrepoint alterne aussi la luminosité. Auto bénéficie des mêmes corrections selon le mode choisi.
- **PASS local.** Panneau Effets avec palette, luminosité, vitesse et contraste lumineux. La carte et le worklet portent le numéro de version 3.4.2. Les commandes Matter natives suivantes passent par Home Assistant après un refus ou un délai dépassé, avec réessai natif après cinq minutes. Les avertissements de délai affichent maintenant le type d’exception si le message est vide.
- **PASS revue de sécurité séparée.** Le nouveau réglage valide les valeurs finies, demande la même autorisation admin active, passe dans l’ordonnanceur avec les protections existantes et conserve la priorité des alertes. La source et les droits audio n’ont pas été modifiés. Les relectures sur refus ou délai ne réexpédient pas le même ordre par un deuxième chemin. Audit local du code et tests simulés, sans essai matériel.
- **Journaux sur nixcenter.** Home Assistant actif, dernier démarrage observé à 18 h 16 EST. Sur la dernière heure échantillonnée, 1 317 refus Matter natifs, surtout avant ce démarrage. Depuis le démarrage, aucun refus explicite du même type dans l’échantillon, mais 26 ouvertures de circuit avec exception sans message au dernier relevé. Le défaut physique sous-jacent reste UNKNOWN. Avertissements NIX-SOC et autres entrées suivis dans `~/IA-DATA/nix-soc/CONTEXTE.md`.
- **En attente.** Maître déploie depuis `~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` sur crostini-brya. Après redémarrage, comparer plusieurs cycles de couleur et de luminosité avec une seule pièce et un Cast depuis le téléphone. Vérifier le panneau, les délais Matter et la publication GitHub.

## Panne Cast et rejet Matter (15 décembre 2026)

- **FAIL sur nixcenter.** Home Assistant actif. Les journaux d’une fenêtre de cinq heures contenaient 1 229 ouvertures de circuit du moteur d’éclairage. Dans l’échantillon récent, les erreurs se répétaient après des commandes rejetées par Matter. Le compte d’audit n’a pas accès au manifeste installé. Version exacte et état des ampoules toujours UNKNOWN.
- **PASS local.** Un onglet silencieux ne masque plus un lecteur Cast qui signale une lecture. Le silence d’une capture de la pièce conserve l’arrêt prévu. Après un rejet Matter natif, la prochaine commande distincte de cette lampe passe par Home Assistant pendant cinq minutes. La commande rejetée n’est pas rejouée. Un échec persistant espace les tentatives. Les gardes de préemption, l’extinction manuelle et les contrôles d’accès restent en place.
- **INFO.** « Lighting engine » est le libellé introduit dans le commit `9a0e10c` pour la réparation du nom vide. L’identifiant unique du commutateur est resté `ai_music_lights_master_switch`.
- **En attente.** Déploiement par Maître sur nixcenter, lecture Cast depuis le téléphone, succès d’une commande sur les lampes, vérification des erreurs après redémarrage. Les avertissements Recorder relevés dans ce même audit sont suivis dans `~/IA-DATA/nix-soc/CONTEXTE.md`.

## Regroupement par pièces v3.4.1

- **PASS local.** LumenForge résout la pièce de chaque lumière sélectionnée dans les registres Home Assistant. La pièce de l’entité prime sur celle de l’appareil. Une lumière sans pièce reste indépendante. Le canevas prend en compte les changements d’affectation sans recharger l’intégration, et LumenStudio expose les comptes de pièces et de lumières sans pièce.
- **UNKNOWN sur nixcenter.** Déploiement et placements réels à vérifier. Le diagnostic de perte de communication Matter v3.4.0 demeure distinct.

## Incident Matter et reprise v3.4.0 (15 décembre 2026)

- **FAIL observé — éclairage.** Nixcenter, journal système en lecture seule. 1 130 avertissements d’envoi socket jusqu’à 00:29:00 EST, puis 4 ouvertures du circuit du plafonnier de l’entrée, 4 du plafonnier salon et 6 de la lampe du salon. Maître a rétabli la connexion par le courant mural. Symptôme distinct. Les effets continuaient et la lampe du salon se rallumait lorsqu’elle était éteinte. La version active n’a pas été confirmée.
- **PASS local — contrôle et réparation HA.** Arrêt explicite prioritaire, abandon de la scène à l’arrêt, silence de la capture prioritaire sur un lecteur qui se dit encore actif, respect de l’extinction externe durant la session. Nom propre du commutateur et remplacement ciblé d’un ancien nom explicitement vide avec zone propre. L’identifiant de registre et la zone restent ceux de l’utilisateur.
- **PASS local — six choix distincts.** Auto, Marée de couleurs, Relais entre les pièces, Percussions, Contrepoint chromatique, Cinéma. Cibles clairsemées, interpolation dans la lampe, mise en cache de la géométrie et des palettes, réservation rendue si aucun envoi. Les anciennes valeurs restent acceptées par l’action d’intégration `ai_music_lights.set_effect`.
- **Simulation 30 s, 8 ampoules.** Nombre d’opérations de cluster avant/après pour les quatre remplacements testés. Marée 551 → 206, Relais 1 989 → 272, Percussions 2 324 → 1 004, Contrepoint 1 543 → 80. Modèle à cibles et fractionnement des canaux. Débit, charge radio et latence matérielle non mesurés par cette simulation.
- **UNKNOWN — cause matérielle.** Le journal confirme des pertes de communication, mais il ne distingue pas la saturation, la perte réseau et un problème du micrologiciel. Le partage Matter multiadministrateur avec Google Home est supporté. Rien dans les mesures n’attribue la panne à un contrôleur en particulier.
- **Déploiement.** Aucun redémarrage. Sur la cible, vérifier la réparation Home Assistant, l’extinction individuelle, l’arrêt pendant un Cast et la cadence avec suivi des deux plafonniers.

## Reprise v3.3.0 (15 décembre 2026)

- **PASS — Reprise Antigravity.** Étape 786 du transcript, avec sept fichiers modifiés. La reprise a commencé par la préemption, puis les transports et les droits, puis le câblage du limiteur.
- **PASS — Préemption NIX-SOC.** Les commandes en cours sont annulées pendant la calibration sans attendre le verrou d’état. Une alerte annule localement la restauration de scène et invalide les instantanés plus anciens. La reprise attend la fin de l’alerte et du traitement d’arrêt. Les commandes déjà livrées à Home Assistant ou à une ampoule dépendent du transport et du matériel.
- **PASS — Transport et droits.** WebSocket Matter et pont Linux durcis. Les clients Matter et Ollama ouvrent la connexion vers l’adresse préalablement validée. Les commandes Matter sont limitées aux opérations d’éclairage approuvées. Les commandes utilisateur via les entités requièrent un compte admin actif. Les comptes audio non admin sont autorisés par ID Home Assistant. Le cache de séquences couvre les sessions entrelacées et les trames rejetées ne réveillent plus la chorégraphie.
- **PASS — LumenStudio et intégration.** Atténuation de la luminosité et des couleurs reliée au flux réel, interrupteur sous **Avancé**, préférence persistante dans les options. Installation neuve avec le limiteur désactivé, mise à niveau avec l’ancien comportement conservé. Budget configurable de 8 à 80 cmd/s, par défaut 40 pour les nouvelles configurations. Les effets peuvent encore produire des flashs.
- **PASS — Vérification locale.** 47 tests Python, dont WebSocket Matter sur la boucle locale et régressions NIX-SOC. Six tests Node, syntaxe JS, `git diff --check`, et deux benchmarks simulés. L’échantillon audio à 25 Hz a conservé ses 11 battements. Les benchmarks ne mesurent pas la lumière physique.
- **UNKNOWN — Cible réelle.** La version active et l’exposition historique sur `nixcenter` n’ont pas été vérifiées pendant cette reprise. Aucun redémarrage du service ni essai matériel n’a été effectué.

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

7. **Audit réel lecture seule sur `nixcenter` & Phase 5 — Matter Native Mode (`v2.5.0-dev`, `PASS` inspection + hors-ligne / `UNKNOWN` envoi matériel live) :**
   - Inspection empirique en lecture seule sur `nixcenter` : Home Assistant `2026.12.2` en conteneur Podman rootless et VM VLAN 41 `matterjs-server` déjà en `matter-server/1.6.1 (matter.js/0.18.1)`, WebSocket Schema `15` (Wi-Fi `Matterine`, Thread désactivé). Aucune mise à jour urgente de `matterjs-server` requise pour Schema 15 et `batched_device_commands`.
   - Capacités observées sur les 8 ampoules Tapo `Smart Multicolor Bulb` fw `1.3.0` (7 en ligne, 1 hors ligne) : `LevelControl` FeatureMap `3` (transition matérielle supportée), `ColorControl` FeatureMap `25` (HS + XY + CT supportés, `EnhancedHue` absent), `Groups` (`0x0004`) = Oui, `GroupKeyManagement` (`0x003F`) = Oui, `ScenesManagement` (`0x0062`) = Non, `Groupcast` (`0x0065`) = Non.
   - `matter_native.py` : intermédiaire à moindre privilège strictement borné aux entités autorisées et clusters `{0x0006, 0x0008, 0x0300}`, transport `batched_device_commands` pur stdlib, respect strict du `FeatureMap`, validation anti-SSRF locale/privée `ws(s)://`, arrêt `StopWithOnOff` sur préemption et repli transparent vers Universal Mode.

8. **Phase 6 — Groupcast & Matter Groups (`v2.6.0-dev`, `PASS` hors-ligne simulé / `UNKNOWN` matériel réel) :**
   - `matter_groupcast.py` : découverte des capacités de groupe (`Groups` `0x0004`, `GroupKeyManagement` `0x003F`, `ScenesManagement` `0x0062`, `Groupcast` `0x0065`), gestion de groupes logiques (`1..65279`), repli automatique vers unicast parallèle synchronisé quand le serveur ne supporte pas le multicast WS (vérifié sur Schema 15) ou pour les effets spatiaux hétérogènes, et réconciliation d'état avec rétrogradation automatique des ampoules en dérive.
   - `docs/UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md` : proposition technique prête pour revue (non envoyée) ciblant Schema 16 dans `matterjs-server`.

9. **Phase 7 — `LumenBench` (`v2.7.0-dev`, `PASS` hors-ligne simulé / optique réel `UNKNOWN`) :**
   - `benchmarks/lumen_bench.py` : comparaison reproductible des 6 architectures (HA séquentiel, v2.0.0 historique, Universal optimisé, Matter Native Unicast `batched_device_commands` avec réduction mesurée de 50.0% des invocations WS par changement double, modèle théorique Groupcast, et contraste honnête avec WLED), exports JSON/CSV/MD strictement étiquetés par niveau de preuve.

10. **Phase 8 — `LumenHardware` & `LumenAdaptive` (`v2.8.0-dev`, `PASS` hors-ligne simulé / `UNKNOWN` matériel réel) :**
    - `lumen_hardware.py` : profilage local par appareil avec invalidation automatique sur changement de firmware/FeatureMap et export JSON anonymisé manuel (`export_anonymized_json`, aucune donnée nominative, aucun upload automatique).
    - `lumen_adaptive.py` + `select.py` (`AiMusicLightsPerfProfileSelect`) + `audio_ws.py` (`export_diagnostics` admin uniquement) : gouverneur de charge `eco`/`balanced`/`quality`/`adaptive` sacrifiant Ollama facultatif en premier sous pression sans jamais désactiver la sécurité.

11. **Phase 9 — `LumenStudio` (`v2.9.0-dev`, `PASS` hors-ligne simulé / navigateur HA réel `UNKNOWN`) :**
    - `www/ai-music-lights-card.js` : interface 3 niveaux (`Simple`, `Avancé`, `Laboratoire`), assistant interactif en 11 étapes avec transparence honnête sur les limites de capture audio (Cast/Android/Linux/onglets), navigation clavier (`tablist`), messages d'erreur contextualisés (`Problem / Cause / Fix`), traduction dynamique EN/FR, support `prefers-reduced-motion`, et export JSON anonymisé manuel.

12. **Phase 10 — Release `v3.0.0`, Documentation Vulgarisée & Audit de Sécurité HA (`PASS` hors-ligne / matériel réel `UNKNOWN`) :**
    - Packaging & chaîne logistique : `hacs.json`, `sbom.spdx.json` (`"requirements": []`, zéro package externe), `LICENSE` conservée intacte.
    - Documentation bilingue vulgarisée et d'ingénierie : `README.md`, `README.fr.md`, `QUICK_START.md`, `CHANGELOG.md`, `SECURITY.md`, `COMPATIBILITY.md`, `BENCHMARKS.md`, `CONTRIBUTING.md`, `ROADMAP.md`, `TODO.md`, `docs/USER_GUIDE.md`, `docs/GUIDE_UTILISATEUR.fr.md`, `docs/MATTER_PROTOCOL.md` (explication vulgarisée + protocolaire complète de `matter.js` Schema 15), `docs/ARCHITECTURE.md` et l'ensemble des guides techniques (`DSP_ENGINE.md`, `BEAT_TRACKING.md`, `CLOCK_SYNCHRONIZATION.md`, `RENDER_ENGINE.md`, `SCHEDULER.md`, `HARDWARE_PROFILES.md`, `GROUPCAST.md`, `SECURITY_MODEL.md`, `THREAT_MODEL.md`, `BENCHMARK_METHODOLOGY.md`, `DEVELOPMENT.md`, `TESTING.md`, `API.md`).
    - Audit de sécurité complet (`docs/SECURITY_AUDIT_v3.0.0.md`) : 2 faiblesses de défense en profondeur trouvées et corrigées immédiatement avant la release :
      1. `matter_native.py` : ajout de `async_verify_matter_host_resolution()` anti-DNS-rebinding (blocage `169.254.0.0/16` et IPs publiques, caractères de contrôle interdits) et liaison directe sur l'IP validée.
      2. `__init__.py` : gardes `math.isfinite()` sur `set_intensity`, `set_speed`, `set_matter_budget` et liste blanche `PALETTE_OPTIONS` dans `set_palette_name`.
    - Vérification finale complète : `32` tests Python (`unittest`) PASS, `5` tests Node (`node --test`) PASS, `node --check` PASS sur 3 fichiers JS, `run_baseline.py` PASS, `lumen_bench.py` PASS, scan anti-fuites propre.

13. **Version `3.1.0` — Auto-Découverte Plug-and-Play Matter Native (`PASS` inspection + hors-ligne) :**
    - `matter_native.py` : `parse_matter_entity_address()` (extraction `node_id`/`endpoint_id` sans conserver le `fabric_id`), `detect_node_transport()`, `parse_matter_node_attributes()`, `discover_matter_ws_url_from_hass()`, `async_fetch_nodes()` (`get_nodes` lecture seule), déployée sur `nixcenter`.

14. **Version `3.2.0` — Correctifs du Gel Live `nixcenter`, DSP Mix Dense & Optique / Cymatique / Hypnagogique (`PASS` hors-ligne / déploiement réel en attente) :**
    - **Diagnostic empirique sur `nixcenter` :** `journalctl -u podman-home-assistant.service` montrait `1 130` avertissements `[asyncio] socket.send() raised exception.` et `Circuit breaker open 15s ... after 3 errors ()` suite à l'absence de `Pong` RFC 6455 (`0x0A`) sur les `Ping` (`0x09`) serveur, au non-nettoyage de `_connected = False` sur socket mort, à la contention de `_io_lock`, et aux appels `scene.turn_on`/`scene.create` sans timeout dans `PreemptionManager`.
    - **Correctifs implémentés & testés :** lecteur WS asynchrone `_reader_loop()` avec réponse `Pong`, multiplexage parallèle `message_id` (plafond 64), déconnexion immédiate + backoff `15..300 s`, timeouts bornés `scene.*`, workers résilients + reset des circuit breakers à la réactivation, correction de la course critique `set_enabled(False -> True)` par `_toggle_seq`, et réveil immédiat (`notify_audio_event`) sur battement/onset/changement d'effet.
    - **DSP & Optique/Cymatique/Hypnagogique :** fusion transitoire basses + lissage autocorrélation 3-tap (parité exacte Python/JS validée sur mix dense `128 BPM` + pad + hi-hats, 0 faux battement sur vibrato FM), et 6 nouveaux effets (`cymatic_chladni`, `hypnagogic_ganzfeld`, `chromatic_mirage`, `chromostereopsis`, `prism_vortex`, `purkinje_hypnosis`) respectant strictement `PhotosensitiveGuard <= 2.5 Hz`.
    - **Validation v3.2.0 (`SIMULATED_OFFLINE` + serveur WS loopback local) :** `41/41` tests Python `unittest` PASS, `6/6` tests Node `node --test` PASS, `node --check` PASS, `run_baseline.py` & `lumen_bench.py` PASS.

## Prochaines étapes sur la cible

- Depuis `crostini-brya`, `~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` prépare la mise à niveau de l’installation existante, conserve les réglages Home Assistant et restaure les anciens fichiers de l’intégration si le redémarrage échoue. La version de l’intégration est lue du manifeste. La syntaxe des deux scripts Bash a été vérifiée localement.
- Sur `nixcenter`, vérifier la version active, les autorisations et le basculement NIX-SOC pendant la calibration et la restauration. Puis vérifier les commandes de couleur et les effets sur les ampoules Matter. Exporter des diagnostics anonymisés si les latences ou les états remontés divergent.
