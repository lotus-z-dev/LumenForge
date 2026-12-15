# Matter Groupcast & Groups Manager (`matter_groupcast.py`)

## Specification & Protocol Reality
- **Matter `Groups` (`0x0004`) + `GroupKeyManagement` (`0x003F`):** Standardized Matter 1.x cluster pair for multicast group addressing under fabric group keys (present on inspected Tapo `Smart Multicolor Bulb` fw `1.3.0`).
- **Matter 1.6.1 `Groupcast` (`0x0065`):** Formalizes groupcast provisioning across Wi-Fi/Thread nodes in `matter.js/0.18.x` (not yet exposed on all commercial bulb firmwares or as a dedicated WS invoke API in verified `matter-server/1.6.1` Schema `15`).

## Safe Architecture in LumenForge
1. **Strict Read-Only Capability Inspection (`inspect_group_capability`):** Classifies each bulb as `matter_1_6_groupcast`, `matter_1_x_groups`, or `unicast_only`. Never modifies controller databases or reads fabric secrets.
2. **Automatic Unicast Fallback (`plan_group`):** Drops transparently to parallel synchronized unicast whenever:
   - `matterjs-server` lacks a multicast WS invoke command (`Schema 15`),
   - Any group member lacks support or has an open circuit breaker,
   - Target colors differ per bulb (e.g., spatial room chases), or
   - A bulb has been downgraded due to missed state reconciliations (`record_reconciliation_mismatch`).
3. **Upstream Readiness:** Draft API specification for Schema `16` prepared locally in [docs/UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md](UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md) (not submitted publicly without owner consent).
