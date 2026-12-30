import time

import pytest

from server.verification import VerificationError, VerificationManager


class FakeServer:
    def __init__(self, **overrides):
        verification = {
            "enabled": True,
            "code_ttl_seconds": 300,
            "code_cooldown_seconds": 60,
            "code_max_attempts": 5,
            "quarantine_timeout_seconds": 120,
            "quarantine_max": 32,
            "remember_days": 7,
            "reserved_verified_slots": 8,
        }
        verification.update(
            {
                "quarantine_per_ip": 2,
                "pre_handshake_per_ip": 2,
                "quarantine_violation_window_seconds": 15,
                "quarantine_violation_limit": 4,
                "quarantine_auto_ban_seconds": 3600,
                "quarantine_repeat_ban_seconds": 86400,
                "quarantine_repeat_window_seconds": 86400,
            }
        )
        verification.update(overrides)
        self.config = {"verification": verification}


def make_manager(**overrides):
    return VerificationManager(FakeServer(**overrides))


class FakeStore:
    """In-memory stand-in for the database verification persistence methods."""

    def __init__(self):
        self.codes = {}
        self.sessions = {}

    def load_verification_codes(self):
        return [
            {"code": code, **data}
            for code, data in self.codes.items()
        ]

    def save_verification_code(
        self, code, discord_id, created_at, expires_at
    ):
        self.codes[str(code)] = {
            "discord_id": str(discord_id),
            "created_at": created_at,
            "expires_at": expires_at,
        }

    def delete_verification_code(self, code=None, discord_id=None):
        for key, data in list(self.codes.items()):
            if code is not None and key != str(code):
                continue
            if discord_id is not None and data["discord_id"] != str(discord_id):
                continue
            del self.codes[key]

    def delete_expired_verification_codes(self, now):
        self.codes = {
            code: data
            for code, data in self.codes.items()
            if data["expires_at"] > now
        }

    def load_verification_sessions(self):
        return [
            {"ipid": ipid, "hdid": hdid, **data}
            for (ipid, hdid), data in self.sessions.items()
        ]

    def save_verification_session(
        self, ipid, hdid, discord_id, expires_at
    ):
        self.sessions[(int(ipid), str(hdid))] = {
            "discord_id": str(discord_id),
            "expires_at": expires_at,
        }

    def delete_verification_sessions(
        self, ipid=None, hdid=None, discord_id=None
    ):
        for (key_ipid, key_hdid), data in list(self.sessions.items()):
            if ipid is not None and key_ipid != int(ipid):
                continue
            if hdid is not None and key_hdid != str(hdid):
                continue
            if (
                discord_id is not None
                and data["discord_id"] != str(discord_id)
            ):
                continue
            del self.sessions[(key_ipid, key_hdid)]

    def delete_expired_verification_sessions(self, now):
        self.sessions = {
            key: data
            for key, data in self.sessions.items()
            if data["expires_at"] > now
        }


def test_codes_and_sessions_persist_across_restart():
    now = time.time()
    store = FakeStore()
    vm1 = VerificationManager(FakeServer(), store=store)
    code = vm1.issue_code("u1", now=now)["code"]
    assert code in store.codes

    # An unconsumed code survives a restart.
    vm2 = VerificationManager(FakeServer(), store=store)
    assert vm2.peek_code(code, now=now + 1) == {"discord_id": "u1"}
    assert vm2.verify_code(code, "hdid-a", 7, now=now + 2) == {
        "discord_id": "u1"
    }
    assert code not in store.codes

    # The remembered session survives another restart.
    vm3 = VerificationManager(FakeServer(), store=store)
    remembered = vm3.get_remembered("hdid-a", 7, now=now + 3)
    assert remembered is not None
    assert remembered["discord_id"] == "u1"

    # Expired persisted sessions are pruned on load.
    vm3._remembered[("7", "hdid-a")]["expires_at"] = now - 1
    store.save_verification_session(7, "hdid-a", "u1", now - 1)
    vm4 = VerificationManager(FakeServer(), store=store)
    assert vm4.get_remembered("hdid-a", 7, now=now + 4) is None
    assert not store.sessions


def test_forget_discord_removes_persisted_state():
    now = time.time()
    store = FakeStore()
    vm1 = VerificationManager(FakeServer(), store=store)
    code = vm1.issue_code("u1", now=now)["code"]
    vm1.verify_code(code, "hdid-a", 7, now=now + 1)

    vm2 = VerificationManager(FakeServer(), store=store)
    other = vm2.issue_code("u2", now=now + 2)["code"]
    vm2.verify_code(other, "hdid-b", 8, now=now + 3)

    vm2.forget_discord("u1")
    assert "u1" not in {
        data["discord_id"] for data in store.sessions.values()
    }
    assert "u1" not in {
        data["discord_id"] for data in store.codes.values()
    }

    vm3 = VerificationManager(FakeServer(), store=store)
    assert vm3.get_remembered("hdid-a", 7, now=now + 4) is None
    assert vm3.get_remembered("hdid-b", 8, now=now + 4) is not None


