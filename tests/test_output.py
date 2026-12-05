from ovos_phal_plugin_media_output import rooms

URI = "https://house.local/media/abc123.mp3"


def test_rooms_as_said():
    assert rooms.find("stuen", ["Stue", "Køkken"]) == "Stue"
    assert rooms.find("køkkenet", ["Stue", "Køkken"]) == "Køkken"
    assert rooms.find("Kitchen", ["kitchen"]) == "kitchen"
    assert rooms.find("badeværelset", ["Stue"]) is None
    assert rooms.find("stuen", ["St", "Stue"]) == "Stue"


def test_get_lists_outputs_and_rooms(house, bus):
    house()
    answer = bus.ask("ovos.media.output.get")
    assert answer["ok"]
    assert answer["rooms"] == ["Køkken", "Stue"]
    by_id = {o["id"]: o for o in answer["outputs"]}
    assert by_id["cast:c1"]["room"] == "Stue"            # set in the panel
    assert by_id["snapcast:g1"]["room"] == "Køkken"      # the plugin knows it
    assert by_id["cast:c2"]["room"] == ""
    assert by_id["cast:c1"]["kind"] == "cast"


def test_play_in_a_room_said_with_an_ending(house, bus):
    plugin, cast, snap = house({"rewrite": {"https://house.local/media/": "http://10.0.0.5:8395/"}})
    answer = bus.ask("ovos.media.output.play", {"room": "stuen", "uri": URI, "title": "Midt om natten",
                                                "image": "https://house.local/media/pic.jpg"})
    assert answer["ok"], answer
    assert answer["output"]["id"] == "cast:c1"
    kind, oid, uri, meta = cast.calls[-1]
    assert (kind, oid, uri) == ("play", "c1", "http://10.0.0.5:8395/abc123.mp3")
    assert meta["title"] == "Midt om natten"
    assert meta["image"] == "http://10.0.0.5:8395/pic.jpg"
    assert bus.all("ovos.media.output.changed")
    assert bus.ask("ovos.media.output.get")["playing"] == ["cast:c1"]


def test_play_needs_a_room_there_is(house, bus):
    house()
    answer = bus.ask("ovos.media.output.play", {"room": "garagen", "uri": URI})
    assert not answer["ok"] and answer["error"]["code"] == "no_room"
    answer = bus.ask("ovos.media.output.play", {"room": "stuen", "uri": "file:///music/a.mp3"})
    assert answer["error"]["code"] == "no_uri"


def test_play_by_output_name(house, bus):
    plugin, cast, snap = house()
    answer = bus.ask("ovos.media.output.play", {"output": "kontor", "uri": URI})
    assert answer["output"]["id"] == "cast:c2"


def test_control_without_a_room_is_what_plays(house, bus):
    plugin, cast, snap = house()
    assert not bus.ask("ovos.media.output.pause")["ok"]          # nothing plays
    bus.ask("ovos.media.output.play", {"room": "køkkenet", "uri": URI})
    assert bus.ask("ovos.media.output.pause")["outputs"] == ["snapcast:g1"]
    assert snap.found["g1"]["state"] == "paused"
    bus.ask("ovos.media.output.resume", {"room": "køkken"})
    assert snap.found["g1"]["state"] == "playing"
    bus.ask("ovos.media.output.stop")
    assert snap.found["g1"]["state"] == "idle"
    assert bus.ask("ovos.media.output.get")["playing"] == []


def test_volume_absolute_and_change(house, bus):
    plugin, cast, snap = house()
    bus.ask("ovos.media.output.play", {"room": "stue", "uri": URI})
    assert bus.ask("ovos.media.output.volume", {"change": 0.2})["volume"] == 0.6
    assert bus.ask("ovos.media.output.volume", {"room": "stuen", "volume": 1.7})["volume"] == 1.0


def test_state_keeps_the_title(house, bus):
    plugin, cast, snap = house()
    bus.ask("ovos.media.output.play", {"room": "stue", "uri": URI, "title": "Papirsklip"})
    state = bus.ask("ovos.media.output.state", {"room": "stuen"})
    assert state["state"] == "playing" and state["title"] == "Papirsklip"


def test_one_thing_at_a_time_in_a_room(house, bus):
    plugin, cast, snap = house({"rooms": {"cast:c1": "Stue", "cast:c2": "Stue"}})
    bus.ask("ovos.media.output.play", {"output": "cast:c2", "uri": URI})
    bus.ask("ovos.media.output.play", {"output": "cast:c1", "uri": URI})
    assert ("stop", "c2") in cast.calls
    assert bus.ask("ovos.media.output.get")["playing"] == ["cast:c1"]


def test_panel_sets_a_room_and_keeps_it(house, bus, tmp_path):
    house()
    page = bus.ask("ovos.media.output.panel.room.set", {"id": "cast:c2", "room": " Kontoret "})
    assert any(o["id"] == "cast:c2" and o["room"] == "Kontoret" for o in page["items"])
    plugin, _, _ = house()                                         # started again
    assert "Kontoret" in plugin.rooms()
    status = bus.ask("ovos.media.output.panel.status")
    assert status["outputs"] == 3 and status["cast"] and status["snapcast_count"] == 1


def test_panel_errors_are_page_labels(house, bus):
    house()
    assert bus.ask("ovos.media.output.panel.room.set", {"id": "x:y"})["error"] == "speakers.err.not_found"


def test_panel_plugin_settings(house, bus):
    plugin, _, _ = house()
    assert bus.ask("ovos.media.output.panel.plugin.snapcast")["installed"] is True
    saved = bus.ask("ovos.media.output.panel.plugin.snapcast.save", {"host": " 10.0.0.9 ", "port": 1780})
    assert saved["host"] == "10.0.0.9" and saved["port"] == 1780
    assert plugin.plugins["snapcast"].config["host"] == "10.0.0.9"    # started again with it
    assert bus.ask("ovos.media.output.panel.plugin.ha")["installed"] is False
    plugins = bus.ask("ovos.media.output.panel.plugin.disable", {"name": "cast"})["items"]
    assert next(p for p in plugins if p["name"] == "cast")["can_enable"]
    assert all(o["kind"] != "cast" for o in bus.ask("ovos.media.output.get")["outputs"])
