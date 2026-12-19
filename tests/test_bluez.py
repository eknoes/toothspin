import asyncio

import pytest
from dbus_fast import Message, MessageType, Variant

from toothspin.bluez import BluetoothManager, NowPlaying

PLAYER_PATH = "/org/bluez/hci0/dev_84_0F_4C_90_46_AF/avrcp/player0"


def _signal(member: str, interface: str, path: str, signature: str, body: list) -> Message:
    return Message(
        message_type=MessageType.SIGNAL,
        path=path,
        interface=interface,
        member=member,
        signature=signature,
        body=body,
    )


def test_now_playing_from_avrcp() -> None:
    manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
    track = {
        "Title": Variant("s", "Crawling"),
        "Artist": Variant("s", "Linkin Park"),
        "Album": Variant("s", "Hybrid Theory"),
        "Duration": Variant("u", 209000),
    }
    manager._on_message(
        _signal(
            "InterfacesAdded", "org.freedesktop.DBus.ObjectManager", "/", "oa{sa{sv}}",
            [PLAYER_PATH, {"org.bluez.MediaPlayer1": {
                "Status": Variant("s", "playing"),
                "Track": Variant("a{sv}", track),
                "Position": Variant("u", 1000),
            }}],
        )
    )
    manager._on_message(
        _signal(
            "PropertiesChanged", "org.freedesktop.DBus.Properties", PLAYER_PATH, "sa{sv}as",
            ["org.bluez.MediaPlayer1", {"Status": Variant("s", "paused")}, []],
        )
    )
    playing = manager.now_playing("84:0f:4c:90:46:af")
    assert (playing.status, playing.title, playing.artist, playing.album) == (
        "paused", "Crawling", "Linkin Park", "Hybrid Theory"
    )
    assert playing.duration_ms == 209000
    assert 1000 <= playing.position_ms < 1100  # paused: stays where it was
    assert manager.now_playing("00:11:22:33:44:55") is None


def test_unwrap_player_accepts_already_unwrapped_props() -> None:
    # GetManagedObjects results arrive with the top level already unwrapped.
    from toothspin.bluez import _unwrap_player

    props = {"Status": "paused", "Track": {"Title": Variant("s", "Numb")}}
    assert _unwrap_player(props) == {"Status": "paused", "Track": {"Title": "Numb"}}


def test_phone_connecting_on_its_own_is_disconnected() -> None:
    import asyncio

    path = "/org/bluez/hci0/dev_34_39_16_5D_41_B9"

    async def scenario() -> list[str]:
        manager = BluetoothManager(bus=None, allow_phone_connect=False)  # type: ignore[arg-type]
        refused: list[str] = []

        async def refuse(p: str) -> None:
            refused.append(p)

        manager.refuse = refuse  # type: ignore[method-assign]
        manager._devices[path] = {"Address": "34:39:16:5D:41:B9", "Paired": True}
        connected = _signal(
            "PropertiesChanged", "org.freedesktop.DBus.Properties", path, "sa{sv}as",
            ["org.bluez.Device1", {"Connected": Variant("b", True)}, []],
        )
        manager._on_message(connected)
        await asyncio.sleep(0)
        # A connection started from the receiver is kept.
        manager._connect_allowed.add(path)
        manager._on_message(connected)
        await asyncio.sleep(0)
        return refused

    assert asyncio.run(scenario()) == [path]


def test_agent_only_applies_its_policy_to_its_own_adapter() -> None:
    from dbus_fast.errors import DBusError

    from toothspin.bluez import _Agent

    manager = BluetoothManager(bus=None, adapter="hci1")  # type: ignore[arg-type]
    agent = _Agent(manager)
    ours = "/org/bluez/hci1/dev_34_39_16_5D_41_B9"
    others = "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF"

    # Pairing window closed: our adapter refuses, HA's adapter is left alone.
    for call in (lambda d: agent.RequestConfirmation.__wrapped__(agent, d, 123456),
                 lambda d: agent.RequestAuthorization.__wrapped__(agent, d)):
        try:
            call(ours)
            raise AssertionError("pairing on our adapter should be refused")
        except DBusError:
            pass
        call(others)
    agent.AuthorizeService.__wrapped__(agent, others, "0000110a-0000-1000-8000-00805f9b34fb")


