"""Tests for hidden and character-attached timers."""

import pytest

from server.area import Area
from server.commands.roleplay import ooc_cmd_timer
from server.exceptions import ArgumentError
from server.timer import CharacterTimers, Timer


class FakeServer:
    command_aliases = {}


class FakeHubManager:
    def __init__(self):
        self.server = FakeServer()
        self.hubs = []


class FakeAreaManager:
    def __init__(self, char_list=None):
        self.hub_manager = FakeHubManager()
        self.server = self.hub_manager.server
        self.owners = set()
        self.areas = []
        self.char_list = char_list or ["Phoenix Wright", "Maya"]
        self.timer = Timer(0, hub=self)
        self.character_timers = CharacterTimers(self)
        self.character_data = {}

    @property
    def clients(self):
        result = set()
        for area in self.areas:
            result |= area.clients
        return result

    def sync_timer(self, timer_id):
        for area in self.areas:
            area.sync_timer(timer_id)

    def broadcast_ooc(self, msg, exclude_list=None):
        pass


class FakeClient:
    def __init__(self, hub, client_id=1, char_id=0, showname=None, is_mod=False):
        self.id = client_id
        self.area = None
        self.char_id = char_id
        self.showname = showname or f"Client{client_id}"
        self.is_mod = is_mod
        self.is_automation = False
        self.server = hub.server
        self.timer_packets = []
        self.ooc = []

    def send_timer_set_time(self, timer_id=None, new_time=None, start=False, timer=None):
        self.timer_packets.append((timer_id, new_time, start, timer))

    def send_ooc(self, msg):
        self.ooc.append(msg)

    def send_command(self, *args):
        pass

    def last_timer(self, timer_id):
        for packet in reversed(self.timer_packets):
            if packet[0] == timer_id:
                return packet
        return None


def make_hub():
    hub = FakeAreaManager()
    area = Area(hub, "Courtroom")
    hub.areas.append(area)
    cm = FakeClient(hub, 1, char_id=1, showname="CM")
    area._owners.add(cm)
    area.clients.add(cm)
    cm.area = area
    normal = FakeClient(hub, 2, char_id=0, showname="Phoenix")
    area.clients.add(normal)
    normal.area = area
    return hub, area, cm, normal


def packed_time(packet):
    return packet[1]


def test_hidden_public_timer_visible_only_to_cm_plus():
    hub, area, cm, normal = make_hub()
    ooc_cmd_timer(cm, "1 10m")
    assert packed_time(normal.last_timer(1)) == 600000

    ooc_cmd_timer(cm, "1 hide")
    assert normal.last_timer(1)[1] is None
    assert packed_time(cm.last_timer(1)) == 600000

    normal.ooc.clear()
    cm.ooc.clear()
    ooc_cmd_timer(normal, "")
    assert "Timer 1" not in normal.ooc[-1]
    ooc_cmd_timer(cm, "")
    assert "Timer 1 (hidden)" in cm.ooc[-1]


def test_character_timer_overrides_public_and_follows_character():
    hub, area, cm, normal = make_hub()
    ooc_cmd_timer(cm, '1 "Phoenix Wright" 10m')
    ooc_cmd_timer(cm, "1 5m")
    # Phoenix sees the character timer, CM (not using Phoenix) sees public.
    assert packed_time(normal.last_timer(1)) == 600000
    assert packed_time(cm.last_timer(1)) == 300000

    # Holder disconnects; a new client selects Phoenix and receives it.
    area.clients.remove(normal)
    replacement = FakeClient(hub, 3, char_id=0, showname="NewPhoenix")
    replacement.area = area
    area.clients.add(replacement)
    area.update_timers(replacement)
    assert packed_time(replacement.last_timer(1)) == 600000
    assert replacement.last_timer(1)[3].character == "Phoenix Wright"

    # Switching away drops the override and falls back to the public timer.
    replacement.char_id = 1
    area.update_timers(replacement)
    assert packed_time(replacement.last_timer(1)) == 300000


def test_character_timer_offline_target_and_spaces_quote_error():
    hub, area, cm, normal = make_hub()
    ooc_cmd_timer(cm, '1 "Maya" 10m')
    maya = FakeClient(hub, 4, char_id=1)
    maya.area = area
    area.clients.add(maya)
    area.update_timers(maya)
    assert packed_time(maya.last_timer(1)) == 600000

    with pytest.raises(ArgumentError, match="quoted"):
        ooc_cmd_timer(cm, "1 Phoenix Wright 10m")


def test_character_timer_hidden_and_expiry_visibility():
    hub, area, cm, normal = make_hub()
    ooc_cmd_timer(cm, '1 "Phoenix Wright" 10m hide')
    assert normal.last_timer(1)[1] is None
    # CM is on another character, so the hidden character timer is list-only.
    assert cm.last_timer(1) is None
    cm.ooc.clear()
    ooc_cmd_timer(cm, "")
    assert "Timer 1 [Phoenix Wright] (hidden)" in cm.ooc[-1]

    normal.ooc.clear()
    cm.ooc.clear()
    timer = hub.character_timers.get("Phoenix Wright", 1)
    hub.character_timers.on_timer_expired(timer)
    assert normal.ooc == []
    assert any("Timer 1 [Phoenix Wright] has expired." in msg for msg in cm.ooc)

    normal.ooc.clear()
    cm.ooc.clear()
    ooc_cmd_timer(cm, "2 10m hide")
    public = area.timers[1]
    public.call_commands = lambda: None
    public.timer_expired()
    assert normal.ooc == []
    assert any("Timer 2 has expired." in msg for msg in cm.ooc)


def test_character_timer_deleted_area_cancels_commands_and_warns_cm():
    hub, area, cm, normal = make_hub()
    ooc_cmd_timer(cm, '1 "Phoenix Wright" 10m')
    ooc_cmd_timer(cm, '1 "Phoenix Wright" /h hello')
    timer = hub.character_timers.get("Phoenix Wright", 1)
    assert timer.commands == ["h hello"]
    assert timer.area is area

    other = Area(hub, "Other")
    hub.areas.append(other)
    cm2 = FakeClient(hub, 5, char_id=1, showname="OtherCM")
    other._owners.add(cm2)
    other.clients.add(cm2)
    cm2.area = other

    hub.areas.remove(area)
    cm2.ooc.clear()
    hub.character_timers.on_timer_expired(timer)
    assert timer.commands == []
    assert any("Attached commands were cancelled" in msg for msg in cm2.ooc)
