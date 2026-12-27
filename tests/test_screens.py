"""Screens: a picture in a room, the television turned on and off, and its input."""
import pytest
from conftest import FakeOutputs

URI = "https://example.org/film.mp4"


class TVs(FakeOutputs):
    def power(self, oid, on):
        self.calls.append(("power", oid, on))

    def sources(self, oid):
        return ["HDMI1", "HDMI 2", "Netflix", "DR TV"]

    def set_source(self, oid, source):
        self.calls.append(("source", oid, source))


@pytest.fixture
def tvs(bus, tmp_path):
    from ovos_phal_plugin_media_output import MediaOutputPlugin

    def make(ha=(), cast=(), kodi=()):
        plugins = {n: TVs(n, [dict(o) for o in outputs], None, bus) for n, outputs in (("ha", ha), ("cast", cast), ("kodi", kodi))}
        MediaOutputPlugin(bus=bus, config={"data_dir": str(tmp_path)}, plugins=plugins, classes={})
        return plugins
    return make


SPEAKER = {"id": "s", "name": "Speaker", "room": "Stue"}
CAST = {"id": "c", "name": "Stue-tv", "room": "Stue", "video": True, "tv": True}
TV = {"id": "t", "name": "LG", "room": "Stue", "tv": True, "can": ["power", "source", "fly"]}
BED = {"id": "k", "name": "Kodi", "room": "Soveværelse", "video": True}


def test_what_an_output_can_is_told(tvs, bus):
    tvs(ha=[TV, SPEAKER])
    by_id = {o["id"]: o for o in bus.ask("ovos.media.output.get")["outputs"]}
    assert by_id["ha:t"]["can"] == ["power", "source"] and by_id["ha:t"]["tv"] and not by_id["ha:t"]["video"]
    assert by_id["ha:s"]["can"] == [] and by_id["ha:s"]["video"] is False


def test_a_picture_goes_to_the_screen(tvs, bus):
    p = tvs(ha=[TV, SPEAKER], cast=[CAST])
    answer = bus.ask("ovos.media.output.play", {"room": "stuen", "uri": URI, "video": True, "start": 90, "title": "Film"})
    assert answer["output"]["id"] == "cast:c"
    assert p["cast"].calls == [("play", "c", URI, {"title": "Film", "start": 90.0, "video": True})]


def test_the_television_when_no_room_is_said(tvs, bus):
    p = tvs(cast=[CAST], ha=[TV])
    assert bus.ask("ovos.media.output.play", {"uri": URI, "video": True})["ok"]
    assert bus.ask("ovos.media.output.power", {"on": False}) ["output"]["id"] == "ha:t"
    assert p["ha"].calls == [("power", "t", False)]
    assert bus.ask("ovos.media.output.get")["playing"] == []               # what played on it is over


def test_more_than_one_television(tvs, bus):
    tvs(cast=[CAST], kodi=[BED])
    answer = bus.ask("ovos.media.output.play", {"uri": URI, "video": True})
    assert answer["error"]["code"] == "which" and "Stue" in answer["error"]["message"]
    assert bus.ask("ovos.media.output.play", {"room": "soveværelset", "uri": URI, "video": True})["output"]["id"] == "kodi:k"


def test_no_screen(tvs, bus):
    tvs(ha=[SPEAKER])
    for data in ({"room": "stuen"}, {}):
        assert bus.ask("ovos.media.output.play", {"uri": URI, "video": True, **data})["error"]["code"] == "no_screen"
        assert bus.ask("ovos.media.output.power", {"on": True, **data})["error"]["code"] == "no_screen"
    assert bus.ask("ovos.media.output.play", {"uri": URI, "video": True, "room": "loftet"})["error"]["code"] == "no_room"


@pytest.mark.parametrize("said, chosen", [("hdmi 1", "HDMI1"), ("HDMI2", "HDMI 2"), ("netflix", "Netflix"), ("dr", "DR TV")])
def test_an_input_or_app(tvs, bus, said, chosen):
    p = tvs(ha=[TV])
    assert bus.ask("ovos.media.output.source", {"source": said})["source"] == chosen
    assert p["ha"].calls == [("source", "t", chosen)]