def test_phones_may_connect_on_their_own_unless_restricted() -> None:
    from toothspin.bluez import _Agent

    path = "/org/bluez/hci0/dev_34_39_16_5D_41_B9"
    strict = BluetoothManager(bus=None, allow_phone_connect=False)  # type: ignore[arg-type]
    allowing = BluetoothManager(bus=None)  # type: ignore[arg-type]  # the default
    for manager in (strict, allowing):
        manager._devices[path] = {"Address": "34:39:16:5D:41:B9", "Paired": True}
    assert not strict.connection_allowed(path)
    assert allowing.connection_allowed(path)
    # A device that never paired is refused outside the pairing window.
    stranger = "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF"
    allowing._devices[stranger] = {"Address": "AA:BB:CC:DD:EE:FF", "Paired": False}
    assert not allowing.connection_allowed(stranger)
    # The agent accepts the phone's own A2DP connection without raising.
    _Agent(allowing).AuthorizeService.__wrapped__(
        _Agent(allowing), path, "0000110a-0000-1000-8000-00805f9b34fb"
    )


def test_pin_pairing_answers_with_the_pin_only_on_our_adapter() -> None:
    from dbus_fast.errors import DBusError

    from toothspin.bluez import _Agent

    ours = "/org/bluez/hci0/dev_34_39_16_5D_41_B9"
    others = "/org/bluez/hci1/dev_AA_BB_CC_DD_EE_FF"
    manager = BluetoothManager(bus=None, pin="482913")  # type: ignore[arg-type]
    agent = _Agent(manager)
    # No pairing window needed: the PIN is the secret.
    assert agent.RequestPinCode.__wrapped__(agent, ours) == "482913"
    assert manager.pin_pairing
    # Other adapters never get our PIN.
    assert agent.RequestPinCode.__wrapped__(agent, others) == "0000"
    # Pairing without a PIN (Just Works) still needs the window.
    try:
        agent.RequestConfirmation.__wrapped__(agent, ours, 123456)
        raise AssertionError("Just Works pairing should need the window")
    except DBusError:
        pass
    # Without BT_PIN, PIN requests need the window too.
    plain = _Agent(BluetoothManager(bus=None))  # type: ignore[arg-type]
    try:
        plain.RequestPinCode.__wrapped__(plain, ours)
        raise AssertionError("PIN request without BT_PIN should need the window")
    except DBusError:
        pass


def test_pin_request_without_a_pin_resets_the_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    from dbus_fast.errors import DBusError

    from toothspin import bluez
    from toothspin.bluez import _Agent

    ours = "/org/bluez/hci0/dev_34_39_16_5D_41_B9"
    others = "/org/bluez/hci1/dev_AA_BB_CC_DD_EE_FF"
    writes: list[tuple[str, object]] = []

    async def set_property(_bus, _service, _path, _iface, name, value):  # noqa: ANN001
        writes.append((name, value.value))

    monkeypatch.setattr(bluez.dbus, "set_property", set_property)

    async def scenario() -> None:
        manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
        manager._devices[ours] = {"Address": "34:39:16:5D:41:B9", "Connected": True}
        await manager.open_pairing(60)
        assert ("Powered", False) not in writes  # a phone is connected: left alone
        agent = _Agent(manager)
        # Legacy pairing on our adapter: refused, the adapter reset, the user told.
        with pytest.raises(DBusError):
            agent.RequestPinCode.__wrapped__(agent, ours)
        await asyncio.sleep(0)
        assert writes[-4:] == [("Powered", False), ("Powered", True),
                               ("Pairable", True), ("Discoverable", True)]
        assert "reset" in (manager.pairing_notice or "")
        # Only once per window: a second PIN request means the reset didn't help.
        writes.clear()
        with pytest.raises(DBusError):
            agent.RequestPinCode.__wrapped__(agent, ours)
        await asyncio.sleep(0)
        assert writes == []
        assert "replug" in (manager.pairing_notice or "")
        # Other adapters keep answering PIN requests.
        assert agent.RequestPinCode.__wrapped__(agent, others) == "0000"
        # Pairing succeeds: the notice goes.
        manager._on_message(_signal(
            "PropertiesChanged", "org.freedesktop.DBus.Properties", ours, "sa{sv}as",
            ["org.bluez.Device1", {"Paired": Variant("b", True)}, []],
        ))
        assert manager.pairing_notice is None

    asyncio.run(scenario())


