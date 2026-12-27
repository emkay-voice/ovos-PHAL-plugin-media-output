"""ovos-PHAL-plugin-media-output: the speakers and screens of the house, room by room.

"Play Kim Larsen in the living room": something found the music; this plays
it on a speaker in that room. The manager loads output plugins (entry point
group ``opm.media.output``: Chromecast and DLNA, Snapcast, Home Assistant's
media players …), puts each output in a room, and speaks ``ovos.media.output.*``
on the bus. The speaker fetches the address itself; OVOS plays nothing.
SPEC.md is the contract.

Configuration, in mycroft.conf:

    "PHAL": {
      "ovos-PHAL-plugin-media-output": {
        "plugins": {"snapcast": {"host": "192.168.1.5"}},   # per plugin, plus "enabled"
        "rooms": {"cast:1234-abcd": "Stue"},                  # an output's room
        "prefer": ["snapcast", "cast", "dlna", "ha", "kodi"],  # in a room with more
        "prefer_video": ["kodi", "cast", "ha", "dlna"],       # ... when it is a picture
        "rewrite": {"https://house/media/": "http://192.168.1.5:8395/"}
      }
    }

``rewrite``: an address the speakers cannot fetch as it is (a house's https
with its own certificate, which a Chromecast won't take) and where they can.
What the control panel sets (rooms, plugins) is kept in the plugin's own
folder and goes over mycroft.conf's.
"""
from __future__ import annotations

import json
import re
import threading
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, Optional

from ovos_bus_client.message import Message
from ovos_plugin_manager.phal import PHALPlugin
from ovos_utils.log import LOG

from . import rooms as room_words
from .output import ACTIONS, CAN, ENTRY_POINT_GROUP, OutputError, OutputPlugin
from .panel import Panel

PLUGIN = "ovos-PHAL-plugin-media-output"
PREFER = ["snapcast", "cast", "dlna", "ha", "kodi"]
#: ... and for a picture
PREFER_VIDEO = ["kodi", "cast", "ha", "dlna"]
#: the plugins the page has a part for, asked about whether installed or not
PAGE_PLUGINS = ("cast", "snapcast", "ha", "kodi")

__all__ = ["MediaOutputPlugin", "OutputPlugin", "OutputError", "ENTRY_POINT_GROUP"]


def find_plugins() -> dict[str, type]:
    """Installed output plugins by name."""
    found = {}
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        try:
            cls = ep.load()
            found[getattr(cls, "name", "") or ep.name] = cls
        except Exception as e:      # a broken plugin must not stop the others
            LOG.error(f"{PLUGIN}: could not load output plugin {ep.name}: {e}")
    return found


def _phal_installed(name: str) -> bool:
    try:
        return any(ep.name == name for ep in entry_points(group="opm.phal"))
    except Exception:
        return False


def data_folder(config: dict) -> Path:
    if config.get("data_dir"):
        return Path(config["data_dir"]).expanduser()
    try:
        from ovos_utils.xdg_utils import xdg_data_home
        return Path(xdg_data_home()) / PLUGIN
    except Exception:
        return Path.home() / ".local" / "share" / PLUGIN


