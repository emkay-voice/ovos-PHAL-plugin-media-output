"""What an output plugin is: a kind of speaker the house can play on.

An output plugin (entry point group ``opm.media.output``) knows one kind:
Chromecast and DLNA renderers found on the network, a Snapcast server's
groups, Home Assistant's media players. The manager asks it what outputs it
has, and tells it to play an address on one of them, to pause, stop or set
the volume. The speaker fetches the address itself; nothing is played by
OVOS.

An output's id is the plugin's own (a Chromecast's uuid, an entity id); the
manager makes it ``<plugin>:<id>`` on the bus.
"""
from __future__ import annotations

from typing import Any, Optional

ENTRY_POINT_GROUP = "opm.media.output"

#: what an output may be doing
STATES = ("idle", "playing", "paused", "unavailable")
#: what control() is asked
ACTIONS = ("pause", "resume", "stop")
#: what an output may be able to besides playing: be turned on and off, and choose an input or app
CAN = ("power", "source")


class OutputError(Exception):
    """An answer to give as {"ok": false, "error": {"code", "message"}}.

    Codes: not_found (no such output), unavailable (it is off or gone),
    failed (it said no), cannot (not something it does), invalid (a bad request)."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


class OutputPlugin:
    """Base class for output plugins.

    `config` is the plugin's settings (mycroft.conf, then what the control
    panel set); `bus` is the manager's, for a plugin that asks another
    plugin (Home Assistant's asks the link to HA)."""

    #: the plugin's name (its entry point name), the kind of its outputs
    name = ""
    #: what the control panel calls it
    display_name = ""
    #: a PHAL plugin it needs; without it the plugin is not started unless
    #: turned on in the control panel
    needs = ""

    def __init__(self, config: Optional[dict] = None, bus=None):
        self.config = config or {}
        self.bus = bus
        #: the manager sets this; call it when the outputs changed (one was
        #: found, went away, started or stopped playing)
        self.on_changed = lambda: None

    def outputs(self) -> list[dict[str, Any]]:
        """The outputs there are now: ``{"id", "name"}``, and when known
        ``"room"`` (where the plugin knows it is: HA's area, a Snapcast group's
        name), ``"state"`` (one of STATES) and ``"volume"`` (0–1). ``"video"``: it can
        show a picture from an address; ``"tv"``: it is a television; ``"can"``: which
        of CAN it does.

        Called often: answer from what is known, never wait long on the network."""
        return []

    def play(self, output_id: str, uri: str, meta: dict[str, Any]) -> None:
        """Play `uri` (an http(s) address the speaker fetches) on the output.
        `meta`: title, artist, album, image, mime when known, ``start`` (begin so
        many seconds in, where it can) and ``video`` (it is a picture). Raise
        OutputError when it can't."""
        raise OutputError("failed", "this plugin cannot play")

    def control(self, output_id: str, action: str) -> None:
        """pause, resume or stop."""
        raise OutputError("failed", f"this plugin cannot {action}")

    def set_volume(self, output_id: str, volume: float) -> None:
        """Volume 0–1."""
        raise OutputError("failed", "this plugin cannot set the volume")

    def power(self, output_id: str, on: bool) -> None:
        """Turn it on or off ("power" in its "can")."""
        raise OutputError("cannot", "power")

    def sources(self, output_id: str) -> list[str]:
        """The inputs and apps to choose from ("source" in its "can")."""
        return []

    def set_source(self, output_id: str, source: str) -> None:
        raise OutputError("cannot", "source")

    def channels(self, output_id: str) -> list[dict[str, Any]]:
        """The television channels it has itself (a tuner, IPTV): ``{"id", "name"}``, and when known ``"number"``, ``"now"`` and
        ``"next"`` (``{"title", "start", "end"}``, seconds since 1970). From what is known, like outputs()."""
        return []

    def library(self, output_id: str) -> list[dict[str, Any]]:
        """The user's own films and series there: ``{"id", "title", "kind"}`` ("film" or "series"), and ``"year"`` when known."""
        return []

    def play_item(self, output_id: str, item: str, meta: dict[str, Any]) -> None:
        """Play something of its own: the id of one of its channels or library items."""
        raise OutputError("cannot", "play_item")

    def state(self, output_id: str) -> dict[str, Any]:
        """What the output is doing: state, volume, and title/artist when known."""
        for o in self.outputs():
            if o.get("id") == output_id:
                return {"state": o.get("state", "idle"), "volume": o.get("volume")}
        raise OutputError("not_found", output_id)

    def status(self) -> dict[str, Any]:
        """For the control panel: anything the plugin wants to show (given as
        ``<name>_<key>`` in the page's status). ``ok`` false says it can't work
        now (no server, no Home Assistant)."""
        return {"ok": True}

    def shutdown(self) -> None:
        pass