def test_pairing_window_resets_the_adapter_only_when_idle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from toothspin import bluez

    phone = "/org/bluez/hci0/dev_34_39_16_5D_41_B9"
    writes: list[tuple[str, object]] = []

    async def set_property(_bus, _service, _path, _iface, name, value):  # noqa: ANN001
        writes.append((name, value.value))

    monkeypatch.setattr(bluez.dbus, "set_property", set_property)

    async def scenario() -> None:
        manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
        manager._devices[phone] = {"Address": "34:39:16:5D:41:B9", "Connected": False}
        await manager.open_pairing(60)
        assert writes[:2] == [("Powered", False), ("Powered", True)]
        # Extending an open window doesn't reset again.
        writes.clear()
        await manager.open_pairing(60)
        assert ("Powered", False) not in writes
        await manager.close_pairing()
        # A phone is playing: no reset, it would drop the stream.
        manager._devices[phone]["Connected"] = True
        writes.clear()
        await manager.open_pairing(60)
        assert ("Powered", False) not in writes
        await manager.close_pairing()

    asyncio.run(scenario())


def test_reconnects_once_when_the_phone_plays_but_not_to_us(monkeypatch) -> None:  # noqa: ANN001
    import asyncio

    from toothspin import bluez

    monkeypatch.setattr(bluez, "ROUTING_POLL_S", 0.01)
    monkeypatch.setattr(bluez, "ROUTING_STUCK_S", 0.05)
    monkeypatch.setattr(bluez, "ROUTING_CHECK_S", 0.5)
    monkeypatch.setattr(bluez, "ROUTING_RECONNECT_GAPS_S", (0.01, 0.02))
    device = "/org/bluez/hci0/dev_34_39_16_5D_41_B9"

    async def scenario(transport_state: str, player_status: str) -> list[str]:
        calls: list[str] = []

        async def call(_bus, _service, _path, _iface, member, *args):  # noqa: ANN001, ANN002
            calls.append(member)
            await asyncio.sleep(0)

        monkeypatch.setattr(bluez.dbus, "call", call)
        monkeypatch.setattr(bluez.asyncio, "sleep", _fast_sleep)
        manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
        manager._devices[device] = {"Address": "34:39:16:5D:41:B9", "Paired": True, "Connected": True}
        manager._transports[device + "/fd0"] = {"State": transport_state}
        manager._players[device + "/avrcp/player0"] = {"Status": player_status}
        await manager.connect_device("34:39:16:5D:41:B9")
        while manager._routing_tasks:
            await asyncio.gather(*list(manager._routing_tasks.values()))
        return calls

    # Playing, but the stream to us never starts: two reconnects, then it
    # gives up.
    assert asyncio.run(scenario("idle", "playing")) == [
        "Connect", "Disconnect", "Connect", "Disconnect", "Connect"
    ]
    # Streaming to us, or simply paused: leave it alone.
    assert asyncio.run(scenario("active", "playing")) == ["Connect"]
    assert asyncio.run(scenario("idle", "paused")) == ["Connect"]


_real_sleep = __import__("asyncio").sleep


async def _fast_sleep(seconds: float) -> None:
    await _real_sleep(min(seconds, 0.01))


