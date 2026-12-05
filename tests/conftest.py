"""The package is installed (pip install -e .)."""
import json
import threading

import pytest
from ovos_bus_client.message import Message

from ovos_phal_plugin_media_output import OutputError, OutputPlugin


class FakeBus:
    """Enough of a MessageBusClient: on/emit/wait_for_response, and a record of what was emitted."""

    def __init__(self):
        self.handlers = {}
        self.emitted = []
        self.lock = threading.Lock()

    def on(self, msg_type, handler):
        self.handlers.setdefault(msg_type, []).append(handler)

    def remove(self, msg_type, handler):
        if handler in self.handlers.get(msg_type, []):
            self.handlers[msg_type].remove(handler)

    def once(self, msg_type, handler):
        self.on(msg_type, handler)

    def emit(self, message):
        json.dumps(message.data)                 # what goes on the bus must be JSON
        with self.lock:
            self.emitted.append(message)
        for h in list(self.handlers.get(message.msg_type, [])):
            h(message)

    def wait_for_response(self, message, reply_type=None, timeout=3.0):
        reply_type = reply_type or message.msg_type + ".response"
        got = []
        handler = got.append
        self.on(reply_type, handler)
        self.emit(message)
        self.remove(reply_type, handler)
        return got[0] if got else None

    def ask(self, msg_type, data=None):
        return self.wait_for_response(Message(msg_type, data or {}), msg_type + ".response").data

    def all(self, msg_type):
        with self.lock:
            return [m for m in self.emitted if m.msg_type == msg_type]


class FakeOutputs(OutputPlugin):
    """Outputs that remember what they were told."""

    def __init__(self, name, outputs, config=None, bus=None):
        super().__init__(config, bus)
        self.name = name
        self.display_name = name.title()
        self.found = {o["id"]: dict(o) for o in outputs}
        self.calls = []

    def outputs(self):
        return list(self.found.values())

    def _get(self, oid):
        if oid not in self.found:
            raise OutputError("not_found", oid)
        return self.found[oid]

    def play(self, oid, uri, meta):
        self.calls.append(("play", oid, uri, meta))
        self._get(oid)["state"] = "playing"

    def control(self, oid, action):
        self.calls.append((action, oid))
        self._get(oid)["state"] = {"pause": "paused", "resume": "playing", "stop": "idle"}[action]

    def set_volume(self, oid, volume):
        self.calls.append(("volume", oid, volume))
        self._get(oid)["volume"] = volume


@pytest.fixture
def bus():
    return FakeBus()


@pytest.fixture
def house(bus, tmp_path):
    """A house with a Chromecast in the living room (from the panel), Snapcast's
    kitchen group (the plugin knows its room) and one speaker with no room."""
    from ovos_phal_plugin_media_output import MediaOutputPlugin

    def make(config=None):
        def make_cast(conf=None, on_bus=None):
            return FakeOutputs("cast", [{"id": "c1", "name": "Stuehøjttaler", "volume": 0.4},
                                        {"id": "c2", "name": "Kontor"}], conf, on_bus)

        def make_snap(conf=None, on_bus=None):
            return FakeOutputs("snapcast", [{"id": "g1", "name": "Køkken-gruppe", "room": "Køkken"}],
                               conf, on_bus)
        cast, snap = make_cast(), make_snap()
        conf = {"data_dir": str(tmp_path), "rooms": {"cast:c1": "Stue"}, **(config or {})}
        plugin = MediaOutputPlugin(bus=bus, config=conf, plugins={"cast": cast, "snapcast": snap},
                                   classes={"cast": make_cast, "snapcast": make_snap})
        return plugin, cast, snap
    return make
