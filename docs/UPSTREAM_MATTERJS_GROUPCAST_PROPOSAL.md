# Draft Upstream Proposal for `matter-js/matterjs-server`: Groupcast & Safe Group Invoke WS Commands

> **Status:** Local technical draft ONLY (NOT submitted publicly; awaiting explicit owner review/authorization).
> **Grounded against live verification (Dec 15, 2026):** `matter-server/1.6.1` (`matter.js/0.18.1`), WebSocket Schema `15`, Home Assistant `2026.12.2`.

---

## 1. Problem Statement

On verified live Matter Wi-Fi lighting networks (`matter-server/1.6.1` + `matter.js/0.18.1`, Schema `15`), `matter.js` internally supports Matter 1.6.1 Groupcast and Matter 1.x `Groups` (`0x0004`) / `GroupKeyManagement` (`0x003F`) primitives.

However, at the WebSocket API boundary exposed by `matterjs-server` (`schema_version: 15`):
1. Clients can send single-node `device_command` or `batched_device_commands` (`InvokeRequest` coalesced per target `node_id`).
2. There is **no high-level WebSocket command** to orchestrate group key provisioning (`GroupKeyManagement`) and invoke synchronized multicast group commands (`groupcast_invoke` / `group_device_command`) across a set of authorized lighting nodes without having external clients tamper with controller internals or fabric secrets.

For real-time music lighting across 6–20 smart bulbs, synchronized cues (strobes, drops, room-wide brightness transitions) sent as sequential or parallel unicast CASE sessions amplify Wi-Fi airtime contention and inter-bulb skew compared to a single multicast Groupcast transmission.

---

## 2. Empirical Reality Observed on Commercial Bulbs

On tested Matter Wi-Fi bulbs (Tapo Smart Multicolor Bulb firmware `1.3.0`):
- Endpoint `0` exposes `GroupKeyManagement` (`0x003F`).
- Endpoint `1` exposes `Groups` (`0x0004`), `LevelControl` (`0x0008`, FeatureMap `3`), `ColorControl` (`0x0300`, FeatureMap `25`).
- Endpoint `0`/`1` do **not** yet expose the Matter 1.6.1 `Groupcast` (`0x0065`) cluster on current firmware (`1.3.0`), though legacy Matter `Groups` (`0x0004`) + `GroupKeyManagement` (`0x003F`) are present.

Therefore, any upstream `matterjs-server` design must support **both**:
1. Matter 1.6.1 `Groupcast` (`0x0065`) when nodes expose it, AND
2. Standard Matter 1.x `Groups` (`0x0004`) + `GroupKeyManagement` (`0x003F`) multicast group sessions with transparent unicast fallback when a node lacks support or misses state reconciliation.

---

## 3. Proposed Schema 16 WebSocket API (Draft)

1. **`get_groupcast_capabilities`**
   - Input: `{ "node_ids": [105, 106, ...] }` (optional)
   - Returns per-node standardized flags: `has_groups` (`0x0004`), `has_group_key_mgmt` (`0x003F`), `has_groupcast` (`0x0065`), `max_groups`, without exposing any fabric root keys or IPKs.
2. **`sync_logical_group`**
   - Input: `{ "group_id": 1001, "group_name": "lumen_sync_1", "members": [{ "node_id": 105, "endpoint_id": 1 }, ...] }`
   - Controller internally manages keyset binding via `GroupKeyManagement` (`KeySetWrite` / `GroupKeyMap`) and endpoint membership via `Groups` (`AddGroup` / `RemoveGroup`) strictly within the controller's active fabric. Never exports keys over WS.
3. **`group_device_command`**
   - Input: `{ "group_id": 1001, "commands": [{ "cluster_id": 8, "command_name": "MoveToLevelWithOnOff", "payload": { "level": 200, "transitionTime": 5 } }] }`
   - Dispatches one encrypted Matter group multicast message when multicast session is valid; returns `{ "dispatched_mode": "groupcast" | "unicast_fallback", "member_count": N }` so callers can trigger periodic state reconciliation.

---

## 4. Minimal Reproduction & Verification Plan (Draft)

Before submitting any upstream issue/PR (only after explicit owner authorization):
1. Isolate a minimal reproduction fixture in `matter.js/0.18.1` commissioning two virtual `@matter/main` lighting nodes.
2. Verify `GroupKeyManagement` + `Groups.addGroup` / `Groupcast` behavior under encrypted fabric multicast vs `batched_device_commands` unicast.
3. Measure packet counts and inter-node skew on localhost virtual fabric and attach reproducible test script to the upstream proposal.
