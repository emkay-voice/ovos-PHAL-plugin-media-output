"""The control panel's page "Speakers" (controlpanel.json): the outputs found
and their rooms, what plays, and each kind's settings."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .output import OutputError

if TYPE_CHECKING:
    from . import MediaOutputPlugin

#: what a plugin's settings may hold, as the page's forms send them
MAX_TEXT = 200
#: what is written, but not read, from the page
SECRET = ("password", "token")


class Panel:
    def __init__(self, plugin: "MediaOutputPlugin"):
        self.p = plugin

    def status(self) -> dict[str, Any]:
        outputs = self.p.outputs()
        playing = [o for o in outputs if o["id"] in self.p.playing]
        out: dict[str, Any] = {
            "outputs": len(outputs),
            "rooms": len(self.p.rooms(outputs)),
            "without_room": len([o for o in outputs if not o["room"]]),
            "playing": ", ".join(f"{o['name']} ({o['room']})" if o["room"] else o["name"]
                                 for o in playing),
            "empty": not outputs,
        }
        for name in self.p._installed():
            out[name] = True
            plugin = self.p.plugins.get(name)
            out[f"{name}_on"] = plugin is not None
            out[f"{name}_count"] = len([o for o in outputs if o["kind"] == name])
            if plugin is not None:
                try:
                    for k, v in (plugin.status() or {}).items():
                        out[f"{name}_{k}"] = v
                except Exception as e:
                    out[f"{name}_ok"] = False
                    out[f"{name}_error"] = str(e)
        return out

    def outputs(self) -> dict[str, Any]:
        items = []
        for o in self.p.outputs():
            items.append({**o, "where": o["room"] or "-", "is_playing": o["id"] in self.p.playing,
                          "volume_pct": "" if o.get("volume") is None else f"{round(o['volume'] * 100)} %"})
        return {"items": items}

    def room_set(self, d: dict) -> dict[str, Any]:
        oid = str(d.get("id") or "")
        if not any(o["id"] == oid for o in self.p.outputs()):
            raise OutputError("not_found", oid)
        room = " ".join(str(d.get("room") or "").split())[:60]
        self.p.local.setdefault("rooms", {})[oid] = room
        self.p.save_local()
        self.p._changed()
        return self.outputs()

    def stop(self, d: dict) -> dict[str, Any]:
        self.p.control({"output": d.get("id", "")}, "stop")
        return self.outputs()

    def plugins(self) -> dict[str, Any]:
        items = []
        for name, cls in sorted(self.p._installed().items()):
            on = name in self.p.plugins
            items.append({"name": name, "display_name": getattr(cls, "display_name", "") or name,
                          "status": self.p.status_of.get(name, "off"),
                          "can_enable": not on, "can_disable": on})
        return {"items": items}

    def plugin_enabled(self, name: str, on: bool) -> dict[str, Any]:
        if name not in self.p._installed():
            raise OutputError("not_found", name)
        self.p.local.setdefault("plugins", {}).setdefault(name, {})["enabled"] = on
        self.p.save_local()
        if on:
            self.p.start_plugin(name)
        else:
            self.p.stop_plugin(name)
        self.p._changed()
        return self.plugins()

    def plugin_settings(self, name: str) -> dict[str, Any]:
        """A plugin's settings for its form; `installed` and `on` say whether
        the form is shown."""
        conf = {k: v for k, v in self.p.plugin_config(name).items()
                if k != "enabled" and isinstance(v, (str, int, float, bool)) and k not in SECRET}     # never sent back
        return {**conf, "installed": name in self.p._installed(), "on": name in self.p.plugins}

    def plugin_save(self, name: str, d: dict) -> dict[str, Any]:
        if name not in self.p._installed():
            raise OutputError("not_found", name)
        conf = self.p.local.setdefault("plugins", {}).setdefault(name, {})
        for k, v in d.items():
            if k in ("enabled", "installed", "on") or not isinstance(k, str):
                continue
            if isinstance(v, str):
                v = v.strip()[:MAX_TEXT]
            if k in SECRET and not v:             # the form is empty since it isn't told: leave it as it is
                continue
            if isinstance(v, (str, int, float, bool)):
                conf[k] = v
        self.p.save_local()
        if conf.get("enabled", True) is not False:
            self.p.start_plugin(name)
        self.p._changed()
        return self.plugin_settings(name)