def test_pressing_connect_wins_over_a_pending_reconnect(monkeypatch) -> None:  # noqa: ANN001
    import asyncio

    from toothspin import bluez

    monkeypatch.setattr(bluez, "ROUTING_POLL_S", 0.01)
    monkeypatch.setattr(bluez, "ROUTING_STUCK_S", 0.05)
    address, device = "34:39:16:5D:41:B9", "/org/bluez/hci0/dev_34_39_16_5D_41_B9"

    async def scenario() -> list[str]:
        calls: list[str] = []
        manager = BluetoothManager(bus=None)  # type: ignore[arg-type]

        async def call(_bus, _service, _path, _iface, member, *args):  # noqa: ANN001, ANN002
            calls.append(member)
            manager._devices[device]["Connected"] = member == "Connect"

        monkeypatch.setattr(bluez.dbus, "call", call)
        manager._devices[device] = {"Address": address, "Paired": True, "Connected": False}
        manager._transports[device + "/fd0"] = {"State": "idle"}
        manager._players[device + "/avrcp/player0"] = {"Status": "playing"}
        await manager.connect_device(address)
        async with asyncio.timeout(5):
            while not manager.reconnecting(address):  # waiting out the 5 s gap
                await asyncio.sleep(0.01)
        manager._transports[device + "/fd0"]["State"] = "active"  # it'll work now
        await manager.connect_device(address)  # the user presses Connect
        await asyncio.sleep(0.2)
        assert not manager.reconnecting(address)
        for task in list(manager._routing_tasks.values()):
            task.cancel()
        return calls

    # No second, automatic Connect after the user's.
    assert asyncio.run(scenario()) == ["Connect", "Disconnect", "Connect"]


def test_connect_waits_for_an_attempt_in_progress(monkeypatch) -> None:  # noqa: ANN001
    import asyncio

    from dbus_fast.errors import DBusError

    from toothspin import bluez

    address, device = "34:39:16:5D:41:B9", "/org/bluez/hci0/dev_34_39_16_5D_41_B9"

    async def scenario() -> bool:
        manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
        manager._devices[device] = {"Address": address, "Paired": True, "Connected": False}

        async def call(*_args):  # noqa: ANN002
            # Someone else's attempt, which succeeds a moment later.
            asyncio.get_running_loop().call_later(
                0.1, manager._devices[device].__setitem__, "Connected", True
            )
            raise DBusError("org.bluez.Error.InProgress", "In Progress")

        monkeypatch.setattr(bluez.dbus, "call", call)
        monkeypatch.setattr(bluez, "ROUTING_RECONNECT_GAPS_S", ())
        await manager.connect_device(address)
        return manager._devices[device]["Connected"]

    assert asyncio.run(scenario())


def test_connects_a_freshly_paired_phone_that_didnt_connect(monkeypatch) -> None:  # noqa: ANN001
    import asyncio

    from toothspin import bluez

    monkeypatch.setattr(bluez, "CONNECT_AFTER_PAIRING_S", 0.01)
    monkeypatch.setattr(bluez, "ROUTING_RECONNECT_GAPS_S", ())
    device = "/org/bluez/hci0/dev_34_39_16_5D_41_B9"

    async def scenario(connected: bool) -> list[str]:
        calls: list[str] = []

        async def call(_bus, _service, _path, _iface, member, *args):  # noqa: ANN001, ANN002
            calls.append(member)

        monkeypatch.setattr(bluez.dbus, "call", call)
        manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
        manager._devices[device] = {"Address": "34:39:16:5D:41:B9", "Paired": True,
                                    "Connected": connected}
        await manager._on_paired(device)
        return calls

    # The phone's own connection broke down while pairing: finish it from here.
    assert asyncio.run(scenario(connected=False)) == ["Connect"]
    # It connected by itself: nothing to do.
    assert asyncio.run(scenario(connected=True)) == []


