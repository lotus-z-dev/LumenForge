# LumenForge — Handoff (`CONTEXTE.md`, 2026-12-22)

Full history archived at `IA-DATA/.contexte-archives/ha-ai-lights/CONTEXTE_2026-12-21.md`. Zero secrets.

## 1. Repo & Rollback

- **Repo:** `~/IA-DATA/ha-ai-lights` (`git@github.com:lotus-z-dev/LumenForge.git`), branch `main`, version `3.6.0`.
- **Rollback (`0600` on `crostini-brya`):** tag `backup/v2.0.0-pre-nextgen` (`1c5ede1`), archive `~/IA-DATA/staging/lumenforge-backup-v2.0.0-1c5ede1.tar.gz` (SHA-256 `ef8ad3dc4211b740ccab4d8eeb153616cf3d8b7c3f0f5556b7b91a3a3aa3da8d`). Checkpoints `phase1..10`, `v3.0.0..v3.5.2` in Git.
- **Untracked local diagnostics (DO NOT commit):** `diag-matter-node107.sh`, `diag-lumenforge-logs.sh`.

## 2. Matter / Tapo Stability (Empirical Root Causes & `v3.6.0` Fixes)

- **Live audit (`v3.5.2` on `nixcenter`, 2026-12-21/22):** HA `2026.12.2` + `matterjs-server` `1.6.1` (`matter.js/0.18.1`, Schema `15`, Wi-Fi `Matterine`), 8 active Tapo `Smart Multicolor Bulb` fw `1.3.0` (`MaxPathsPerInvoke=1`, `LevelControl` fmap `3`, `ColorControl` fmap `25`) + 1 disabled orphaned node `105` (`NoSharedTrustRoots`).
  - All 5 non-bathroom bulbs (`106`, `107`, `108`, `110`, `124`) went `available=False` with `uptime_s=11..12 s` / `reboots=6..167` (`98` HA breaker logs).
  - **4 proven root causes fixed in `v3.6.0`:**
    1. **Switched-off bathroom bulbs killed shared WS:** 3 per-node `TimeoutError`s disconnected `MatterNativeBridge` for the whole house (`matter_native.py` no longer disconnects WS on per-node timeouts).
    2. **5-min Native/Universal thrash (`Operation aborted` on node `124`):** `MaxPathsPerInvoke=1` nodes stay on Matter Native across `TimeoutError` / transient `Operation aborted` (rested by `60 s..300 s` per-bulb breaker, never bounced to Universal).
    3. **Wakeup/reconfigure double-tap bypass:** `single_cluster_only` is now strictly enforced even on `waking_up=True` (startup/recovery/effect change), plus dark-trough color pre-staging (`<= 10%`) and spaced single-cluster calibration.
    4. **MCU & 2.4 GHz radio saturation (`matter_budget = 30`):** tightened Tapo envelope to `1.6 Hz` max (`1.25 Hz` start), `300 ms` post-ACK gap (subscription `DataReport` + `StatusResponse`), early baseline-relative AIMD (`220 ms` or `2.2x` baseline), `60 s` breaker, `15 s` post-reconnection warmup (`unavailable -> available`), `35 ms` global spacing, burst `1.8`, and dynamic `effective_budget_cmd_s` radio cap.

## 3. Spatial Layout, Groups & High-Punch Effects (`v3.6.0`)

- **Spatial modes (`select.ai_music_lights_spatial_mode` + service + LumenStudio):** `ordered` (`#1..#N` sequential waves), `uniform` (all lights identical), `groups` (lockstep per custom group, waves across `group_order`), and `ha_areas` (legacy HA areas).
- **Numbering, reordering & groups:** persisted in `entry.options` (`light_order`, `light_groups`, `group_order`) via both LumenStudio's new `Order & Groups` tab (admin-only WS `ai_music_lights/set_light_layout`, live apply without WS reload) and HA OptionsFlow Step 2 (`light_layout`). Strict configured-entity allowlist; stripped from anonymized diagnostics.
- **High-punch dimmer effects:** added `wave_cascade` ("Domino Wave") and `contrast_surge` ("Contrast Surge"); deepened dimmer troughs (`1%–4%`) and widened `Effect Contrast` to `0–200%` across fast and spatial effects (`22` show effects total).

## 4. Verification & Pending Actions

- **Offline verification (`PASS`):** `80/80` Python `unittest`, `6/6` JS `node --test`, `node --check` (3 JS files), `git diff --check`.
- **Live target (`UNKNOWN` — next steps):**
  1. Push `main` and deploy `v3.6.0` from `crostini-brya` via `~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` + browser `Ctrl+Shift+R`.
  2. Power-cycle the 5 wedged non-bathroom Tapo bulbs (`106`, `107`, `108`, `110`, `124`) at the wall switch/breaker so fw `1.3.0` rejoins `matterjs-server`.
  3. Set preferred light order `#1..#N` and groups in LumenStudio (`Ordre & Groupes`) or HA Settings -> Configure, test `Vague Domino` / `Choc Contraste` / `Toutes pareilles`, and verify zero timeouts/reboots in `home-assistant.log`.
  4. Remove orphaned node `105` (`NoSharedTrustRoots`) in HA Matter.