class MediaOutputPlugin(PHALPlugin):
    def __init__(self, bus=None, config=None, plugins: Optional[dict[str, OutputPlugin]] = None,
                 classes: Optional[dict[str, type]] = None):
        super().__init__(bus=bus, name=PLUGIN, config=config)
        self.folder = data_folder(self.config)
        self.lock = threading.RLock()
        self.local = self._read_json("settings.json")
        self.status_of: dict[str, str] = {}
        self._classes = classes
        #: what plays where: output id -> {uri, title, artist, album, image, room}
        self.playing: dict[str, dict[str, Any]] = {}
        self.plugins: dict[str, OutputPlugin] = {}
        if plugins is not None:
            for name, p in plugins.items():
                self._attach(name, p)
        else:
            self._start_all()

        handlers = {
            "ovos.media.output.get": self.handle_get,
            "ovos.media.output.play": self.handle_play,
            "ovos.media.output.pause": lambda m: self.handle_control(m, "pause"),
            "ovos.media.output.resume": lambda m: self.handle_control(m, "resume"),
            "ovos.media.output.stop": lambda m: self.handle_control(m, "stop"),
            "ovos.media.output.volume": self.handle_volume,
            "ovos.media.output.state": self.handle_state,
            "ovos.media.output.power": self.handle_power,
            "ovos.media.output.source": self.handle_source,
            "ovos.media.output.channels": self.handle_channels,
            "ovos.media.output.library": self.handle_library,
        }
        for msg_type, handler in handlers.items():
            self.bus.on(msg_type, self._safe(msg_type, handler))

        # the control panel's page (controlpanel.json); never lent
        self.panel = Panel(self)
        page = {
            "status": lambda d: self.panel.status(),
            "outputs": lambda d: self.panel.outputs(),
            "room.set": self.panel.room_set,
            "stop": self.panel.stop,
            "plugins": lambda d: self.panel.plugins(),
            "plugin.enable": lambda d: self.panel.plugin_enabled(d.get("name", ""), True),
            "plugin.disable": lambda d: self.panel.plugin_enabled(d.get("name", ""), False),
        }
        for name in sorted(set(PAGE_PLUGINS) | set(self._installed())):
            page[f"plugin.{name}"] = lambda d, n=name: self.panel.plugin_settings(n)
            page[f"plugin.{name}.save"] = lambda d, n=name: self.panel.plugin_save(n, d)
        for name, handler in page.items():
            self.bus.on("ovos.media.output.panel." + name, self._safe_panel(handler))

    # ---- settings and plugins --------------------------------------------------------
    def _read_json(self, name: str) -> dict:
        try:
            return json.loads((self.folder / name).read_text())
        except (OSError, ValueError):
            return {}

    def save_local(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / "settings.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.local, ensure_ascii=False, indent=1))
        tmp.replace(path)

    def setting(self, key: str, default=None):
        return self.local.get(key, self.config.get(key, default))

    def plugin_config(self, name: str) -> dict:
        conf = dict((self.config.get("plugins") or {}).get(name) or {})
        conf.update((self.local.get("plugins") or {}).get(name) or {})
        return conf

    def _installed(self) -> dict[str, type]:
        if self._classes is None:
            self._classes = find_plugins()
        return self._classes

    def _start_all(self) -> None:
        for name, cls in self._installed().items():
            conf = self.plugin_config(name)
            if conf.get("enabled", True) is False:
                self.status_of[name] = "off"
                continue
            needs = getattr(cls, "needs", "")
            if needs and "enabled" not in conf and not _phal_installed(needs):
                self.status_of[name] = "off"
                continue
            self.start_plugin(name)

    def start_plugin(self, name: str) -> None:
        cls = self._installed().get(name)
        if cls is None:
            return
        self.stop_plugin(name)
        conf = {k: v for k, v in self.plugin_config(name).items() if k != "enabled"}
        try:
            self._attach(name, cls(conf, self.bus))
        except Exception as e:
            self.status_of[name] = "error"
            LOG.error(f"{PLUGIN}: output plugin {name} failed to start: {e}")

    def _attach(self, name: str, plugin: OutputPlugin) -> None:
        plugin.on_changed = self._changed
        self.plugins[name] = plugin
        self.status_of[name] = "ok"

    def stop_plugin(self, name: str) -> None:
        plugin = self.plugins.pop(name, None)
        if plugin is not None:
            try:
                plugin.shutdown()
            except Exception as e:
                LOG.debug(f"{PLUGIN}: {name} shutdown: {e}")
        for oid in [o for o in self.playing if o.startswith(name + ":")]:
            self.playing.pop(oid, None)
        self.status_of[name] = "off"

    # ---- the outputs -----------------------------------------------------------------
    def outputs(self) -> list[dict[str, Any]]:
        """Every output there is, with its room: the one set in the control
        panel, else the one its plugin knows."""
        assigned = {**(self.config.get("rooms") or {}), **(self.local.get("rooms") or {})}
        out = []
        for name, plugin in list(self.plugins.items()):
            try:
                found = plugin.outputs() or []
            except Exception as e:
                LOG.debug(f"{PLUGIN}: {name} outputs: {e}")
                found = []
            for o in found:
                if not o.get("id"):
                    continue
                oid = f"{name}:{o['id']}"
                room = assigned[oid] if oid in assigned else (o.get("room") or "")
                item = {"id": oid, "name": o.get("name") or o["id"], "kind": name,
                        "room": room, "state": o.get("state") or "idle", "volume": o.get("volume"),
                        "video": bool(o.get("video")), "tv": bool(o.get("tv")),
                        "can": [c for c in o.get("can") or [] if c in CAN]}
                if oid in self.playing:
                    item["title"] = self.playing[oid].get("title", "")
                out.append(item)
        prefer = list(self.setting("prefer", PREFER) or PREFER)
        rank = {k: i for i, k in enumerate(prefer)}
        out.sort(key=lambda o: (o["room"].casefold() or "￿", rank.get(o["kind"], len(rank)),
                                o["name"].casefold()))
        return out

    def rooms(self, outputs: Optional[list] = None) -> list[str]:
        seen: dict[str, str] = {}
        for o in outputs if outputs is not None else self.outputs():
            if o["room"]:
                seen.setdefault(room_words.norm(o["room"]), o["room"])
        return sorted(seen.values(), key=str.casefold)

    def find(self, data: dict, for_control: bool = False, can: str = "") -> list[dict[str, Any]]:
        """The outputs a request means: the one named (its id or its name), the
        room's (for play: the preferred one; for control: the ones playing
        there), or, with neither, the ones playing. `video` true in the request:
        only what can show a picture. `can`: only what can do that."""
        outputs = self.outputs()
        if can:
            return self._that_can(outputs, data, can)
        if data.get("video") is True:
            outputs = self._screens(outputs)
            if not data.get("output") and not data.get("room") and not for_control:
                return self._the_one(outputs)
            said = str(data.get("room") or "").strip()
            if said and not room_words.find(said, self.rooms(outputs)) and room_words.find(said, self.rooms()):
                raise OutputError("no_screen", said)
        wanted = str(data.get("output") or "").strip()
        if wanted:
            hit = [o for o in outputs if o["id"] == wanted] or \
                  [o for o in outputs if room_words.norm(o["name"]) == room_words.norm(wanted)]
            if not hit:
                raise OutputError("not_found", wanted)
            return hit[:1]
        said = str(data.get("room") or "").strip()
        if said:
            room = room_words.find(said, self.rooms(outputs))
            if room is None:
                raise OutputError("no_room", said)
            here = [o for o in outputs if room_words.norm(o["room"]) == room_words.norm(room)]
            if for_control:
                playing = [o for o in here if o["id"] in self.playing]
                return playing or here[:1]
            playing = [o for o in here if o["state"] == "playing"]
            return (playing or here)[:1]
        if for_control:
            hit = [o for o in outputs if o["id"] in self.playing]
            if hit:
                return hit
            raise OutputError("not_playing", "nothing is playing")
        raise OutputError("invalid", "say a room or an output")

    def _screens(self, outputs: list) -> list[dict[str, Any]]:
        prefer = list(self.setting("prefer_video", PREFER_VIDEO) or PREFER_VIDEO)
        rank = {k: i for i, k in enumerate(prefer)}
        return sorted((o for o in outputs if o["video"]), key=lambda o: (o["state"] == "unavailable", rank.get(o["kind"], len(rank)), not o["tv"]))

    @staticmethod
    def _the_one(outputs: list) -> list[dict[str, Any]]:
        """"The television", no room said: when there is one, or all are in one room."""
        if not outputs:
            raise OutputError("no_screen", "there is no screen")
        if len({room_words.norm(o["room"]) or o["id"] for o in outputs}) > 1:
            playing = [o for o in outputs if o["state"] == "playing"]
            if len(playing) != 1:
                raise OutputError("which", ", ".join(o["room"] or o["name"] for o in outputs))
            return playing
        return outputs[:1]

    def _that_can(self, outputs: list, data: dict, can: str) -> list[dict[str, Any]]:
        """For power and source: the television of a room before anything else there."""
        wanted, said = str(data.get("output") or "").strip(), str(data.get("room") or "").strip()
        if wanted:
            hit = [o for o in outputs if o["id"] == wanted or room_words.norm(o["name"]) == room_words.norm(wanted)][:1]
            if not hit:
                raise OutputError("not_found", wanted)
            if can not in hit[0]["can"]:
                raise OutputError("cannot", can)
            return hit
        able = sorted((o for o in outputs if can in o["can"] and (o["tv"] or o["video"])), key=lambda o: not o["tv"])
        if not said:
            return self._the_one(able)
        room = room_words.find(said, self.rooms(outputs))
        if room is None:
            raise OutputError("no_room", said)
        here = [o for o in able if room_words.norm(o["room"]) == room_words.norm(room)]
        if not here:
            there = any(o["tv"] or o["video"] for o in outputs if room_words.norm(o["room"]) == room_words.norm(room))
            raise OutputError("cannot" if there else "no_screen", said)
        return here[:1]

    def _plugin(self, oid: str) -> tuple[OutputPlugin, str]:
        name, _, native = oid.partition(":")
        plugin = self.plugins.get(name)
        if plugin is None or not native:
            raise OutputError("not_found", oid)
        return plugin, native

    def rewrite(self, uri: str) -> str:
        for prefix, instead in (self.setting("rewrite", {}) or {}).items():
            if prefix and uri.startswith(prefix):
                return instead + uri[len(prefix):]
        return uri

    # ---- doing -----------------------------------------------------------------------
    def _own(self, what: str) -> list[tuple[dict, dict]]:
        """[(output, thing)]: every output's own channels or library items."""
        found = []
        for o in self.outputs():
            plugin, native = self._plugin(o["id"])
            try:
                found += [(o, x) for x in getattr(plugin, what)(native) or [] if x.get("id") and (x.get("name") or x.get("title"))]
            except Exception as e:
                LOG.debug(f"{PLUGIN}: {o['id']} {what}: {e}")
        return found

    def channels(self) -> list[dict[str, Any]]:
        """The channels of the house's screens; one that several have is there once."""
        found: dict[str, dict[str, Any]] = {}
        for o, c in self._own("channels"):
            item = found.setdefault(room_words.norm(c["name"]), {"name": c["name"], "outputs": [], **{
                k: c[k] for k in ("number", "now", "next") if c.get(k)}})
            item["outputs"].append(o["id"])
        return list(found.values())

    def library(self) -> list[dict[str, Any]]:
        return [{"id": f"{o['id']}|{x['id']}", "output": o["id"], **{k: x[k] for k in ("title", "year", "kind") if x.get(k)}}
                for o, x in self._own("library")]

    def _play_own(self, data: dict) -> dict[str, Any]:
        """A channel by its name, or a library item by its id: only the screens that have it can show it."""
        if data.get("item"):
            oid, _, own = str(data["item"]).partition("|")
            here = [(o, own, x.get("title")) for o, x in self._own("library") if o["id"] == oid and x["id"] == own]
        else:
            wanted = room_words.norm(data["channel"])
            here = [(o, c["id"], c["name"]) for o, c in self._own("channels") if room_words.norm(c["name"]) == wanted]
        if not here:
            raise OutputError("not_found", str(data.get("item") or data.get("channel")))
        if data.get("room") or data.get("output"):
            allowed = {o["id"] for o in self._in(data)}
            here = [x for x in here if x[0]["id"] in allowed]
            if not here:
                raise OutputError("not_there", str(data.get("room") or data.get("output")))
        target = self._the_one([o for o, _, _ in here])[0]
        _, own, title = next(x for x in here if x[0]["id"] == target["id"])
        plugin, native = self._plugin(target["id"])
        meta = {"title": str(data.get("title") or title), "video": True}
        plugin.play_item(native, own, meta)
        return self._now_playing(target, {"uri": "", "title": meta["title"]})

    def _in(self, data: dict) -> list[dict[str, Any]]:
        """Every output of the room, or the one named."""
        if data.get("output"):
            return self.find({"output": data["output"]})
        room = room_words.find(str(data["room"]), self.rooms())
        if room is None:
            raise OutputError("no_room", str(data["room"]))
        return [o for o in self.outputs() if room_words.norm(o["room"]) == room_words.norm(room)]

    def play(self, data: dict) -> dict[str, Any]:
        if data.get("item") or data.get("channel"):
            return self._play_own(data)
        uri = str(data.get("uri") or "").strip()
        if not uri.startswith(("http://", "https://")):
            raise OutputError("no_uri", "an http(s) address the speaker can fetch")
        target = self.find(data)[0]
        plugin, native = self._plugin(target["id"])
        meta = {k: data[k] for k in ("title", "artist", "album", "image", "mime", "duration")
                if data.get(k) not in (None, "")}
        if meta.get("image"):
            meta["image"] = self.rewrite(str(meta["image"]))
        if isinstance(data.get("start"), (int, float)) and data["start"] > 0:
            meta["start"] = float(data["start"])
        if data.get("video") is True:
            meta["video"] = True
        plugin.play(native, self.rewrite(uri), meta)
        return self._now_playing(target, {"uri": uri, **{k: v for k, v in meta.items() if k not in ("start", "video")}})

    def _now_playing(self, target: dict, what: dict) -> dict[str, Any]:
        # one thing at a time in a room: what played elsewhere in it stops
        for oid in [o for o, p in self.playing.items()
                    if p.get("room") and room_words.norm(p["room"]) == room_words.norm(target["room"])
                    and o != target["id"]]:
            self._quietly(oid, "stop")
        self.playing[target["id"]] = {"room": target["room"], **what}
        LOG.info(f"{PLUGIN}: playing {what.get('title') or what['uri']} on {target['name']}")
        self._changed()
        return {"output": {**target, "state": "playing", "title": what.get("title", "")}}

    def _quietly(self, oid: str, action: str) -> None:
        try:
            plugin, native = self._plugin(oid)
            plugin.control(native, action)
        except Exception as e:
            LOG.debug(f"{PLUGIN}: {oid} {action}: {e}")
        if action == "stop":
            self.playing.pop(oid, None)

    def control(self, data: dict, action: str) -> dict[str, Any]:
        if action not in ACTIONS:
            raise OutputError("invalid", action)
        targets = self.find(data, for_control=True)
        for o in targets:
            plugin, native = self._plugin(o["id"])
            plugin.control(native, action)
            if action == "stop":
                self.playing.pop(o["id"], None)
        self._changed()
        return {"outputs": [o["id"] for o in targets]}

    def volume(self, data: dict) -> dict[str, Any]:
        targets = self.find(data, for_control=True)
        done = {}
        for o in targets:
            plugin, native = self._plugin(o["id"])
            if data.get("volume") is not None:
                level = float(data["volume"])
            elif data.get("change") is not None:
                now = plugin.state(native).get("volume")
                level = (now if isinstance(now, (int, float)) else 0.5) + float(data["change"])
            else:
                raise OutputError("invalid", "volume or change")
            level = round(max(0.0, min(level, 1.0)), 3)
            plugin.set_volume(native, level)
            done[o["id"]] = level
        self._changed()
        return {"volume": next(iter(done.values()), None), "outputs": done}

    def power(self, data: dict) -> dict[str, Any]:
        """Turn a television on or off."""
        if not isinstance(data.get("on"), bool):
            raise OutputError("invalid", "on: true or false")
        target = self.find(data, can="power")[0]
        plugin, native = self._plugin(target["id"])
        plugin.power(native, data["on"])
        if not data["on"]:                       # what we played in that room was on it
            for oid in [o for o, p in self.playing.items() if o == target["id"] or
                        p.get("room") and room_words.norm(p["room"]) == room_words.norm(target["room"]) and self._is_screen(o)]:
                self.playing.pop(oid, None)
        self._changed()
        return {"output": target, "on": data["on"]}

    def _is_screen(self, oid: str) -> bool:
        return any(o["id"] == oid and (o["video"] or o["tv"]) for o in self.outputs())

    def source(self, data: dict) -> dict[str, Any]:
        """Choose a television's input or app by its name; "hdmi 1" is "HDMI1"."""
        target = self.find(data, can="source")[0]
        plugin, native = self._plugin(target["id"])
        key = lambda x: re.sub(r"[\W_]+", "", str(x)).casefold()  # noqa: E731
        sources, said = plugin.sources(native), key(data.get("source") or "")
        hit = [x for x in sources if key(x) == said] or [x for x in sources if said and key(x).startswith(said)]
        if not hit:
            raise OutputError("no_source", ", ".join(sources))
        plugin.set_source(native, hit[0])
        self._changed()
        return {"output": target, "source": hit[0]}

    def state(self, data: dict) -> dict[str, Any]:
        target = self.find(data, for_control=True)[0]
        plugin, native = self._plugin(target["id"])
        now = dict(plugin.state(native) or {})
        known = self.playing.get(target["id"]) or {}
        for k in ("title", "artist", "album", "image"):
            if not now.get(k) and known.get(k):
                now[k] = known[k]
        return {"output": target, **now}

    def _changed(self) -> None:
        try:
            self.bus.emit(Message("ovos.media.output.changed", {"outputs": self.outputs()}))
        except Exception as e:
            LOG.debug(f"{PLUGIN}: changed: {e}")

    # ---- bus -------------------------------------------------------------------------
    def handle_get(self, message):
        outputs = self.outputs()
        return {"outputs": outputs, "rooms": self.rooms(outputs),
                "playing": sorted(self.playing)}

    def handle_play(self, message):
        return self.play(dict(message.data or {}))

    def handle_control(self, message, action):
        return self.control(dict(message.data or {}), action)

    def handle_volume(self, message):
        return self.volume(dict(message.data or {}))

    def handle_state(self, message):
        return self.state(dict(message.data or {}))

    def handle_power(self, message):
        return self.power(dict(message.data or {}))

    def handle_source(self, message):
        return self.source(dict(message.data or {}))

    def handle_channels(self, message):
        return {"channels": self.channels()}

    def handle_library(self, message):
        return {"items": self.library()}

    def _safe(self, msg_type, handler):
        def run(message: Message):
            try:
                with self.lock:
                    data = handler(message)
            except OutputError as e:
                data = {"ok": False, "error": {"code": e.code, "message": str(e)}}
            except Exception as e:
                LOG.exception(f"{PLUGIN}: {msg_type} failed")
                data = {"ok": False, "error": {"code": "failed", "message": str(e)}}
            data.setdefault("ok", True)
            self.bus.emit(message.response(data))
        return run

    def _safe_panel(self, handler):
        """The panel shows an error as a page label (speakers.err.*)."""
        def run(message: Message):
            try:
                with self.lock:
                    data = handler(dict(message.data or {}))
            except OutputError as e:
                data = {"error": f"speakers.err.{e.code}"}
            except Exception as e:
                LOG.exception(f"{PLUGIN}: {message.msg_type} failed")
                data = {"error": str(e)}
            self.bus.emit(message.response(data))
        return run

    def shutdown(self):
        for name in list(self.plugins):
            self.stop_plugin(name)
        super().shutdown()
