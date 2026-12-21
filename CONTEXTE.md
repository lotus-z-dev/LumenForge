# LumenForge — Handoff (`CONTEXTE.md`, 2026-12-21)

Full history archived at `IA-DATA/.contexte-archives/ha-ai-lights/CONTEXTE_2026-12-21.md`. No secrets here.

- **Repo:** `~/IA-DATA/ha-ai-lights` (`git@github.com:lotus-z-dev/LumenForge.git`), branch `main`, working version `3.5.2` (uncommitted local fix over `v3.5.1` `a39e8d5`).
- **Rollback tag & archive (`0600` on `crostini-brya`):** `backup/v2.0.0-pre-nextgen` (`1c5ede1`), `~/IA-DATA/staging/lumenforge-backup-v2.0.0-1c5ede1.tar.gz` (SHA-256 `ef8ad3dc4211b740ccab4d8eeb153616cf3d8b7c3f0f5556b7b91a3a3aa3da8d`). Checkpoints `phase1..phase10`, `v3.0.0..v3.2.0` preserved in Git.

## Root causes proven on live `nixcenter` + `matter-js` (`v3.5.0` & `v3.5.1`, 2026-12-21)

- **Round 1 (`v3.5.0` -> `v3.5.1` `a39e8d5`):** Tapo fw `1.3.0` bulbs watchdog-rebooted (`uptime_s = 17..51 s`) when `matter_budget = 15` concentrated onto 3 surviving bulbs (`71` invokes in `19 s` on node `110`) with no per-bulb cap (`25 Hz`), `1.2 s / 2.5 s` timeouts vs `38.3 s` MRP retries, and `15 s` breaker.
- **Round 2 (`v3.5.1` live `matterjs-server` logs -> `v3.5.2`):**
  - Tapo fw `1.3.0` bulbs omit `BasicInformation.MaxPathsPerInvoke` (`0/40/21`, defaults to `1`); every 300 s `batched_device_commands` with 2 commands failed with `ServerError.invalidArguments`, tripping the 45 s breaker and forcing Universal Mode fallback.
  - In Universal Mode, HA sent `colorControl` then `3–6 ms` later `levelControl` (or `onOff.on`), colliding with Tapo subscription `DataReport` ACKs (`Subscription lost`, `Node @1:6c availability changed to false`).
  - `5 s` timeout + `8 s` backoff (`13 s`) still fired inside `matterjs-server`'s `38.8 s` MRP window (`WARN Duplicate command detected` on `@1:6b`).
  - Legacy node `105` (`@1:69`) fails every 5 min with `[channel-status-response] (Failure (1) / NoSharedTrustRoots (1))` — orphaned commissioning needing removal/re-pairing in HA Matter.

## Current code state (`v3.5.2`, local PASS — deploy pending)

- **Matter `MaxPathsPerInvoke=1` & zero double-tap hardening (`v3.5.2`):**
  - `matter_native.py`: parses `0/40/21` (`MaxPathsPerInvoke`, default `1`), gates `batched_device_commands` via `supports_batching_for(entity_id)`, sends single native `device_command`s for `MaxPathsPerInvoke=1` bulbs (with `250 ms` gap on 2-cmd wake-up), and auto-downgrades `MaxPathsPerInvoke` rejections without tripping the 45 s breaker.
  - `capabilities.py` & `scheduler.py`: `single_cluster_only` fair alternating interleaving (`brightness` <-> `color`, 1 cluster per paced tick on steady-state `MaxPathsPerInvoke=1` / Universal bulbs — eliminates 100% of `3–6 ms` double-taps), `timeout_trips_breaker=True` (immediate `45 s` breaker on 1st `TimeoutError`, eliminating `Duplicate command`), per-bulb ceiling `2.5 Hz` (start `2.0 Hz`, `150 ms` post-ACK gap, `320 ms/op` AIMD congestion threshold).
  - `__init__.py`: wires `supports_batching_for(eid)` into scheduler and `HardwareProfileRegistry`, keeps `LumenAdaptiveGovernor` live scaling and `v3.5.1` token-bucket burst/debit protections intact.
- **Local verification (`PASS`):** `75/75` Python `unittest`, `6/6` JS `node --test`, `node --check` (3 JS files), `git diff --check`. Live hardware validation of `v3.5.2`: `UNKNOWN`.
- **Untracked local helper (DO NOT commit to public repo):** `crostini-brya:~/IA-DATA/ha-ai-lights/diag-matter-node107.sh`.

## Live `nixcenter` Matter baseline (read-only audit)

- HA `2026.12.2` (rootless Podman), `matterjs-server` `1.6.1` (`matter.js/0.18.1`, Schema `15`, Wi-Fi `Matterine`, Thread off).
- Tapo `Smart Multicolor Bulb` fw `1.3.0`: `MaxPathsPerInvoke=1`, `LevelControl` FeatureMap `3`, `ColorControl` FeatureMap `25` (HS/XY/CT, no `EnhancedHue`), `Groups`/`GroupKeyManagement` Yes, `ScenesManagement`/`Groupcast` No.

## Next steps

1. Commit `v3.5.2` (code + tests + `CONTEXTE.md`, excluding `diag-matter-node107.sh`), push `main`, and deploy via `~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` + `Ctrl+Shift+R`.
2. Verify live `matterjs-server` logs: zero `batched_device_commands` errors, zero `3–6 ms` double-taps, zero `Duplicate command`, zero `Subscription lost`.
3. Clean up orphaned node `105` (`NoSharedTrustRoots`) in HA Matter / LumenForge options.