def test_what_goes_wrong(tvs, bus):
    tvs(ha=[TV], cast=[CAST])
    assert bus.ask("ovos.media.output.source", {"source": "vhs"})["error"]["code"] == "no_source"
    assert bus.ask("ovos.media.output.power", {"on": "yes"})["error"]["code"] == "invalid"
    assert bus.ask("ovos.media.output.power", {"on": True, "output": "Stue-tv"})["error"]["code"] == "cannot"


def test_a_password_is_kept_and_not_told(house, bus):
    plugin, _, _ = house()
    bus.ask("ovos.media.output.panel.plugin.cast.save", {"hosts": "10.0.0.2", "password": "secret"})
    assert "password" not in bus.ask("ovos.media.output.panel.plugin.cast.save", {"hosts": "10.0.0.3", "password": ""})
    assert plugin.plugin_config("cast") == {"hosts": "10.0.0.3", "password": "secret"}


def test_a_screen_that_cannot_be_turned_on(tvs, bus):
    tvs(kodi=[BED])
    assert bus.ask("ovos.media.output.power", {"on": True, "room": "soveværelset"})["error"]["code"] == "cannot"


class Kodis(TVs):
    def channels(self, oid):
        return [{"id": "ch:1", "name": "DR1", "number": 1, "now": {"title": "TV Avisen", "start": 1, "end": 2}}] + \
            ([{"id": "ch:2", "name": "TV 2"}] if oid == "k" else [])

    def library(self, oid):
        return [{"id": "film:7", "title": "Midt om natten", "year": 1984, "kind": "film"}] if oid == "k" else []

    def play_item(self, oid, item, meta):
        self.calls.append(("item", oid, item, meta["title"]))


@pytest.fixture
def kodis(bus, tmp_path):
    from ovos_phal_plugin_media_output import MediaOutputPlugin
    kodi = Kodis("kodi", [dict(BED), {**BED, "id": "l", "name": "Kodi 2", "room": "Stue"}], None, bus)
    MediaOutputPlugin(bus=bus, config={"data_dir": str(tmp_path)}, plugins={"kodi": kodi, "ha": TVs("ha", [dict(SPEAKER)], None, bus)}, classes={})
    return kodi


def test_a_screens_own_channels_and_films(kodis, bus):
    channels = {c["name"]: c for c in bus.ask("ovos.media.output.channels")["channels"]}
    assert sorted(channels["DR1"]["outputs"]) == ["kodi:k", "kodi:l"] and channels["DR1"]["now"]["title"] == "TV Avisen"
    assert channels["TV 2"]["outputs"] == ["kodi:k"]
    assert bus.ask("ovos.media.output.library")["items"] == [
        {"id": "kodi:k|film:7", "output": "kodi:k", "title": "Midt om natten", "year": 1984, "kind": "film"}]


def test_they_are_played_where_they_are(kodis, bus):
    play = lambda **d: bus.ask("ovos.media.output.play", d)  # noqa: E731
    assert play(channel="tv 2")["output"]["id"] == "kodi:k"
    assert play(channel="DR1", room="stuen")["output"]["id"] == "kodi:l"
    assert play(item="kodi:k|film:7")["output"]["title"] == "Midt om natten"
    assert kodis.calls == [("item", "k", "ch:2", "TV 2"), ("item", "l", "ch:1", "DR1"), ("item", "k", "film:7", "Midt om natten")]
    assert bus.ask("ovos.media.output.get")["playing"] == ["kodi:k", "kodi:l"]


@pytest.mark.parametrize("data, code", [({"channel": "DR1"}, "which"), ({"channel": "TV 2", "room": "stuen"}, "not_there"), ({"channel": "VHS"}, "not_found"),
                                        ({"item": "kodi:k|film:8"}, "not_found"), ({"channel": "DR1", "room": "loftet"}, "no_room")])
def test_when_they_cannot_be(kodis, bus, data, code):
    assert bus.ask("ovos.media.output.play", data)["error"]["code"] == code
