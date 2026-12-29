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
        verification.update(overrides)
        self.config = {"verification": verification}


def make_manager(**overrides):
    return VerificationManager(FakeServer(**overrides))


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
    pending = vm.issue_code("u2", now=20)["code"]
    vm.forget_discord("u2")
    assert vm.get_remembered("hdid-2", 2, now=21) is None
    assert vm.peek_code(pending, now=21) is None
    # cooldown cleared too
    assert vm.issue_code("u2", now=22)["code"]
