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
    """Owns one-time Discord codes and remembered verified sessions."""

    def __init__(self, server):
        self.server = server
        self._codes = {}
        self._last_issued = {}
        self._remembered = {}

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

    def _prune(self, now):
        self._codes = {
            code: data
            for code, data in self._codes.items()
            if data["expires_at"] > now
        }
        self._remembered = {
            key: data
            for key, data in self._remembered.items()
            if data["expires_at"] > now
        }
        cutoff = now - max(3600, self.code_cooldown_seconds * 2)
        self._last_issued = {
            discord_id: issued
            for discord_id, issued in self._last_issued.items()
            if issued >= cutoff
        }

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

        for _ in range(32):
            code = str(secrets.randbelow(900000) + 100000)
            if code not in self._codes:
                break
        else:
            raise VerificationError("Could not generate a verification code; try again.")

        ttl = self.code_ttl_seconds
        self._codes[code] = {
            "discord_id": discord_id,
            "created_at": now,
            "expires_at": now + ttl,
        }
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

        discord_id = entry["discord_id"]
        days = self.remember_days
        if days > 0 and hdid and ipid is not None:
            self._remembered[(str(ipid), str(hdid))] = {
                "discord_id": discord_id,
                "expires_at": now + days * 86400,
            }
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
            return
        for key in list(self._remembered):
            key_ipid, key_hdid = key
            if hdid is not None and key_hdid != str(hdid):
                continue
            if ipid is not None and key_ipid != str(ipid):
                continue
            del self._remembered[key]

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
