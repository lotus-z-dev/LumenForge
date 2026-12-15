"""LumenHardware: local hardware capability profiling, firmware invalidation, and anonymized export.

Privacy & security guarantees:
- All profiling data stays strictly in local memory/Home Assistant storage.
- ZERO automatic network transmission.
- Anonymized JSON export strips entity_ids, Matter node_ids, device names, IPs,
  and fabric IDs before producing a shareable hardware compatibility entry.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
import time
from typing import Any

from .matter_native import (
    CLUSTER_GROUP_KEY_MGMT,
    CLUSTER_GROUPCAST,
    CLUSTER_GROUPS,
    COLOR_FEAT_CT,
    COLOR_FEAT_ENHANCED_HUE,
    COLOR_FEAT_HS,
    COLOR_FEAT_XY,
    MatterNodeTarget,
)


@dataclass
class HardwareProfile:
    """Observed capability & stability record for one physical Matter bulb."""

    entity_id: str
    vendor: str
    model: str
    firmware_version: str
    transport: str  # "wifi" | "thread" | "bridge" | "unknown"
    level_feature_map: int
    color_feature_map: int
    supports_hs: bool
    supports_enhanced_hue: bool
    supports_xy: bool
    supports_ct: bool
    supports_groups: bool
    supports_group_key_mgmt: bool
    supports_groupcast: bool
    supports_batched_invoke: bool
    p50_ms: float = 0.0
    p95_ms: float = 0.0
    jitter_ms: float = 0.0
    error_rate_pct: float = 0.0
    anomalies: list[str] = field(default_factory=list)
    profile_hash: str = ""
    invalidations: int = 0
    validated_at: float = field(default_factory=time.time)


def compute_hardware_hash(
    vendor: str,
    model: str,
    firmware_version: str,
    level_feature_map: int,
    color_feature_map: int,
    clusters: tuple[int, ...],
) -> str:
    raw = (
        f"{vendor}|{model}|{firmware_version}|"
        f"{level_feature_map}|{color_feature_map}|{sorted(set(clusters))}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class HardwareProfileRegistry:
    """Local compatibility registry with automatic firmware/feature-map invalidation."""

    def __init__(self) -> None:
        self._profiles: dict[str, HardwareProfile] = {}

    def register_or_update(
        self,
        target: MatterNodeTarget,
        *,
        transport: str = "wifi",
        supports_batched_invoke: bool = True,
        p50_ms: float = 0.0,
        p95_ms: float = 0.0,
        jitter_ms: float = 0.0,
        error_rate_pct: float = 0.0,
        anomaly: str | None = None,
    ) -> tuple[HardwareProfile, bool]:
        """Register or refresh profile; returns (profile, invalidated_or_changed)."""
        ep0 = set(target.clusters_ep0)
        ep1 = set(target.clusters_ep1)
        all_clusters = tuple(sorted(ep0 | ep1))
        new_hash = compute_hardware_hash(
            target.vendor,
            target.product,
            target.software_version,
            target.level_feature_map,
            target.color_feature_map,
            all_clusters,
        )

        prev = self._profiles.get(target.entity_id)
        invalidated = False
        inv_count = prev.invalidations if prev else 0
        anomalies = list(prev.anomalies) if prev else []

        if prev is not None and prev.profile_hash != new_hash:
            invalidated = True
            inv_count += 1
            anomalies = []
        if anomaly and anomaly not in anomalies and len(anomalies) < 16:
            anomalies.append(anomaly[:80])

        prof = HardwareProfile(
            entity_id=target.entity_id,
            vendor=str(target.vendor)[:64],
            model=str(target.product)[:64],
            firmware_version=str(target.software_version)[:32],
            transport=str(transport)[:16],
            level_feature_map=int(target.level_feature_map),
            color_feature_map=int(target.color_feature_map),
            supports_hs=bool(target.color_feature_map & COLOR_FEAT_HS),
            supports_enhanced_hue=bool(target.color_feature_map & COLOR_FEAT_ENHANCED_HUE),
            supports_xy=bool(target.color_feature_map & COLOR_FEAT_XY),
            supports_ct=bool(target.color_feature_map & COLOR_FEAT_CT),
            supports_groups=(CLUSTER_GROUPS in ep1),
            supports_group_key_mgmt=(CLUSTER_GROUP_KEY_MGMT in ep0),
            supports_groupcast=(CLUSTER_GROUPCAST in ep0 or CLUSTER_GROUPCAST in ep1),
            supports_batched_invoke=bool(supports_batched_invoke),
            p50_ms=round(float(p50_ms), 1),
            p95_ms=round(float(p95_ms), 1),
            jitter_ms=round(float(jitter_ms), 1),
            error_rate_pct=round(max(0.0, min(100.0, float(error_rate_pct))), 2),
            anomalies=anomalies,
            profile_hash=new_hash,
            invalidations=inv_count,
            validated_at=time.time(),
        )
        self._profiles[target.entity_id] = prof
        return (prof, invalidated)

    def get_compatibility_matrix(self) -> list[dict[str, Any]]:
        return [asdict(p) for p in self._profiles.values()]

    def export_anonymized_json(self) -> str:
        """Export hardware capabilities & observed timings with ALL identifying fields stripped."""
        anon_entries = []
        for prof in self._profiles.values():
            anon_entries.append({
                "vendor": prof.vendor,
                "model": prof.model,
                "firmware_version": prof.firmware_version,
                "transport": prof.transport,
                "level_feature_map": prof.level_feature_map,
                "color_feature_map": prof.color_feature_map,
                "supports_hs": prof.supports_hs,
                "supports_enhanced_hue": prof.supports_enhanced_hue,
                "supports_xy": prof.supports_xy,
                "supports_ct": prof.supports_ct,
                "supports_groups": prof.supports_groups,
                "supports_group_key_mgmt": prof.supports_group_key_mgmt,
                "supports_groupcast": prof.supports_groupcast,
                "supports_batched_invoke": prof.supports_batched_invoke,
                "observed_p50_ms": prof.p50_ms,
                "observed_p95_ms": prof.p95_ms,
                "observed_jitter_ms": prof.jitter_ms,
                "error_rate_pct": prof.error_rate_pct,
                "anomalies": list(prof.anomalies),
            })
        return json.dumps(
            {
                "schema": "lumenforge_hardware_compat_v1",
                "upload_policy": "manual_local_export_only",
                "entries": anon_entries,
            },
            indent=2,
        )