def test_agent_refuses_call_profiles_but_not_music() -> None:
    import pytest
    from dbus_fast.errors import DBusError

    from toothspin.bluez import _Agent

    manager = BluetoothManager(bus=None, adapter="hci0")  # type: ignore[arg-type]
    agent = _Agent(manager)
    phone = "/org/bluez/hci0/dev_34_39_16_5D_41_B9"
    manager._devices[phone] = {"Address": "34:39:16:5D:41:B9", "Paired": True}
    authorize = agent.AuthorizeService.__wrapped__
    for uuid in ("0000111f-0000-1000-8000-00805f9b34fb", "00001112-0000-1000-8000-00805F9B34FB"):
        with pytest.raises(DBusError):
            authorize(agent, phone, uuid)  # hands-free / headset gateway: calls
    authorize(agent, phone, "0000110a-0000-1000-8000-00805f9b34fb")  # A2DP: music
    # Another adapter's devices are none of ToothSpin's business.
    authorize(agent, "/org/bluez/hci1/dev_AA_BB_CC_DD_EE_FF", "0000111f-0000-1000-8000-00805f9b34fb")


def test_pairing_on_other_adapters_can_be_refused() -> None:
    import pytest
    from dbus_fast.errors import DBusError

    from toothspin.bluez import _Agent

    others = "/org/bluez/hci1/dev_AA_BB_CC_DD_EE_FF"
    manager = BluetoothManager(bus=None, other_adapters_pairing=False)  # type: ignore[arg-type]
    agent = _Agent(manager)
    for call in (lambda: agent.RequestPinCode.__wrapped__(agent, others),
                 lambda: agent.RequestPasskey.__wrapped__(agent, others),
                 lambda: agent.RequestConfirmation.__wrapped__(agent, others, 123456),
                 lambda: agent.RequestAuthorization.__wrapped__(agent, others)):
        with pytest.raises(DBusError):
            call()
    # Devices already paired there still connect.
    agent.AuthorizeService.__wrapped__(agent, others, "0000110a-0000-1000-8000-00805f9b34fb")



def test_position_counts_on_while_playing_and_stops_on_pause(monkeypatch) -> None:  # noqa: ANN001
    from toothspin import bluez

    clock = [100.0]
    monkeypatch.setattr(bluez.time, "monotonic", lambda: clock[0])
    manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
    manager._on_message(  # noqa: SLF001
        _signal(
            "InterfacesAdded", "org.freedesktop.DBus.ObjectManager", "/", "oa{sa{sv}}",
            [PLAYER_PATH, {"org.bluez.MediaPlayer1": {
                "Status": Variant("s", "playing"),
                "Track": Variant("a{sv}", {"Title": Variant("s", "T"), "Duration": Variant("u", 60000)}),
                "Position": Variant("u", 10000),
            }}],
        )
    )
    clock[0] += 5
    assert manager.now_playing("84:0f:4c:90:46:af").position_ms == 15000
    manager._on_message(  # noqa: SLF001
        _signal(
            "PropertiesChanged", "org.freedesktop.DBus.Properties", PLAYER_PATH, "sa{sv}as",
            ["org.bluez.MediaPlayer1", {"Status": Variant("s", "paused")}, []],
        )
    )
    clock[0] += 30
    assert manager.now_playing("84:0f:4c:90:46:af").position_ms == 15000
    manager._on_message(  # noqa: SLF001
        _signal(
            "PropertiesChanged", "org.freedesktop.DBus.Properties", PLAYER_PATH, "sa{sv}as",
            ["org.bluez.MediaPlayer1", {"Status": Variant("s", "playing")}, []],
        )
    )
    clock[0] += 100  # past the end: never beyond the duration
    assert manager.now_playing("84:0f:4c:90:46:af").position_ms == 60000