def test_forget_remembered_removes_persisted_session():
    now = time.time()
    store = FakeStore()
    vm1 = VerificationManager(FakeServer(), store=store)
    code = vm1.issue_code("u1", now=now)["code"]
    vm1.verify_code(code, "hdid-a", 7, now=now + 1)

    vm1.forget_remembered(ipid=7)
    assert not store.sessions

    vm2 = VerificationManager(FakeServer(), store=store)
    assert vm2.get_remembered("hdid-a", 7, now=now + 2) is None


def test_disabled_manager_rejects_codes():
    vm = make_manager(enabled=False)
    assert vm.enabled is False
    with pytest.raises(VerificationError):
        vm.issue_code("123")
    assert vm.verify_code("123456", "hdid", 1) is None


def test_code_is_single_use_and_remembered_by_ip_and_hdid():
    vm = make_manager()
    issued = vm.issue_code("discord-user", now=1000)
    code = issued["code"]
    assert len(code) == 6 and code.isdigit()
    assert issued["ttl"] == 300

    # peeking does not consume the code
    assert vm.peek_code(code, now=1001) == {"discord_id": "discord-user"}
    result = vm.verify_code(code, "hdid-a", 7, now=1002)
    assert result == {"discord_id": "discord-user"}
    # single use
    assert vm.verify_code(code, "hdid-a", 7, now=1003) is None

    remembered = vm.get_remembered("hdid-a", 7, now=1004)
    assert remembered is not None
    assert remembered["discord_id"] == "discord-user"

    # IP change (different IPID) requires a new code
    assert vm.get_remembered("hdid-a", 8, now=1004) is None
    # expiry
    assert vm.get_remembered("hdid-a", 7, now=1004 + 7 * 86400) is None


def test_code_expiry_and_cooldown():
    vm = make_manager(code_ttl_seconds=30, code_cooldown_seconds=10)
    issued = vm.issue_code("u1", now=100)
    code = issued["code"]
    assert vm.peek_code(code, now=129) is not None
    assert vm.peek_code(code, now=130) is None

    with pytest.raises(VerificationError):
        vm.issue_code("u1", now=105)
    # after cooldown a new code works, replacing any old code
    second = vm.issue_code("u1", now=111)
    assert vm.peek_code(code, now=111) is None
    assert vm.peek_code(second["code"], now=111) == {"discord_id": "u1"}


def test_forget_remembered_and_forget_discord():
    vm = make_manager()
    c1 = vm.issue_code("u1", now=10)["code"]
    vm.verify_code(c1, "hdid-1", 1, now=11)
    c2 = vm.issue_code("u2", now=10)["code"]
    vm.verify_code(c2, "hdid-2", 2, now=11)

    vm.forget_remembered(hdid="hdid-1")
    assert vm.get_remembered("hdid-1", 1, now=12) is None
    assert vm.get_remembered("hdid-2", 2, now=12) is not None

    # Pending codes and remembered sessions are both revoked for a Discord user.
    pending = vm.issue_code("u2", now=71)["code"]
    vm.forget_discord("u2")
    assert vm.get_remembered("hdid-2", 2, now=72) is None
    assert vm.peek_code(pending, now=72) is None
    # cooldown cleared too
    assert vm.issue_code("u2", now=73)["code"]


def test_quarantine_violation_limit_and_repeat_ban_escalation():
    vm = make_manager(
        quarantine_violation_window_seconds=10,
        quarantine_violation_limit=3,
        quarantine_auto_ban_seconds=60,
        quarantine_repeat_ban_seconds=600,
        quarantine_repeat_window_seconds=3600,
    )

    assert vm.record_violation(7, "blocked packet MS", now=100) is None
    assert vm.record_violation(7, "blocked packet MS", now=101) is None
    decision = vm.record_violation(7, "blocked packet MS", now=102)
    assert decision is not None
    assert decision["duration_seconds"] == 60
    assert decision["repeat"] is False
    assert "blocked packet MS" in decision["reason"]

    # A burst of buffered packets after the decision must not issue duplicates.
    assert vm.record_violation(7, "blocked packet MS", now=102.5) is None

    # Other IPIDs start fresh.
    assert vm.record_violation(8, "non-verify OOC", now=103) is None
    assert vm.record_violation(8, "non-verify OOC", now=104) is None
    assert vm.record_violation(8, "non-verify OOC", now=105)[
        "duration_seconds"
    ] == 60

    # Offending again within the repeat window escalates the ban.
    assert vm.record_violation(7, "blocked packet CT", now=200) is None
    assert vm.record_violation(7, "blocked packet CT", now=201) is None
    repeat = vm.record_violation(7, "blocked packet CT", now=202)
    assert repeat["repeat"] is True
    assert repeat["duration_seconds"] == 600


