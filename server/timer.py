"""
Countdown timers used by areas, hubs, and characters.

Timer 0 (hub-wide) lives on an `AreaManager`; timers 1-20 are per-area. On
expiry the queued commands run through the area's system executor client
(see `Area.get_script_client`) so automation no longer depends on a real
player staying online or keeping CM/GM status.

Character timers follow the character. If in conflict with area/hub timer
the character timer takes priorty.
"""

import asyncio
import datetime
import logging

logger = logging.getLogger("timer")


def is_cm_plus(client):
    """Area owners (including hub owners) and mods are CM+ for visibility."""
    flag = getattr(client, "is_cm_plus", None)
    if isinstance(flag, bool):
        return flag
    # Lightweight test/fake clients without the Client property.
    area = getattr(client, "area", None)
    return bool(getattr(client, "is_mod", False)) or (
        area is not None and client in getattr(area, "owners", ())
    )


def _broadcast_cm_ooc_hub(hub, msg):
    """Send an OOC message to every distinct CM+ client in a hub."""
    seen = set()
    for area in getattr(hub, "areas", ()):
        for client in list(getattr(area, "clients", ())):
            if client in seen or getattr(client, "is_automation", False):
                continue
            if is_cm_plus(client):
                seen.add(client)
                client.send_ooc(msg)


class Timer:
    """Represents a single countdown timer with attached expiry commands."""

    def __init__(self, _id, area=None, hub=None, character=None, registry=None):
        self.id = _id
        self.area = area
        self.hub = hub
        self.character = character
        self.character_timers = registry
        self.set = False
        self.started = False
        self.hidden = False
        self.static = None
        self.target = None
        self.schedule = None
        self.commands = []
        self.format = "hh:mm:ss.zzz"
        self.interval = 16

    @property
    def scope(self):
        """The hub or area this timer is bound to."""
        return self.hub if self.hub is not None else self.area

    @property
    def label(self):
        """User-facing timer ID string ('0' for the hub timer, else 1-20)."""
        if self.character is not None:
            return str(self.id)
        return "0" if self.hub is not None else str(self.id + 1)

    def timer_expired(self):
        if self.schedule:
            self.schedule.cancel()
            self.schedule = None
        if self.character_timers is not None:
            self.character_timers.on_timer_expired(self)
            return
        scope = self.scope
        # The area or hub this timer belonged to was destroyed at some point
        if scope is None:
            return

        self.static = datetime.timedelta(0)
        self.started = False

        msg = f"Timer {self.label} has expired."
        if self.hidden:
            if self.hub is not None:
                _broadcast_cm_ooc_hub(self.hub, msg)
            elif self.area is not None:
                for client in list(self.area.clients):
                    if is_cm_plus(client) and not getattr(client, "is_automation", False):
                        client.send_ooc(msg)
        else:
            scope.broadcast_ooc(msg)
        self.call_commands()

    def call_commands(self):
        if self.area is None:
            return
        executor = self.area.get_script_client()
        # We clear out the commands as we call them in order one by one
        while len(self.commands) > 0:
            # Take the first command in the list and run it
            cmd_string = self.commands.pop(0)
            parts = cmd_string.split(" ")
            cmd = parts.pop(0).lower()
            arg = ""
            if len(parts) > 0:
                arg = " ".join(parts)[:1024]
            executor.execute(cmd, arg)
            errors = [msg for msg in executor.output if msg.startswith("[ERROR]")]
            if errors:
                for msg in errors:
                    text = f"[Timer {self.label}] {msg}"
                    if self.character_timers is not None:
                        self.character_timers.notify_ooc(self, text)
                    elif self.hidden:
                        if self.hub is not None:
                            _broadcast_cm_ooc_hub(self.hub, text)
                        elif self.area is not None:
                            for client in list(self.area.clients):
                                if is_cm_plus(client) and not getattr(client, "is_automation", False):
                                    client.send_ooc(text)
                    else:
                        self.area.broadcast_ooc(text)
                # Command execution critically failed somewhere. Clear out all
                # commands so the timer doesn't keep fighting us.
                self.commands.clear()
                return


