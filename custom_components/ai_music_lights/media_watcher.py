"""Event-driven multi-source media watcher (Android Companion + Cast + Projector/TV)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event


@dataclass(frozen=True)
class MediaSnapshot:
    """Normalized active playback state across any HA media sensor or player."""

    is_playing: bool
    title: str
    artist: str
    media_type: str
    source_entity: str
    is_cinema: bool


def inspect_media_entity(entity_id: str, state_obj: Any) -> MediaSnapshot:
    """Inspect a Home Assistant media_player or Companion media_session sensor."""
    if state_obj is None:
        return MediaSnapshot(False, "", "", "music", entity_id, False)

    state_str = str(getattr(state_obj, "state", "")).strip().lower()
    if state_str in ("unavailable", "unknown", "off", "idle", "paused", "stopped", "standby", "none", ""):
        return MediaSnapshot(False, "", "", "music", entity_id, False)
    attrs = getattr(state_obj, "attributes", None) or {}
    is_playing = state_str in ("playing", "active")

    # Home Assistant Companion media_session sensors store playback in dynamic
    # per-package attributes such as media_title_com.soundcloud.android.
    title = str(attrs.get("media_title") or attrs.get("title") or "").strip()
    artist = str(attrs.get("media_artist") or attrs.get("artist") or "").strip()
    if not title:
        for k, v in attrs.items():
            if str(k).startswith("media_title") and v:
                title = str(v).strip()
                break
    if not artist:
        for k, v in attrs.items():
            if str(k).startswith("media_artist") and v:
                artist = str(v).strip()
                break

    if not is_playing and entity_id.startswith("sensor."):
        # Some Android versions set sensor state to package count or app name while
        # playback_state_<pkg> == "Playing".
        for k, v in attrs.items():
            if str(k).startswith("playback_state") and str(v).strip().lower() in ("playing", "active"):
                is_playing = True
                break

    media_type = str(attrs.get("media_content_type") or "music").strip().lower()
    is_cinema = is_playing and (
        media_type in ("movie", "tvshow", "video", "episode")
        or (
            any(tok in entity_id.lower() for tok in ("projector", "google_tv", "chromecast", "tv"))
            and media_type != "music"
            and bool(title)
        )
    )
    return MediaSnapshot(
        is_playing=is_playing,
        title=title,
        artist=artist,
        media_type=media_type or "music",
        source_entity=entity_id,
        is_cinema=is_cinema,
    )


class MediaWatcher:
    """Subscribes to state changes across prioritized media entities (zero polling)."""

    def __init__(
        self,
        hass: HomeAssistant,
        media_entities: list[str],
        on_change: Callable[[MediaSnapshot], None],
    ) -> None:
        self._hass = hass
        self._entities = list(dict.fromkeys(media_entities))
        self._on_change = on_change
        self._unsub: Callable[[], None] | None = None

    def get_active_snapshot(self) -> MediaSnapshot:
        """Return the highest-priority actively playing media source."""
        for eid in self._entities:
            snap = inspect_media_entity(eid, self._hass.states.get(eid))
            if snap.is_playing:
                return snap
        first = self._entities[0] if self._entities else ""
        return MediaSnapshot(False, "", "", "music", first, False)

    def start(self) -> None:
        if self._unsub is not None or not self._entities:
            return

        @callback
        def _handle_event(event: Event) -> None:
            self._on_change(self.get_active_snapshot())

        self._unsub = async_track_state_change_event(self._hass, self._entities, _handle_event)

    def stop(self) -> None:
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
