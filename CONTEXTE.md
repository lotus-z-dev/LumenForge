# LumenForge — Handoff (`CONTEXTE.md`, 2026-12-22)

Full history archived at `IA-DATA/.contexte-archives/ha-ai-lights/CONTEXTE_2026-12-21.md`. Zero secrets.

## 1. Repo & Rollback

- **Repo:** `~/IA-DATA/ha-ai-lights` (`git@github.com:lotus-z-dev/LumenForge.git`), branch `main`, version `3.7.0`.
- **Rollback (`0600` on `crostini-brya`):** tag `backup/v2.0.0-pre-nextgen` (`1c5ede1`), archive `~/IA-DATA/staging/lumenforge-backup-v2.0.0-1c5ede1.tar.gz` (SHA-256 `ef8ad3dc4211b740ccab4d8eeb153616cf3d8b7c3f0f5556b7b91a3a3aa3da8d`). Checkpoints `phase1..10`, `v3.0.0..v3.5.2` in Git.
- **Untracked local diagnostics (DO NOT commit):** `diag-matter-node107.sh`, `diag-lumenforge-logs.sh`.

## 2. Matter / Tapo Stability (Empirical Root Causes & `v3.7.0` Fixes)

- **Live audit (`v3.6.0` on `nixcenter`, 2026-12-22):** HA `2026.12.2` + `matterjs-server` `1.6.1` (`matter.js/0.18.1`, Schema `15`, Wi-Fi `Matterine`), 14 total Matter nodes (8 active Tapo bulbs fw `1.3.0` + 1 disabled orphan `105` + 5 non-light nodes: Tapo IR Hub `109`, 2x Kasa plugs `111`/`115`, 2x Amazon plugs `116`/`117`). All 5 non-light nodes stayed `avail=True` (Kasa `111` at `127,990 s` uptime) and `PaysDesSupplices` stayed healthy (`675 MiB` RAM free, `avahi_up=true`).
  - **Smoking gun fixed in `v3.7.0`:** `matter_native.py` read BasicInformation `0/40/21` (`SpecificationVersion` = `16973824` = Matter 1.3.0) instead of `0/40/22` (`MaxPathsPerInvoke` = `1`), silently setting `max_paths_per_invoke = 16` on every Tapo bulb! That bypassed `single_cluster_only` AND re-enabled the `300 s` Universal Mode ban on `TimeoutError`, causing repeated watchdog reboots (`up_s = 6..10 s`, `reboots +3..+5`) and `hostapd` inactivity deauths.
  - **`v3.7.0` stability fixes (Step 1 done):**
    1. `matter_native.py`: read `0/40/22` (`MaxPathsPerInvoke`) with strict `1 <= val <= 16` sanity check (defaults to `1` on missing or out-of-spec values).
    2. `scheduler.py`: calmer Tapo-safe envelope (`1.25 Hz` max, `1.0 Hz` start, `400 ms` post-ACK gap, `60 ms` global inter-dispatch spacing, burst `1.5`, `60 s` breaker, `15 s` post-reconnection warmup) + 10-minute `0.75 Hz` post-timeout thermal cool-down (`in_cooldown`).
    3. `preemption.py`: skip `scene.turn_on` restore if no snapshotted lights are online, avoiding restore timeout bursts.
  - **External device notes:** Google TV Streamer offline in HA is unrelated to LumenForge (`MediaWatcher` is read-only; zero Cast crash logs). Tapo bulbs carry `fabrics=1` (HA only, not Google Home 2026); test flipping wall switches one-by-one (15 s apart) to isolate electrical transient vs simultaneous mDNS burst.

## 3. Curated Signature Effects, Holiday Themes & Spatial Layout (`v3.7.0`)

- **Curated 17-entry catalog (`SHOW_EFFECTS`, Step 2 done):**
  - *Signature Strip Loops:* `ai_director` (Auto, with holiday keyword detection for Christmas, Valentine's, Saint-Jean-Baptiste, Halloween), `neon_pulse` (1 s Electric Violet <-> 1 s Crisp White <-> 2% blackout dip), `wave_cascade` (ordered `#1..#N` / group domino wave), `contrast_surge` (180-deg 100%<->2% inversions), `police_laser`, `lightning_storm`, `hyper_strobe` (locked 3-color phrase strobe), `concert_drop`, `cyberpunk_overdrive` (3-step Magenta/Cyan/UV loop).
  - *Seasonal Holidays:* `christmas_magic` (Emerald/Red/Gold wave/Snow sparkle), `valentine_passion` (Ruby/Rose/Pearl `lub-dub` heartbeat), `saint_jean` (pure Bleu Fleurdelisé & Blanc Pur wave + white firework burst), `halloween_haunt` (Pumpkin/Purple swells + 0 ms Toxic Lime/Ghost jump-scare).
  - *Deep High-Contrast Hypnosis:* `hypnotic_abyss` (slow 100%<->2% Deep Indigo vs Molten Gold wave), `pendulum_trance` (100% Gold focal beam over 3% Cobalt abyss), `aurora_breath` (0.1 Hz 4 s/0.5 s/5 s Emerald->Cyan->Violet breathing), `cinema_ambient`.
  - All legacy effect IDs remain supported via `canonical_effect()` / `EFFECTS`; added `violet_white`, `christmas`, `valentine`, `saint_jean`, `halloween` palettes.
- **Spatial modes, numbering, groups & LumenStudio UI (Step 3 done):** `ordered`, `uniform`, `groups`, `ha_areas`; `#1..#N` ordering, custom groups, and `group_order` persisted via LumenStudio `Order & Groups` tab (admin-only WS `ai_music_lights/set_light_layout`, live apply without WS reload, with `in_cooldown` thermal health dot) and HA OptionsFlow Step 2 (`light_layout`). LumenStudio Effects tab organized into 3 categories (Shows & Rhythm, Holidays, Hypnosis & Contemplation). Strict configured-entity allowlist; `Effect Contrast` `0–200%`.

## 4. Verification & Pending Actions

- **Offline verification (`PASS` — Step 4):** `82/82` Python `unittest` (incl. `0/40/21` vs `0/40/22` regression, `0.75 Hz` thermal cool-down, all 16 curated shows & holiday auto-classification), `6/6` JS `node --test`, `node --check` (3 JS files), `git diff --check`, secret scan clean.
- **Live target (`UNKNOWN` — next steps):**
  1. Push `main` and deploy `v3.7.0` from `crostini-brya` via `~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` + browser `Ctrl+Shift+R`.
  2. Power-cycle the 5 offline Tapo wall switches **one switch at a time (15 s apart)** to bring bulbs back online cleanly and verify whether Google Home 2026 stays up (isolating electrical transient vs simultaneous mDNS burst).
  3. After 30+ min of active shows (`Néon Mauve & Blanc`, `Vague Domino`, `Noël`, `Saint-Jean-Baptiste`, `Abysse Hypnotique`), re-run `bash ~/IA-DATA/ha-ai-lights/diag-lumenforge-logs.sh` to confirm `max_paths=1` detection, zero timeouts, zero reboots, and zero offline bulbs.
  4. Remove orphaned node `105` (`NoSharedTrustRoots`) in HA Matter.