class CharacterTimers:
    """Hub-level registry of timers attached to character folders."""

    TIMER_COUNT = 21  # IDs 0 through 20, same namespace as hub/area timers

    def __init__(self, hub):
        self.hub = hub
        # lowercase folder -> list[Timer | None], indexed by timer ID 0..20
        self._timers = {}

    def canonical_folder(self, name):
        """Return the hub's canonical character folder, or None if invalid."""
        if not name:
            return None
        lowered = name.lower()
        for folder in getattr(self.hub, "char_list", ()):
            if folder.lower() == lowered:
                return folder
        return None

    def _key(self, folder):
        return folder.lower()

    def get(self, folder, timer_id):
        canonical = self.canonical_folder(folder)
        if canonical is None:
            return None
        slots = self._timers.get(self._key(canonical))
        if slots is None:
            return None
        return slots[timer_id]

    def get_or_create(self, folder, timer_id):
        canonical = self.canonical_folder(folder) or folder
        key = self._key(canonical)
        slots = self._timers.get(key)
        if slots is None:
            slots = [None] * self.TIMER_COUNT
            self._timers[key] = slots
        timer = slots[timer_id]
        if timer is None:
            timer = Timer(timer_id, character=canonical, registry=self)
            slots[timer_id] = timer
        return timer

    def iter_set_timers(self):
        for slots in self._timers.values():
            for timer in slots:
                if timer is not None and timer.set:
                    yield timer

    def client_matches(self, client, folder):
        char_id = getattr(client, "char_id", None)
        if char_id is None or char_id < 0:
            return False
        char_list = getattr(self.hub, "char_list", ())
        if char_id >= len(char_list):
            return False
        return char_list[char_id].lower() == folder.lower()

    def holders(self, folder):
        """Clients in this hub currently using the character folder."""
        result = []
        for area in getattr(self.hub, "areas", ()):
            for client in list(getattr(area, "clients", ())):
                if getattr(client, "is_automation", False):
                    continue
                if self.client_matches(client, folder):
                    result.append(client)
        return result

    def cm_clients(self):
        seen = set()
        result = []
        for area in getattr(self.hub, "areas", ()):
            for client in list(getattr(area, "clients", ())):
                if client in seen or getattr(client, "is_automation", False):
                    continue
                if is_cm_plus(client):
                    seen.add(client)
                    result.append(client)
        return result

    def notify_timer_changed(self, timer):
        """Re-send the resolved state of this timer ID to affected clients."""
        for client in self.holders(timer.character):
            area = getattr(client, "area", None)
            if area is not None:
                area.send_resolved_timer_to_client(client, timer.id)

    def notify_ooc(self, timer, msg):
        """Send a character-timer message according to its visibility."""
        recipients = self.cm_clients() if timer.hidden else self.holders(timer.character) + self.cm_clients()
        seen = set()
        for client in recipients:
            if client in seen:
                continue
            seen.add(client)
            client.send_ooc(msg)

    def on_timer_expired(self, timer):
        if timer.schedule:
            timer.schedule.cancel()
            timer.schedule = None
        timer.static = datetime.timedelta(0)
        timer.started = False

        self.notify_ooc(timer, f"Timer {timer.label} [{timer.character}] has expired.")

        if not timer.commands:
            return

        area = timer.area
        area_valid = (
            area is not None
            and area in getattr(getattr(area, "area_manager", None), "areas", ())
        )
        if not area_valid:
            timer.commands.clear()
            warning = (
                f"[Timer {timer.label} [{timer.character}]] Attached commands were "
                "cancelled because the area they were created in no longer exists."
            )
            for client in self.cm_clients():
                client.send_ooc(warning)
            return

        timer.call_commands()


def start_schedule(timer):
    """
    (Re)arm the timer's expiry callback if it's currently running.
    """
    if timer.schedule:
        timer.schedule.cancel()
    if timer.started:
        timer.schedule = asyncio.get_running_loop().call_later(int(timer.static.total_seconds()), timer.timer_expired)
