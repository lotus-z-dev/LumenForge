# LumenForge — Handoff (`CONTEXTE.md`, 2026-12-22)

Full history archived at `IA-DATA/.contexte-archives/ha-ai-lights/CONTEXTE_2026-12-21.md`. Zero secrets.

## 1. Repo & Rollback

- **Repo:** `~/IA-DATA/ha-ai-lights` (`git@github.com:lotus-z-dev/LumenForge.git`), branch `main`, version `3.7.1`.
- **Rollback (`0600` on `crostini-brya`):** tag `backup/v2.0.0-pre-nextgen` (`1c5ede1`), archive `~/IA-DATA/staging/lumenforge-backup-v2.0.0-1c5ede1.tar.gz` (SHA-256 `ef8ad3dc4211b740ccab4d8eeb153616cf3d8b7c3f0f5556b7b91a3a3aa3da8d`). Checkpoints `phase1..10`, `v3.0.0..v3.7.0` in Git.
- **Untracked local diagnostics (DO NOT commit):** `diag-matter-node107.sh`, `diag-lumenforge-logs.sh` (fixed to print `0/40/22` `max_paths` + `0/40/21` `spec_ver`).

## 2. Matter / Tapo Stability & Node Addressing (`v3.7.0` -> `v3.7.1`)

- **Live `v3.7.0` result on `nixcenter` (`PASS` for stability, 2026-12-22 08:45Z):** All **8/8 active Tapo bulbs** (`106, 107, 108, 110, 112, 113, 114, 124`) stayed **`avail=True`** with zero watchdog reboot loops! Fixing `0/40/21` (`SpecificationVersion = 16973824`) -> `0/40/22` (`MaxPathsPerInvoke = 1`), calm Tapo pacing (`1.25 Hz` max / `1.0 Hz` start / `400 ms` post-ACK / `60 ms` global / `10 min 0.75 Hz` thermal cool-down), and offline-safe scene restore eliminated the offline cascade.
- **Root cause fixed in `v3.7.1` (entryway ceiling `#1` stuck white with `code=0: Operation aborted`):**
  - HA Matter 2026 emits `unique_id` as `<16-hex-fabric>-<16-hex-node>-MatterNodeDevice-...` (3rd token is `MatterNodeDevice`, not digits). `_ENTITY_UID_RE` never matched, so discovery always fell back to the unordered `device.identifiers` set.
  - Because the entryway ceiling HA device carried BOTH dead orphaned Node `105` (`avail=False`) and re-commissioned live Node `124` (`avail=True`), LumenForge bound entryway light `#1` to dead Node `105` -> instant `code=0: Operation aborted` (`60s..300s` breaker) while live Node `124` remained untouched in solid white.
  - **`v3.7.1` fix (`matter_native.py`):** `parse_matter_entity_address()` now parses `<16-hex>-<16-hex>-MatterNodeDevice[-<ep>]...` directly from `unique_id` (exact live `node_id=124`), AND deterministically selects `max(candidate_nodes)` in the `device_identifiers` fallback.
- **External device notes:** Google TV Streamer offline in HA is unrelated to LumenForge (`MediaWatcher` is read-only; zero Cast crash logs). Tapo bulbs carry `fabrics=1` (HA only, not Google Home 2026).

## 3. Curated Signature Effects, Holiday Themes & Spatial Layout (`v3.7.0`)

- **Curated 17-entry catalog (`SHOW_EFFECTS`):**
  - *Signature Strip Loops:* `ai_director` (Auto + holiday keyword detection), `neon_pulse` (1 s Electric Violet <-> 1 s Crisp White <-> 2% blackout dip), `wave_cascade` (`#1..#N` / group domino wave), `contrast_surge`, `police_laser`, `lightning_storm`, `hyper_strobe`, `concert_drop`, `cyberpunk_overdrive`.
  - *Seasonal Holidays:* `christmas_magic`, `valentine_passion` (`lub-dub` heartbeat), `saint_jean` (pure Bleu Fleurdelisé & Blanc Pur), `halloween_haunt`.
  - *Deep High-Contrast Hypnosis:* `hypnotic_abyss`, `pendulum_trance`, `aurora_breath` (0.1 Hz), `cinema_ambient`.
  - All legacy effect IDs remain supported via `canonical_effect()`; added `violet_white`, `christmas`, `valentine`, `saint_jean`, `halloween` palettes.
- **Spatial modes & LumenStudio UI:** `ordered`, `uniform`, `groups`, `ha_areas`; `#1..#N` ordering, custom groups, and `group_order` in LumenStudio `Order & Groups` tab (admin-only WS `ai_music_lights/set_light_layout`, live apply without WS reload) and HA OptionsFlow Step 2 (`light_layout`). 3-category Effects UI; `Effect Contrast` `0–200%`.

## 4. Verification & Pending Actions

- **Offline verification (`PASS`):** `84/84` Python `unittest` (incl. `TestV371MatterNodeDeviceAddressFix` for `MatterNodeDevice` `unique_id` + multi-node `105`/`124` device binding), `6/6` JS `node --test`, `node --check` (3 JS files), `git diff --check`, secret scan clean.
- **Live target (`UNKNOWN` — next steps):**
  1. Push `main` and deploy `v3.7.1` from `crostini-brya` via `git -C ~/IA-DATA/ha-ai-lights push origin main && ~/IA-DATA/ha-ai-lights/deploy-to-nixcenter.sh` + browser `Ctrl+Shift+R`.
  2. Verify entryway ceiling `#1` (live Node `124`) animates immediately in sync with the other 7 bulbs and produces zero `Operation aborted` warnings.
  3. Optionally remove orphaned disabled Node `105` (`NoSharedTrustRoots`) in HA Matter UI.
