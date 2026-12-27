# The house's speakers: `ovos.media.output.*`

Draft 0.3: screens, power and source (0.2), a screen's own channels and films (0.3). How an OVOS plays something on a speaker in a room – a
Chromecast, a DLNA renderer, a Snapcast group, a Home Assistant media player
– without playing it itself. The speaker fetches the address; OVOS only
tells it what and where.

ovos-PHAL-plugin-media-output is the first implementation: a manager with
output plugins. Anything that speaks the contract can take its place.

## 1. Outputs and rooms

An output is one speaker (or a group that plays as one):

```json
{"id": "cast:6f1c…", "name": "Stuehøjttaler", "kind": "cast",
 "room": "Stue", "state": "playing", "volume": 0.4, "title": "Midt om natten"}
```

- `id` – `<kind>:<the plugin's own id>`, stable across restarts.
- `kind` – the output plugin's name: `cast`, `dlna`, `snapcast`, `ha` …
- `room` – where it stands: set by the user, else what the plugin knows (a
  Home Assistant area, a Snapcast group's name), else `""`. An output with
  no room is only played on by its id or name.
- `state` – `idle`, `playing`, `paused` or `unavailable`.
- `volume` – 0–1, or null when not known.
- `title` – what this OVOS played there, when it did.
- `video` – true when it can show a picture from an address (0.2).
- `tv` – true when it is a television (0.2). One may be known twice: as a
  Chromecast that shows a picture and as Home Assistant's television that can be
  turned on. In the same room they are found by what they can do.
- `can` – a list of `power` and `source`, what it does besides playing (0.2).

A room is said as people say it: "stuen" is the room "Stue", "køkkenet" is
"Køkken" (a name that begins the word said, with at most four letters more).

## 2. Requests

Every request has an answer on `<type>.response` with `"ok": true`, or
`"ok": false, "error": {"code", "message"}`.

| Request | Data | Answer |
| --- | --- | --- |
| `ovos.media.output.get` | – | `outputs`, `rooms` (names), `playing` (ids) |
| `ovos.media.output.play` | `room` or `output`, `uri`, and `title`, `artist`, `album`, `image`, `mime`, `duration` when known; `video` true for a picture, `start`: begin so many seconds in | `output` |
| `ovos.media.output.pause` / `.resume` / `.stop` | `room` or `output`, or neither | `outputs` (ids) |
| `ovos.media.output.volume` | `room` or `output` or neither; `volume` (0–1) or `change` (±) | `volume`, `outputs` ({id: volume}) |
| `ovos.media.output.state` | `room` or `output` or neither | `output`, `state`, `volume`, `title`, `artist`, `album`, `image` |

| `ovos.media.output.power` | `room` or `output` or neither; `on` | `output`, `on` |
| `ovos.media.output.source` | `room` or `output` or neither; `source`: an input's or app's name | `output`, `source` |
| `ovos.media.output.channels` | – | `channels`: `{name, outputs (ids), number?, now?, next?}`; now and next are `{title, start, end}` (0.3) |
| `ovos.media.output.library` | – | `items`: `{id, output, title, kind ("film" or "series"), year?}` (0.3) |

- `play` also takes `channel` (a name) or `item` (a library id) instead of `uri` (0.3). Only a screen that has it can show it: with more
  than one and no room, the answer is `which`; in a room without it, `not_there`.
- `output` is an output's id or its name.
- With `video` true, only outputs that show a picture count (`prefer_video`, by
  default kodi, cast, ha, dlna), also for the volume. `start` is a wish: an output that can't,
  begins at the beginning.
- `power`, `source` and a picture with neither room nor output mean *the*
  television: the only one, or the one playing. With more, the answer is `which`.
- `play` in a room plays on one output there: the one already playing, else
  the first by kind (`prefer`, by default snapcast, cast, dlna, ha). One thing
  at a time in a room: what this OVOS played on another output there stops.
- `uri` is an http(s) address the speaker can fetch. An implementation may
  rewrite it to one the speakers on the LAN can reach (`rewrite`).
- Control with a room means what plays there; with neither room nor output,
  what this OVOS plays anywhere.

Error codes: `no_room` (no output in a room by that name), `not_found` (no
such output), `no_screen` (nothing there shows a picture, or can be turned on), `which` (more than one), `no_source`, `cannot`, `not_there`, `not_playing`, `no_uri`, `invalid`, `unavailable`, `failed`.

## 3. Events

`ovos.media.output.changed` `{"outputs": [...]}` – an output came or went,
got a room, started or stopped playing.

## 4. Output plugins

Entry point group `opm.media.output`; a class like
`ovos_phal_plugin_media_output.OutputPlugin`:

```python
class MyOutputs(OutputPlugin):
    name = "mykind"
    display_name = "My speakers"
    needs = ""            # a PHAL plugin it can't work without

    def outputs(self): ...            # [{"id", "name", "room"?, "state"?, "volume"?}]
    def play(self, output_id, uri, meta): ...
    def control(self, output_id, action): ...   # pause, resume, stop
    def set_volume(self, output_id, volume): ...
    def state(self, output_id): ...
    def power(self, output_id, on): ...         # only when "power" is in its "can"
    def sources(self, output_id): ...           # the names, when "source" is
    def set_source(self, output_id, source): ...
    def channels(self, output_id): ...          # its own: [{"id", "name", "number"?, "now"?, "next"?}]
    def library(self, output_id): ...           # the user's films and series there: [{"id", "title", "kind", "year"?}]
    def play_item(self, output_id, item, meta): ...   # one of those, by its id
    def status(self): ...             # for the control panel; {"ok": bool, ...}
```

`outputs()` answers from what is known and never waits on the network; a
plugin finds its speakers in its own time and calls `self.on_changed()`.
Raise `OutputError(code, message)` with the codes above.

## 5. Lending

A house lends its speakers with
[peers](https://github.com/emkay-voice/ovos-PHAL-plugin-peers): the preset
`ovos.media.output` – `get` and `state` to read, the rest to control. The
control panel's messages (`ovos.media.output.panel.*`) are never lent.