def test_media_control(monkeypatch) -> None:
    import asyncio
    from toothspin import bluez

    calls = []

    async def fake_call(bus, destination, path, interface, member, *args):
        calls.append((path, interface, member))

    monkeypatch.setattr(bluez.dbus, "call", fake_call)
    manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
    manager._players[PLAYER_PATH] = {"Status": "playing"}

    for command, member in [("play", "Play"), ("pause", "Pause"),
                            ("next", "Next"), ("previous", "Previous")]:
        asyncio.run(manager.media_control("84:0f:4c:90:46:af", command))
        assert calls[-1] == (PLAYER_PATH, "org.bluez.MediaPlayer1", member)
    with pytest.raises(ValueError):
        asyncio.run(manager.media_control("84:0f:4c:90:46:af", "eject"))
    with pytest.raises(KeyError):
        asyncio.run(manager.media_control("00:11:22:33:44:55", "play"))


@pytest.mark.parametrize(
    ("error", "reason", "key_rejected"),
    [
        # What the Pixel answered after its pairing key got out of step.
        (("org.bluez.Error.Failed", "br-connection-key-missing"),
         "The phone rejected the pairing key", True),
        (("org.bluez.Error.AuthenticationFailed", "Authentication Failed"),
         "The phone rejected the pairing key", True),
        (("org.bluez.Error.Failed", "Permission denied"), "The phone rejected the pairing key", True),
        (("org.bluez.Error.Failed", "br-connection-page-timeout"),
         "Phone out of range or its Bluetooth is off", False),
        (("org.bluez.Error.Failed", "Host is down"),
         "Phone out of range or its Bluetooth is off", False),
        (("org.bluez.Error.Failed", "br-connection-refused"), "The phone refused the connection", False),
        (("org.bluez.Error.Failed", "br-connection-profile-unavailable"),
         "The phone offers no music over Bluetooth right now", False),
        (("org.bluez.Error.NotReady", "Resource Not Ready"),
         "ToothSpin's Bluetooth adapter is off", False),
        # The Pixel later, keys still out of step (bluetoothd: Function not implemented).
        (("org.bluez.Error.Failed", "br-connection-unknown"),
         "Unknown Bluetooth error; pairing again may help", False),
        (("org.bluez.Error.Failed", "something new"), "Unknown error (something new)", False),
    ],
)
def test_connect_failures_in_plain_words(error: tuple[str, str], reason: str, key_rejected: bool) -> None:
    from dbus_fast.errors import DBusError

    from toothspin.bluez import connect_failure

    failure = connect_failure(DBusError(*error))
    assert (failure.reason, failure.key_rejected) == (reason, key_rejected)
    assert failure.repair_helps == (key_rejected or "pairing again" in reason)


def test_connect_timeout_in_plain_words() -> None:
    from toothspin.bluez import connect_failure

    assert not connect_failure(TimeoutError()).key_rejected
    assert "didn't answer" in connect_failure(TimeoutError()).reason


def test_failed_connect_is_shown_until_the_phone_connects(monkeypatch) -> None:  # noqa: ANN001
    import asyncio

    from dbus_fast.errors import DBusError

    from toothspin import bluez

    address, device = "34:39:16:5D:41:B9", "/org/bluez/hci0/dev_34_39_16_5D_41_B9"
    manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
    manager._devices[device] = {"Address": address, "Paired": True, "Connected": False}

    def changed(props: dict) -> None:
        manager._on_message(_signal(
            "PropertiesChanged", "org.freedesktop.DBus.Properties", device, "sa{sv}as",
            ["org.bluez.Device1", {k: Variant("b", v) for k, v in props.items()}, []],
        ))

    async def call(*_args):  # noqa: ANN002
        # A phone rejecting the key brings the link up before Connect fails.
        changed({"Connected": True})
        raise DBusError("org.bluez.Error.Failed", "br-connection-key-missing")

    monkeypatch.setattr(bluez.dbus, "call", call)
    with pytest.raises(DBusError):
        asyncio.run(manager.connect_device(address.lower()))
    (phone,) = manager.devices()
    assert phone.failure is None  # hidden while the link is up
    changed({"Connected": False})
    (phone,) = manager.devices()
    assert phone.failure is not None and phone.failure.key_rejected

    changed({"Connected": True})
    changed({"ServicesResolved": True})
    changed({"Connected": False})
    (phone,) = manager.devices()
    assert phone.failure is None


