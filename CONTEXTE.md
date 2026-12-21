# LumenForge — Handoff (`CONTEXTE.md`, 2026-12-21)

Full history archived at `IA-DATA/.contexte-archives/ha-ai-lights/CONTEXTE_2026-12-21.md`. No secrets here.

- **Repo:** `~/IA-DATA/ha-ai-lights` (`git@github.com:lotus-z-dev/LumenForge.git`), branch `main`, working version `3.5.1` (uncommitted local fix over `v3.5.0` `9cf9b07`).
- **Rollback tag & archive (`0600` on `crostini-brya`):** `backup/v2.0.0-pre-nextgen` (`1c5ede1`), `~/IA-DATA/staging/lumenforge-backup-v2.0.0-1c5ede1.tar.gz` (SHA-256 `ef8ad3dc4211b740ccab4d8eeb153616cf3d8b7c3f0f5556b7b91a3a3aa3da8d`). Checkpoints `phase1..phase10`, `v3.0.0..v3.2.0` preserved in Git.

## Root cause proven on live `nixcenter` + `matter-js` (`v3.5.0`, 2026-12-21)

- **Empirical proof (`home-assistant.log`, `get_nodes`, `matterjs-server` journal):**
  - Tapo `Smart Multicolor Bulb` fw `1.3.0` nodes (`106`, `108`, `110`) watchdog-rebooted (`uptime_s = 17..51 s`) right after LumenForge circuit-breaker cascades; nodes `107` (`light.salon_lampe_du_salon`) and `124` (`light.entree_plafonnier_de_l_entree_2`) remained stuck `available=False` (node `105` is the user-disabled legacy `light.entree_plafonnier_de_l_entree`; bathroom nodes `112/113/114` were `available=False`).
  - With 5/8 bulbs offline and no per-bulb ceiling (`aimd_rate_hz = 25 Hz`, `5 ms` floor), `matter_budget = 15` concentrated onto 3 surviving bulbs (`71` Matter invokes in `19 s` on node `110` `@1:6e`, with `12–26 ms` back-to-back Universal Mode color+level calls charged as `1` token instead of `2`).
  - Client timeouts (`1.2 s` Native / `2.5 s` Scheduler) cancelled local tasks without cancelling `matterjs-server`'s `38.3 s` MRP retransmission window, then retried `61 ms` later across both WS paths (`WARN ControllerCommandHandler Duplicate command detected ... coalescing with in-flight request`, `Error sending success after final data report chunk [peer-ack-missing] (37.6 s)`, `[closed] Channel is closed`). Circuit breaker (`15 s`) reopened before `38.3 s` MRP drain completed.

## Current code state (`v3.5.1`, local PASS — deploy pending)

- **Matter/Tapo stability hardening (`v3.5.1`):**
  - `scheduler.py`: per-bulb `max_rate_hz = 3.5` (start `2.5 Hz`, gentle `+0.15 Hz` AIMD, `300 ms/op` congestion threshold), post-ACK breathing gap `80 ms` (1-op) / `180 ms` (2-op) for subscription `DataReport` ACKs, `GlobalTokenBucket` burst capped `2..4` (`3.0` at budget `15`) and `debit(1.0)` for dual-cluster Universal Mode (accurate wire-op budget, eliminates domino effect), `call_timeout_sec = 5.0`, `error_backoff_sec = 8.0`, `max_consecutive_errors = 2`, `circuit_breaker_sec = 45.0` (capped `300 s`, strictly `> 38.3 s` MRP timeout), immediate `45 s` breaker trip on `MatterRejectedError`/`MatterBatchStatusError`/`[closed]`/`[peer-ack-missing]`, and `reset_for_recovery()` on `unavailable`.
  - `matter_native.py`: `timeout_sec = 5.0` / invoke deadline `4.5 s`, `optionsMask=1`/`optionsOverride=1` (`ExecuteIfOff`) on `build_color_command()`, and `MatterRejectedError` exposing sanitized `error_code` + `details` (zero secrets).
  - `__init__.py`: passes `is_native_batched_fn` to scheduler and wires `LumenAdaptiveGovernor` (`tick_scale` + `suspend_ollama` + `error_rate_pct`) live in `_choreography_loop()`.
- **Local verification (`PASS`):** `72/72` Python `unittest`, `6/6` JS `node --test`, `node --check` (3 JS files), `git diff --check`. Live hardware validation of `v3.5.1`: `UNKNOWN`.
- **Untracked local helper (DO NOT commit to public repo):** `crostini-brya:~/IA-DATA/ha-ai-lights/diag-matter-node107.sh`.

## Live `nixcenter` Matter baseline (read-only audit)

- HA `2026.12.2` (rootless Podman), `matterjs-server` `1.6.1` (`matter.js/0.18.1`, Schema `15`, Wi-Fi `Matterine`, Thread off).
- 8 Tapo `Smart Multicolor Bulb` fw `1.3.0`: `LevelControl` FeatureMap `3`, `ColorControl` FeatureMap `25` (HS/XY/CT, no `EnhancedHue`), `Groups`/`GroupKeyManagement` Yes, `ScenesManagement`/`Groupcast` No.

## Next steps

1. Commit `v3.5.1` (code + tests + docs only, excluding `diag-matter-node107.sh`) and push `main` to GitHub.
2. On `crostini-brya` (tailnet `nixcenter`), deploy via `~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` and hard-reload HA UI (`Ctrl+Shift+R`).
3. Inside `matter-js` VM (`virsh console matter-js`), run `sudo systemctl restart matterjs-server` (no `nixcenter` reboot needed) to recover offline nodes `107` and `124` (power-cycle 5 s only if a Tapo bulb MCU stayed frozen).
4. Verify live `ai_director` stability with `matter_budget = 15` (zero `[peer-ack-missing]`, zero `Duplicate command`, zero watchdog reboots).