def test_quarantine_violation_window_expires_and_clear_works():
    vm = make_manager(
        quarantine_violation_window_seconds=10,
        quarantine_violation_limit=2,
        quarantine_auto_ban_seconds=60,
    )
    assert vm.record_violation(9, "non-verify OOC", now=100) is None
    # First strike has fallen out of the 10s window.
    assert vm.record_violation(9, "non-verify OOC", now=110.1) is None
    assert vm.record_violation(9, "non-verify OOC", now=111) is not None

    vm.clear_violations(10)
    assert vm.record_violation(10, "invalid verification code", now=200) is None
    vm.clear_violations(10)
    assert vm.record_violation(10, "invalid verification code", now=201) is None
    assert vm.record_violation(10, "invalid verification code", now=202) is not None


def test_disabled_manager_does_not_record_violations():
    vm = make_manager(enabled=False, quarantine_violation_limit=1)
    assert vm.record_violation(1, "blocked packet MS", now=100) is None


def test_auto_ban_kicks_matching_ipid_and_revokes_remembered(monkeypatch):
    from types import SimpleNamespace

    from server import database
    from server.tsuserver import TsuServer3

    class FakeClient:
        def __init__(self, ipid):
            self.ipid = ipid
            self.sent = []
            self.disconnected = False

        def send_command(self, command, *args):
            self.sent.append((command, args))

        def disconnect(self):
            self.disconnected = True

    vm = make_manager()
    code = vm.issue_code("discord-user", now=10)["code"]
    vm.verify_code(code, "hdid-a", 5, now=11)
    assert vm.get_remembered("hdid-a", 5, now=12) is not None

    same_ip_a = FakeClient(5)
    same_ip_b = FakeClient(5)
    other_ip = FakeClient(6)
    server = SimpleNamespace(
        verification=vm,
        client_manager=SimpleNamespace(
            clients={same_ip_a, same_ip_b, other_ip}
        ),
    )
    calls = {}

    def fake_ban(*args, **kwargs):
        calls["ban"] = (args, kwargs)
        return 42

    def fake_log(*args, **kwargs):
        calls["log"] = (args, kwargs)

    monkeypatch.setattr(database, "find_ban", lambda **kwargs: None)
    monkeypatch.setattr(database, "ban", fake_ban)
    monkeypatch.setattr(database, "log_misc", fake_log)

    TsuServer3.auto_ban_ipid(
        server, 5, "Quarantine spam: blocked packet MS", 60, repeat=False
    )

    assert calls["ban"][0] == (5, "Quarantine spam: blocked packet MS")
    assert calls["ban"][1]["ban_type"] == "ipid"
    assert calls["ban"][1]["banned_by"] is None
    assert calls["log"][0] == ("auto_ban",)
    assert same_ip_a.disconnected and same_ip_b.disconnected
    assert not other_ip.disconnected
    assert same_ip_a.sent[0][0] == "KB"
    assert vm.get_remembered("hdid-a", 5, now=12) is None


def test_auto_ban_reuses_existing_ip_ban_without_unique_error(monkeypatch):
    from types import SimpleNamespace

    from server import database
    from server.tsuserver import TsuServer3

    class FakeClient:
        def __init__(self, ipid):
            self.ipid = ipid
            self.sent = []
            self.disconnected = False

        def send_command(self, command, *args):
            self.sent.append((command, args))

        def disconnect(self):
            self.disconnected = True

    vm = make_manager()
    client = FakeClient(840)
    server = SimpleNamespace(
        verification=vm,
        client_manager=SimpleNamespace(clients={client}),
    )
    calls = {}
    existing = SimpleNamespace(ban_id=99, unban_date=None)

    def fail_ban(*args, **kwargs):
        raise AssertionError("database.ban should not be called for existing ban")

    def fake_log(*args, **kwargs):
        calls["log"] = (args, kwargs)

    monkeypatch.setattr(database, "find_ban", lambda **kwargs: existing)
    monkeypatch.setattr(database, "ban", fail_ban)
    monkeypatch.setattr(database, "unban", fail_ban)
    monkeypatch.setattr(database, "log_misc", fake_log)

    TsuServer3.auto_ban_ipid(
        server, 840, "Quarantine spam: blocked packet MS", 3600
    )

    assert client.disconnected
    assert client.sent[0][0] == "KB"
    data = calls["log"][1]["data"]
    assert data["ipid"] == 840
    assert data["ban_id"] == 99
    assert data["ban_created"] is False