def test_repair_keeps_the_phone_listed_until_it_paired_again(monkeypatch) -> None:  # noqa: ANN001
    import asyncio

    from toothspin import bluez

    address, device = "34:39:16:5D:41:B9", "/org/bluez/hci0/dev_34_39_16_5D_41_B9"
    calls: list[str] = []

    async def scenario() -> None:
        manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
        manager._devices[device] = {"Address": address, "Alias": "Pixel 10", "Paired": True,
                                    "Connected": False}

        async def call(_bus, _service, _path, _iface, member, *args):  # noqa: ANN001, ANN002
            calls.append(member)
            if member == "RemoveDevice":
                manager._on_message(_signal(
                    "InterfacesRemoved", "org.freedesktop.DBus.ObjectManager", "/", "oas",
                    [device, ["org.bluez.Device1"]],
                ))

        async def set_property(*_args):  # noqa: ANN002
            pass

        monkeypatch.setattr(bluez.dbus, "call", call)
        monkeypatch.setattr(bluez.dbus, "set_property", set_property)
        await manager.repair_device(address.lower(), pairing_seconds=60)
        assert calls == ["RemoveDevice"]
        assert manager.pairing_remaining is not None
        (phone,) = manager.devices()
        assert (phone.address, phone.name, phone.repairing) == (address, "Pixel 10", True)

        # The phone pairs again: listed as the paired device it is.
        manager._on_message(_signal(
            "InterfacesAdded", "org.freedesktop.DBus.ObjectManager", "/", "oa{sa{sv}}",
            [device, {"org.bluez.Device1": {"Address": Variant("s", address),
                                            "Paired": Variant("b", False)}}],
        ))
        assert manager.devices()[0].repairing
        manager._on_message(_signal(
            "PropertiesChanged", "org.freedesktop.DBus.Properties", device, "sa{sv}as",
            ["org.bluez.Device1", {"Paired": Variant("b", True)}, []],
        ))
        (phone,) = manager.devices()
        assert not phone.repairing
        await manager.close_pairing()

    monkeypatch.setattr(bluez, "CONNECT_AFTER_PAIRING_S", 0)
    asyncio.run(scenario())


def test_debug_transport_lifecycle(caplog) -> None:
    from toothspin import bluez, dbus

    caplog.set_level("DEBUG", logger=bluez.__name__)
    manager = BluetoothManager(bus=None)  # type: ignore[arg-type]
    device = PLAYER_PATH.split("/avrcp")[0]
    path = device + "/sep1/fd0"
    manager._on_message(_signal(
        "InterfacesAdded", dbus.OBJECT_MANAGER, "/", "oa{sa{sv}}",
        [device, {bluez.DEVICE: {"Connected": Variant("b", True),
                                 "UUIDs": Variant("as", [bluez.AUDIO_SOURCE_UUID])}}],
    ))
    assert "connected=True" in caplog.text
    assert bluez.AUDIO_SOURCE_UUID in caplog.text
    manager._on_message(_signal(
        "InterfacesAdded", dbus.OBJECT_MANAGER, "/", "oa{sa{sv}}",
        [path, {bluez.TRANSPORT: {"State": Variant("s", "idle"), "Codec": Variant("y", 0)}}],
    ))
    for key, value in [("State", Variant("s", "active")), ("Volume", Variant("q", 80))]:
        manager._on_message(_signal(
            "PropertiesChanged", dbus.PROPERTIES, path, "sa{sv}as",
            [bluez.TRANSPORT, {key: value}, []],
        ))
    manager._on_message(_signal(
        "InterfacesRemoved", dbus.OBJECT_MANAGER, "/", "oas", [path, [bluez.TRANSPORT]],
    ))
    assert f"added {path} state=idle codec_id=0" in caplog.text
    assert f"changed {path} state=active codec_id=0" in caplog.text
    assert caplog.text.count("transport changed") == 1
    assert f"transport removed {path}" in caplog.text
