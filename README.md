# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-PHAL-plugin-media-output/main/icon.png' card_color='#C2185B' width='50' height='50' style='vertical-align:bottom'/> ovos-PHAL-plugin-media-output

The house's speakers, room by room, for OpenVoiceOS. "Play Kim Larsen in the
living room": something found the music – a skill, a media provider, the
house lending its music to its devices – and this plays it on the speaker in
that room. The speaker fetches the music itself; OVOS plays nothing.

Made for [Emkay](https://emkay.ai) Home, works on any OpenVoiceOS.

```
pip install ovos-PHAL-plugin-media-output
```

**Alpha.** The contract is [SPEC.md](https://github.com/emkay-voice/ovos-PHAL-plugin-media-output/blob/main/SPEC.md) (draft 0.1).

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
ovos.media.output.power  {room, on}           (a television)
ovos.media.output.source {room, source}       ("hdmi 1", "Netflix")
ovos.media.output.changed                     (event)
```

A house lends it with [peers](https://github.com/emkay-voice/ovos-PHAL-plugin-peers)
(the `ovos.media.output` offer), so a device can say "play it in the living
room" with the house's speakers.

## Screens

With `"video": true`, `play` goes to a screen in the room: [Kodi](https://github.com/emkay-voice/ovos-media-output-plugin-kodi),
a Chromecast or a television with one built in, or one Home Assistant knows and can send an address to. A television
Home Assistant knows can also be turned on and off, and its input or app chosen. A screen with channels or films of its own
(Kodi with a tuner, or your film collection) tells which, and plays them by name.
[ovos-skill-tv](https://github.com/emkay-voice/ovos-skill-tv) uses this: "show the space channel in the living room".

## Configuration

```json
"PHAL": {
  "ovos-PHAL-plugin-media-output": {
    "plugins": {"snapcast": {"host": "192.168.1.20"}},
    "rooms": {"cast:6f1c…": "Stue"},
    "prefer": ["snapcast", "cast", "dlna", "ha", "kodi"],
    "prefer_video": ["kodi", "cast", "ha", "dlna"],
    "rewrite": {"https://house.local/media/": "http://192.168.1.5:8395/"}
  }
}
```

`rewrite` turns an address the speakers can't fetch as it is (an https
address with the house's own certificate: a Chromecast won't take it) into
one they can. What the control panel sets is kept in the plugin's own folder.

## Questions and ideas

Ask, share an idea or show what you made in [Smart home](https://github.com/orgs/emkay-voice/discussions/categories/smart-home) in Emkay's discussions – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/ovos-PHAL-plugin-media-output/issues).

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained by Andreas Lorensen.
