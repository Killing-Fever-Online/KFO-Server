"""Discord-gated connection verification.

The Discord bridge bot issues short-lived one-time codes to verified members.
Unverified AO connections stay in a quarantined spectator state until they
submit a valid code in OOC with ``/verify <code>``.  Successful verification can
be remembered for a while per (ipid, hdid) pair so regular players do not have
to repeat the flow on every reconnect.
"""

import math
import secrets
import time


class VerificationError(Exception):
    """Raised when a verification code cannot be issued."""


class VerificationManager:
    """Owns one-time Discord codes and remembered verified sessions.

    Pass ``store=database`` in production to persist codes and remembered
    sessions across restarts.  Without a store the manager is memory-only,
    which is useful for tests.
    """

    def __init__(self, server, store=None):
        self.server = server
        self._store = store
        self._codes = {}
        self._last_issued = {}
        self._remembered = {}
        # Quarantine abuse tracking: ipid -> [timestamps]
        self._violations = {}
        self._auto_bans = {}
        self._last_auto_ban_decision = {}
        if self._store is not None:
            self._load_persisted()

    @property
    def _config(self):
        cfg = self.server.config.get("verification", {})
        return cfg if isinstance(cfg, dict) else {}

    def _int(self, key, default):
        try:
            return int(self._config.get(key, default))
        except (TypeError, ValueError):
            return default

    @property
    def enabled(self):
        return bool(self._config.get("enabled", False))

    @property
    def code_ttl_seconds(self):
        return max(1, self._int("code_ttl_seconds", 300))

    @property
    def code_cooldown_seconds(self):
        return max(0, self._int("code_cooldown_seconds", 60))

    @property
    def max_attempts(self):
        return max(1, self._int("code_max_attempts", 5))

    @property
    def quarantine_timeout_seconds(self):
        return max(1, self._int("quarantine_timeout_seconds", 120))

    @property
    def quarantine_max(self):
        return max(0, self._int("quarantine_max", 32))

    @property
    def quarantine_per_ip(self):
        return max(0, self._int("quarantine_per_ip", 2))

    @property
    def pre_handshake_per_ip(self):
        return max(0, self._int("pre_handshake_per_ip", 2))

    @property
    def violation_window_seconds(self):
        return max(1, self._int("quarantine_violation_window_seconds", 15))

    @property
    def violation_limit(self):
        return max(1, self._int("quarantine_violation_limit", 4))

    @property
    def auto_ban_seconds(self):
        return max(1, self._int("quarantine_auto_ban_seconds", 3600))

    @property
    def repeat_ban_seconds(self):
        return max(1, self._int("quarantine_repeat_ban_seconds", 86400))

    @property
    def repeat_window_seconds(self):
        return max(1, self._int("quarantine_repeat_window_seconds", 86400))

    @property
    def reserved_verified_slots(self):
        return max(0, self._int("reserved_verified_slots", 8))

    @property
    def remember_days(self):
        return max(0, self._int("remember_days", 7))

    @property
    def min_account_age_days(self):
        return max(0, self._int("min_account_age_days", 0))

    @property
    def discord_role_id(self):
        value = self._config.get("discord_role_id", "")
        return str(value).strip() if value is not None else ""

    @property
    def discord_guild_id(self):
        value = self._config.get("discord_guild_id", "")
        return str(value).strip() if value is not None else ""

    def _load_persisted(self):
        """Restore codes and remembered sessions from the database."""
        now = time.time()
        for row in self._store.load_verification_codes():
            if row["expires_at"] <= now:
                continue
            self._codes[str(row["code"])] = {
                "discord_id": str(row["discord_id"]),
                "created_at": row["created_at"],
                "expires_at": row["expires_at"],
            }
        for row in self._store.load_verification_sessions():
            if row["expires_at"] <= now:
                continue
            key = (str(row["ipid"]), str(row["hdid"]))
            self._remembered[key] = {
                "discord_id": str(row["discord_id"]),
                "expires_at": row["expires_at"],
            }
        self._store.delete_expired_verification_codes(now)
        self._store.delete_expired_verification_sessions(now)

    def _prune(self, now):
        expired_codes = [
            code
            for code, data in self._codes.items()
            if data["expires_at"] <= now
        ]
        self._codes = {
            code: data
            for code, data in self._codes.items()
            if data["expires_at"] > now
        }
        expired_sessions = [
            key
            for key, data in self._remembered.items()
            if data["expires_at"] <= now
        ]
        self._remembered = {
            key: data
            for key, data in self._remembered.items()
            if data["expires_at"] > now
        }
        if self._store is not None:
            for code in expired_codes:
                self._store.delete_verification_code(code=code)
            for ipid, hdid in expired_sessions:
                self._store.delete_verification_sessions(
                    ipid=ipid, hdid=hdid
                )
        cutoff = now - max(3600, self.code_cooldown_seconds * 2)
        self._last_issued = {
            discord_id: issued
            for discord_id, issued in self._last_issued.items()
            if issued >= cutoff
        }
        violation_cutoff = now - self.violation_window_seconds
        self._violations = {
            key: [stamp for stamp in stamps if stamp > violation_cutoff]
            for key, stamps in self._violations.items()
            if any(stamp > violation_cutoff for stamp in stamps)
        }
        repeat_cutoff = now - self.repeat_window_seconds
        self._auto_bans = {
            key: [stamp for stamp in stamps if stamp > repeat_cutoff]
            for key, stamps in self._auto_bans.items()
            if any(stamp > repeat_cutoff for stamp in stamps)
        }
        self._last_auto_ban_decision = {
            key: stamp
            for key, stamp in self._last_auto_ban_decision.items()
            if now - stamp < max(2, self.violation_window_seconds)
        }

    def record_violation(self, ipid, reason="", now=None):
        """Record a quarantine rule violation for an IPID.

        Returns a ban decision dict once the configured strike limit is hit,
        otherwise ``None``.  Decisions are suppressed briefly after firing so
        a burst of buffered packets cannot create duplicate bans.
        """
        if not self.enabled or ipid is None:
            return None
        now = time.time() if now is None else now
        self._prune(now)
        key = str(ipid)
        last_decision = self._last_auto_ban_decision.get(key)
        if last_decision is not None and now - last_decision < 2:
            return None

        stamps = self._violations.get(key, [])
        cutoff = now - self.violation_window_seconds
        stamps = [stamp for stamp in stamps if stamp > cutoff]
        stamps.append(now)
        self._violations[key] = stamps
        if len(stamps) < self.violation_limit:
            return None

        previous = self._auto_bans.get(key, [])
        previous = [
            stamp for stamp in previous
            if stamp > now - self.repeat_window_seconds
        ]
        repeat = bool(previous)
        previous.append(now)
        self._auto_bans[key] = previous
        self._violations.pop(key, None)
        self._last_auto_ban_decision[key] = now
        duration = self.repeat_ban_seconds if repeat else self.auto_ban_seconds
        reason_text = "Quarantine spam"
        if reason:
            reason_text = f"{reason_text}: {reason}"
        return {
            "duration_seconds": duration,
            "reason": reason_text,
            "repeat": repeat,
            "violations": len(stamps),
        }

    def clear_violations(self, ipid):
        """Forget pending strikes for an IPID, e.g. after it verifies."""
        if ipid is not None:
            self._violations.pop(str(ipid), None)

    def issue_code(self, discord_id, now=None):
        """Create a one-time code for a Discord user id.

        Returns a dict with ``code`` and ``ttl``.  Raises VerificationError if
        verification is disabled or the user is still on cooldown.
        """
        if not self.enabled:
            raise VerificationError("Verification is not enabled on this server.")
        now = time.time() if now is None else now
        self._prune(now)

        discord_id = str(discord_id)
        cooldown = self.code_cooldown_seconds
        last_issued = self._last_issued.get(discord_id)
        if cooldown and last_issued is not None and now - last_issued < cooldown:
            remaining = math.ceil(cooldown - (now - last_issued))
            raise VerificationError(
                f"Please wait {remaining}s before requesting another code."
            )

        # Only one active code per Discord user.
        for code, data in list(self._codes.items()):
            if data["discord_id"] == discord_id:
                del self._codes[code]
                if self._store is not None:
                    self._store.delete_verification_code(code=code)

        for _ in range(32):
            code = str(secrets.randbelow(900000) + 100000)
            if code not in self._codes:
                break
        else:
            raise VerificationError("Could not generate a verification code; try again.")

        ttl = self.code_ttl_seconds
        expires_at = now + ttl
        self._codes[code] = {
            "discord_id": discord_id,
            "created_at": now,
            "expires_at": expires_at,
        }
        if self._store is not None:
            self._store.save_verification_code(
                code, discord_id, now, expires_at
            )
        self._last_issued[discord_id] = now
        return {"code": code, "ttl": ttl}

    def peek_code(self, code, now=None):
        """Check whether a code is currently valid without consuming it."""
        if not self.enabled:
            return None
        code = str(code or "").strip()
        if not code:
            return None
        now = time.time() if now is None else now
        self._prune(now)
        entry = self._codes.get(code)
        if entry is None or entry["expires_at"] <= now:
            return None
        return {"discord_id": entry["discord_id"]}

    def verify_code(self, code, hdid, ipid, now=None):
        """Consume a valid code and optionally remember the client.

        Returns ``{"discord_id": ...}`` on success, otherwise ``None``.
        """
        if not self.enabled:
            return None
        code = str(code or "").strip()
        if not code:
            return None
        now = time.time() if now is None else now
        self._prune(now)

        entry = self._codes.pop(code, None)
        if entry is None or entry["expires_at"] <= now:
            return None
        if self._store is not None:
            self._store.delete_verification_code(code=code)

        discord_id = entry["discord_id"]
        days = self.remember_days
        if days > 0 and hdid and ipid is not None:
            expires_at = now + days * 86400
            self._remembered[(str(ipid), str(hdid))] = {
                "discord_id": discord_id,
                "expires_at": expires_at,
            }
            if self._store is not None:
                self._store.save_verification_session(
                    ipid, hdid, discord_id, expires_at
                )
        return {"discord_id": discord_id}

    def get_remembered(self, hdid, ipid, now=None):
        """Return the remembered verification entry for an IP+HDID pair."""
        if not self.enabled or not hdid or ipid is None or self.remember_days <= 0:
            return None
        now = time.time() if now is None else now
        self._prune(now)
        key = (str(ipid), str(hdid))
        entry = self._remembered.get(key)
        if entry is None or entry["expires_at"] <= now:
            self._remembered.pop(key, None)
            return None
        return entry

    def forget_remembered(self, hdid=None, ipid=None):
        """Remove remembered entries matching HDID and/or IPID."""
        if hdid is None and ipid is None:
            self._remembered.clear()
            if self._store is not None:
                self._store.delete_verification_sessions()
            return
        for key in list(self._remembered):
            key_ipid, key_hdid = key
            if hdid is not None and key_hdid != str(hdid):
                continue
            if ipid is not None and key_ipid != str(ipid):
                continue
            del self._remembered[key]
        if self._store is not None:
            self._store.delete_verification_sessions(
                ipid=ipid, hdid=hdid
            )

    def forget_discord(self, discord_id):
        """Revoke remembered sessions and pending codes for a Discord user."""
        discord_id = str(discord_id)
        for key in list(self._remembered):
            if self._remembered[key].get("discord_id") == discord_id:
                del self._remembered[key]
        for code in list(self._codes):
            if self._codes[code].get("discord_id") == discord_id:
                del self._codes[code]
        self._last_issued.pop(discord_id, None)
        if self._store is not None:
            self._store.delete_verification_code(discord_id=discord_id)
            self._store.delete_verification_sessions(
                discord_id=discord_id
            )
