from toothspin.pipewire import Source, parse_sources


def _node(props: dict) -> dict:
    return {"id": 1, "type": "PipeWire:Interface:Node", "info": {"props": props}}


def test_parse_sources_picks_bluetooth_capture_nodes() -> None:
    dump = [
        {"id": 0, "type": "PipeWire:Interface:Core", "info": {}},
        _node({"node.name": "Dummy-Driver"}),
        _node({"node.name": "alsa_input.mic", "media.class": "Audio/Source"}),
        _node({
            "node.name": "bluez_input.34_39_16_5D_41_B9.2",
            "node.description": "Pixel 10",
            "media.class": "Audio/Source",
            "api.bluez5.address": "34:39:16:5D:41:B9",
            "api.bluez5.codec": "aac",
        }),
    ]
    assert parse_sources(dump) == [
        Source("bluez_input.34_39_16_5D_41_B9.2", "Pixel 10", "34:39:16:5D:41:B9", "AAC")
    ]


def test_debug_nodes_reports_rejections_only_on_change(caplog, monkeypatch) -> None:
    from toothspin import pipewire

    caplog.set_level("DEBUG", logger=pipewire.__name__)
    monkeypatch.setattr(pipewire, "_last_nodes", None)
    dump = [
        _node({"node.name": "alsa_input.private"}),
        _node({"node.name": "bluez_input.test", "media.class": "Audio/Source"}),
        _node({"api.bluez5.address": "AA", "media.class": "Audio/Sink"}),
        _node({"api.bluez5.address": "BB", "media.class": "Audio/Source", "api.bluez5.codec": "sbc"}),
    ]
    pipewire._log_nodes(dump)
    pipewire._log_nodes(dump[::-1])
    pipewire._log_nodes([])
    assert len(caplog.messages) == 2
    assert "private" not in caplog.text
    assert "missing address" in caplog.text
    assert "wrong media class" in caplog.text
    assert "codec='sbc'" in caplog.text
    assert "capture candidate" in caplog.text
    assert caplog.messages[-1].endswith("nodes: none")
