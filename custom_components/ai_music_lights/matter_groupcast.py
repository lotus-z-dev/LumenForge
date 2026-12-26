"""Matter Groupcast & Groups Cluster (0x0004) manager with strict unicast fallback.

Security & specification invariants:
- Never reads or exports Matter fabric keys or modifies controller databases directly.
- Honestly separates Matter 1.x Groups (0x0004) + GroupKeyManagement (0x003F) from
  Matter 1.6.1 Groupcast (0x0065), and falls back automatically to parallel unicast whenever:
  1. matterjs-server lacks a high-level multicast groupcast invoke WS API (true on Schema 15),
  2. any member bulb lacks Groups/GroupKeyManagement/Groupcast clusters or is offline,
  3. any member bulb has an open circuit breaker,
  4. an effect requires distinct per-bulb colors (spatial wave / per-bulb chase).
- Tracks periodic unicast state reconciliation because Matter multicast lacks per-node ACKs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any

from .matter_native import (
    CLUSTER_GROUP_KEY_MGMT,
    CLUSTER_GROUPCAST,
    CLUSTER_GROUPS,
    CLUSTER_SCENES_MGMT,
    MatterNodeTarget,
)

MIN_MATTER_GROUP_ID = 0x0001
MAX_MATTER_GROUP_ID = 0xFEFF


@dataclass(frozen=True)
class GroupCapabilityReport:
    """Discovered group/multicast readiness for a single Matter node."""

    node_id: int
    entity_id: str
    has_groups_cluster: bool
    has_group_key_mgmt: bool
    has_scenes_mgmt: bool
    has_groupcast_cluster: bool
    tier: str  # "matter_1_6_groupcast" | "matter_1_x_groups" | "unicast_only"


def inspect_group_capability(target: MatterNodeTarget) -> GroupCapabilityReport:
    """Inspect standard Matter cluster IDs to classify node multicast readiness."""
    ep0 = set(target.clusters_ep0)
    ep1 = set(target.clusters_ep1)
    has_groups = CLUSTER_GROUPS in ep1
    has_gkm = CLUSTER_GROUP_KEY_MGMT in ep0
    has_scenes = CLUSTER_SCENES_MGMT in ep1
    has_groupcast = CLUSTER_GROUPCAST in ep0 or CLUSTER_GROUPCAST in ep1

    if has_groupcast and has_gkm:
        tier = "matter_1_6_groupcast"
    elif has_groups and has_gkm:
        tier = "matter_1_x_groups"
    else:
        tier = "unicast_only"

    return GroupCapabilityReport(
        node_id=target.node_id,
        entity_id=target.entity_id,
        has_groups_cluster=has_groups,
        has_group_key_mgmt=has_gkm,
        has_scenes_mgmt=has_scenes,
        has_groupcast_cluster=has_groupcast,
        tier=tier,
    )


def _validate_group_id(group_id: int) -> int:
    gid = int(group_id)
    if gid < MIN_MATTER_GROUP_ID or gid > MAX_MATTER_GROUP_ID:
        raise ValueError(f"Group ID must stay within Matter range {MIN_MATTER_GROUP_ID}..{MAX_MATTER_GROUP_ID}")
    return gid


def build_add_group_cmd(group_id: int, group_name: str = "") -> dict[str, Any]:
    """Build standard Matter Groups (0x0004) AddGroup command (no secrets touched)."""
    gid = _validate_group_id(group_id)
    safe_name = str(group_name or "")[:16]
    return {
        "cluster_id": CLUSTER_GROUPS,
        "command_name": "AddGroup",
        "payload": {"groupID": gid, "groupName": safe_name},
    }


def build_view_group_membership_cmd(group_ids: list[int] | None = None) -> dict[str, Any]:
    """Build standard Matter Groups (0x0004) GetGroupMembership query."""
    clean_ids = [_validate_group_id(g) for g in (group_ids or [])]
    return {
        "cluster_id": CLUSTER_GROUPS,
        "command_name": "GetGroupMembership",
        "payload": {"groupList": clean_ids},
    }


def build_remove_group_cmd(group_id: int) -> dict[str, Any]:
    """Build standard Matter Groups (0x0004) RemoveGroup command."""
    gid = _validate_group_id(group_id)
    return {
        "cluster_id": CLUSTER_GROUPS,
        "command_name": "RemoveGroup",
        "payload": {"groupID": gid},
    }


@dataclass
class LogicalGroup:
    """Logical light group with automatic safe unicast fallback and drift reconciliation."""

    group_id: int
    name: str
    entity_ids: tuple[str, ...]
    node_ids: tuple[int, ...] = ()
    effective_transport: str = "unicast_fallback"
    fallback_reason: str = "server_groupcast_api_unavailable"
    last_reconcile_ts: float = field(default_factory=time.monotonic)


class MatterGroupManager:
    """Coordinates Matter logical groups, capability checks, reconciliation, and safe unicast fallback."""

    def __init__(
        self,
        *,
        server_supports_groupcast_invoke: bool = False,
        reconcile_interval_sec: float = 8.0,
        max_drift_mismatches: int = 3,
    ) -> None:
        self._server_supports_groupcast_invoke = bool(server_supports_groupcast_invoke)
        self._reconcile_interval_sec = max(2.0, float(reconcile_interval_sec))
        self._max_drift_mismatches = max(1, int(max_drift_mismatches))

        self._capabilities: dict[str, GroupCapabilityReport] = {}
        self._groups: dict[int, LogicalGroup] = {}
        self._drift_counts: dict[str, int] = {}
        self._downgraded_entities: set[str] = set()
        self.reconciliations_performed = 0
        self.unicast_fallbacks_triggered = 0

    def set_server_groupcast_support(self, supported: bool) -> None:
        self._server_supports_groupcast_invoke = bool(supported)

    def inspect_targets(self, targets: list[MatterNodeTarget]) -> dict[str, GroupCapabilityReport]:
        reports: dict[str, GroupCapabilityReport] = {}
        for tgt in targets:
            reports[tgt.entity_id] = inspect_group_capability(tgt)
        self._capabilities = reports
        return reports

    def plan_group(
        self,
        group_id: int,
        name: str,
        entity_ids: list[str],
        *,
        targets: dict[str, MatterNodeTarget] | None = None,
        per_bulb_colors_differ: bool = False,
        open_circuit_entities: set[str] | None = None,
    ) -> LogicalGroup:
        """Determine whether multicast Groupcast is valid or must fall back to synchronized unicast."""
        gid = _validate_group_id(group_id)
        eids = tuple(dict.fromkeys(entity_ids))
        broken = open_circuit_entities or set()
        node_ids: list[int] = []
        reason = ""

        if len(eids) < 2:
            reason = "single_bulb_unicast_sufficient"
        elif per_bulb_colors_differ:
            reason = "heterogeneous_spatial_targets_require_unicast"
        elif not self._server_supports_groupcast_invoke:
            reason = "server_groupcast_api_unavailable"
        elif any(eid in broken for eid in eids):
            reason = "member_circuit_breaker_open"
        elif any(eid in self._downgraded_entities for eid in eids):
            reason = "member_downgraded_after_reconciliation_drift"
        else:
            for eid in eids:
                cap = self._capabilities.get(eid)
                tgt = targets.get(eid) if targets else None
                if tgt is not None:
                    if tgt.available is not True:
                        reason = f"member_unavailable:{eid}"
                        break
                    node_ids.append(tgt.node_id)
                if cap is None:
                    reason = f"missing_capability_profile:{eid}"
                    break
                if cap.tier != "matter_1_6_groupcast" and cap.tier != "matter_1_x_groups":
                    reason = f"unsupported_node_group_tier:{eid}"
                    break

        if not reason and self._server_supports_groupcast_invoke:
            effective = "groupcast"
        else:
            effective = "unicast_fallback"
            self.unicast_fallbacks_triggered += 1

        grp = LogicalGroup(
            group_id=gid,
            name=str(name)[:32],
            entity_ids=eids,
            node_ids=tuple(node_ids),
            effective_transport=effective,
            fallback_reason=reason or "none",
        )
        self._groups[gid] = grp
        return grp

    def needs_reconciliation(self, group_id: int, now: float | None = None) -> bool:
        grp = self._groups.get(group_id)
        if grp is None or grp.effective_transport != "groupcast":
            return False
        t = time.monotonic() if now is None else float(now)
        return (t - grp.last_reconcile_ts) >= self._reconcile_interval_sec

    def mark_reconciled(self, group_id: int, now: float | None = None) -> None:
        grp = self._groups.get(group_id)
        if grp is not None:
            grp.last_reconcile_ts = time.monotonic() if now is None else float(now)
            self.reconciliations_performed += 1

    def record_reconciliation_mismatch(self, entity_id: str) -> bool:
        """Track missed multicast updates; returns True if bulb is downgraded to unicast."""
        cnt = self._drift_counts.get(entity_id, 0) + 1
        self._drift_counts[entity_id] = cnt
        if cnt >= self._max_drift_mismatches:
            self._downgraded_entities.add(entity_id)
            return True
        return False

    def clear_downgrade(self, entity_id: str) -> None:
        self._drift_counts.pop(entity_id, None)
        self._downgraded_entities.discard(entity_id)

    def get_telemetry(self) -> dict[str, Any]:
        return {
            "server_supports_groupcast_invoke": self._server_supports_groupcast_invoke,
            "inspected_nodes": len(self._capabilities),
            "logical_groups": [
                {
                    "group_id": g.group_id,
                    "name": g.name,
                    "members": len(g.entity_ids),
                    "effective_transport": g.effective_transport,
                    "fallback_reason": g.fallback_reason,
                }
                for g in self._groups.values()
            ],
            "downgraded_entities": sorted(self._downgraded_entities),
            "reconciliations_performed": self.reconciliations_performed,
            "unicast_fallbacks_triggered": self.unicast_fallbacks_triggered,
        }
