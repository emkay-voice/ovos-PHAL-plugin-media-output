# ovos-PHAL-plugin-media-output

The house's speakers, room by room, for OpenVoiceOS. "Play Kim Larsen in the
living room": something found the music – a skill, a media provider, the
house lending its music to its devices – and this plays it on the speaker in
that room. The speaker fetches the music itself; OVOS plays nothing.

```
pip install ovos-PHAL-plugin-media-output
```

**Alpha.** The contract is [SPEC.md](SPEC.md) (draft 0.1).

## Kinds of speakers

Each kind is an output plugin (entry point group `opm.media.output`):

| Plugin | Speakers |
| --- | --- |
| [ovos-media-output-plugin-cast](https://github.com/emkay-voice/ovos-media-output-plugin-cast) | Chromecast, Google/Nest speakers, smart TVs, and DLNA/UPnP renderers (Sonos, many receivers) – found on the network |
| [ovos-media-output-plugin-snapcast](https://github.com/emkay-voice/ovos-media-output-plugin-snapcast) | A Snapcast server's groups: one room or many, in sync |
| [ovos-media-output-plugin-ha](https://github.com/emkay-voice/ovos-media-output-plugin-ha) | Home Assistant's media players, in their areas, through [the link to Home Assistant](https://github.com/emkay-voice/ovos-phal-plugin-ha-link) |

## Rooms

An output's room is what you give it on the control panel's page
"Speakers", else what its plugin knows (a Home Assistant area, a Snapcast
group's name). Rooms are matched as said: "stuen" is "Stue", "køkkenet" is
"Køkken".

## On the bus

```
ovos.media.output.get                         -> outputs, rooms, playing
ovos.media.output.play   {room, uri, title}   -> output
ovos.media.output.pause / resume / stop {room}
ovos.media.output.volume {room, volume | change}
ovos.media.output.state  {room}
ovos.media.output.changed                     (event)
```

A house lends it with [peers](https://github.com/emkay-voice/ovos-PHAL-plugin-peers)
(the `ovos.media.output` offer), so a device can say "play it in the living
room" with the house's speakers.

## Configuration

```json
"PHAL": {
  "ovos-PHAL-plugin-media-output": {
    "plugins": {"snapcast": {"host": "192.168.1.20"}},
    "rooms": {"cast:6f1c…": "Stue"},
    "prefer": ["snapcast", "cast", "dlna", "ha"],
    "rewrite": {"https://house.local/media/": "http://192.168.1.5:8395/"}
  }
}
```

`rewrite` turns an address the speakers can't fetch as it is (an https
address with the house's own certificate: a Chromecast won't take it) into
one they can. What the control panel sets is kept in the plugin's own folder.

## Part of Emkay

Built for [Emkay](https://github.com/emkay-voice/emkay) and Emkay Home, as
plain OVOS: any OVOS can use it.
