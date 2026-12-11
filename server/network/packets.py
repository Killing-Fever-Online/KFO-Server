"""KFO-only packets outside the aolib spec (second-class packets).

Registered once at import; aolib derives both wire forms from each schema.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List

import aolib
from aolib import FantaForm, PacketOptions

CUSTOM_HEADERS = (
    "TT", "MM", "GM", "TOD", "SD", "CU", "LP", "JSN", "LIST_REASON",
    "ackMS", "joined_area", "client_version", "area_ambient",
    "TST", "TSR", "TR", "TP", "TSS", "TSF", "TIN", "TF",
)

MS_EXTRA_FIELDS = ("third_charid", "third_folder", "third_emote", "third_offset", "third_flip", "video")


def _register(header: str, properties: Dict[str, Any], required: tuple = ()) -> None:
    schema = {"type": "object", "properties": properties, "required": ["$header", *required]}
    aolib.register_packet(header, PacketOptions(schema=schema))


def _cu_encode(packet: Dict[str, Any]) -> List[str]:
    args = [str(packet["authority"]), str(packet["action"])]
    name = packet.get("char_name", "")
    link = packet.get("link", "")
    if name or link:
        args.append(aolib.escape_fanta(name))
    if link:
        args.append(aolib.escape_fanta(link))
    return args


def _cu_decode(args: List[str]) -> Dict[str, Any]:
    packet = {"authority": int(args[0]), "action": int(args[1])}
    if len(args) > 2:
        packet["char_name"] = aolib.unescape_fanta(args[2])
    if len(args) > 3:
        packet["link"] = aolib.unescape_fanta(args[3])
    return packet


def _sd_encode(packet: Dict[str, Any]) -> List[str]:
    return ["*".join(aolib.escape_fanta(pos) for pos in packet.get("positions", []))]


def _sd_decode(args: List[str]) -> Dict[str, Any]:
    raw = args[0] if args else ""
    return {"positions": [aolib.unescape_fanta(pos) for pos in raw.split("*")] if raw else []}


_register("TT", {"state": {"type": "integer"}, "char_name": {"type": "string"}, "emote": {"type": "string"}}, ("state", "char_name", "emote"))
_register("MM", {"mode": {"type": "integer"}}, ("mode",))
_register("GM", {"subtheme": {"type": "string"}}, ("subtheme",))
_register("TOD", {"time": {"type": "string"}}, ("time",))
_register("LP", {"entries": {"type": "array", "items": {"type": "string"}}}, ("entries",))
_register("JSN", {"data": {"type": "string"}}, ("data",))
_register("LIST_REASON", {"reason": {"type": "integer"}, "description": {"type": "string"}}, ("reason", "description"))
_register("ackMS", {})
_register("joined_area", {})
_register("client_version", {"parts": {"type": "array", "items": {"type": "string"}}}, ("parts",))
_register("area_ambient", {"path": {"type": "string"}}, ("path",))
_register("TST", {"timer_id": {"type": "integer"}, "time": {"type": "number"}}, ("timer_id", "time"))
_register("TSR", {"timer_id": {"type": "integer"}, "format": {"type": "string"}}, ("timer_id", "format"))
_register("TR", {"timer_id": {"type": "integer"}}, ("timer_id",))
_register("TP", {"timer_id": {"type": "integer"}}, ("timer_id",))
_register("TSS", {"timer_id": {"type": "integer"}, "step_length": {"type": "number"}}, ("timer_id", "step_length"))
_register("TSF", {"timer_id": {"type": "integer"}, "interval": {"type": "number"}}, ("timer_id", "interval"))
_register("TIN", {"timer_id": {"type": "integer"}, "interval": {"type": "number"}}, ("timer_id", "interval"))
_register("TF", {"timer_id": {"type": "integer"}, "format": {"type": "string"}, "time": {"type": "number"}}, ("timer_id", "format", "time"))

aolib.register_packet(
    "CU",
    PacketOptions(
        schema={
            "type": "object",
            "properties": {
                "authority": {"type": "integer"},
                "action": {"type": "integer"},
                "char_name": {"type": "string", "default": ""},
                "link": {"type": "string", "default": ""},
            },
            "required": ["$header", "authority", "action"],
        },
        fanta=FantaForm(encode=_cu_encode, decode=_cu_decode),
    ),
)

aolib.register_packet(
    "SD",
    PacketOptions(
        schema={
            "type": "object",
            "properties": {"positions": {"type": "array", "items": {"type": "string"}, "default": []}},
            "required": ["$header", "positions"],
        },
        fanta=FantaForm(encode=_sd_encode, decode=_sd_decode),
    ),
)


def extend_fanta(wire: str, *extra: Any) -> str:
    """Append KFO extension slots to an aolib-encoded FantaCode frame."""
    if not extra or wire.startswith("{"):
        return wire
    return wire[:-1] + "".join(f"{aolib.escape_fanta(str(value))}#" for value in extra) + "%"


DESK_MODIFIERS = (
    "hidden", "shown", "hide_during_preanim", "show_during_preanim",
    "hide_and_center_during_preanim", "show_during_preanim_then_center",
)
EMOTE_MODIFIERS = ("no_preanim", "preanim", "preanim_and_objection", "unused_3", "unused_4", "zoom", "objection_zoom")
SHOUT_MODIFIERS = ("none", "hold_it", "objection", "take_that", "custom")
FLIPS = ("none", "horizontal", "vertical", "horizontal_and_vertical")
TEXT_COLORS = ("white", "green", "red", "orange", "blue", "yellow", "pink", "cyan", "grey", "rainbow")

MS_EXTRAS = {
    "third_charid": -1,
    "third_folder": "",
    "third_emote": "",
    "third_offset": "",
    "third_flip": 0,
    "video": "",
}


def enum_name(names: tuple, value: Any, default: str) -> str:
    """Map a legacy wire int (or enum name) onto the aolib enum value."""
    if isinstance(value, bool):
        value = int(value)
    if isinstance(value, int):
        return names[value] if 0 <= value < len(names) else default
    text = str(value).strip()
    return text if text in names else default


def desk_modifier(value: Any) -> str:
    return enum_name(DESK_MODIFIERS, value, "shown")


def emote_modifier(value: Any) -> str:
    return enum_name(EMOTE_MODIFIERS, value, "no_preanim")


def shout_modifier(value: Any) -> str:
    text = str(value).split("<and>")[0]
    if text.isdigit():
        return SHOUT_MODIFIERS[min(int(text), len(SHOUT_MODIFIERS) - 1)]
    return text if text in SHOUT_MODIFIERS else "none"


def flip(value: Any) -> str:
    return enum_name(FLIPS, value, "none")


def text_color(value: Any) -> str:
    return enum_name(TEXT_COLORS, value, "white")


def offset(value: Any) -> Dict[str, Any]:
    """Parse a legacy ``x&y`` offset slot (percent) into an Offset object."""
    if isinstance(value, dict):
        return value
    parts = str(value).split("&") if value not in (None, "") else ["0", "0"]
    x = parts[0] or 0
    y = parts[1] if len(parts) > 1 and parts[1] else 0
    return {"x": float(x) if "." in str(x) else int(x), "y": float(y) if "." in str(y) else int(y)}


def paired(value: Any) -> tuple:
    """Split a legacy ``<charid>^<order>`` pair slot."""
    text = str(value)
    if "^" in text:
        charid, order = text.split("^", 1)
        try:
            return int(charid), int(order)
        except ValueError:
            return -1, 0
    try:
        return int(value), 0
    except (TypeError, ValueError):
        return -1, 0


def effect(value: Any) -> Dict[str, str]:
    """Parse a legacy ``name|folder|sound`` effect slot."""
    if isinstance(value, dict):
        return value
    parts = str(value or "").split("|")
    parts += [""] * (3 - len(parts))
    return {"name": parts[0], "folder": parts[1], "sound": parts[2]}


def _widen_ms(schema: Dict[str, Any]) -> Dict[str, Any]:
    schema = copy.deepcopy(schema)
    props = schema["properties"]
    props["side"] = {"type": "string", "description": "Position name; KFO allows custom positions."}
    props["shout_modifier"] = {"type": "string", "description": "Shout selector; KFO allows custom objections."}
    return schema


MS_TO_CLIENT = _widen_ms(aolib.wire.s2c_schemas["MS"])
MS_TO_SERVER = _widen_ms(aolib.wire.c2s_schemas["MS"])


def _widen_pu(schema: Dict[str, Any]) -> Dict[str, Any]:
    """KFO PU adds desc/format/commands/category-name update types."""
    schema = copy.deepcopy(schema)
    schema["properties"]["type"] = {"type": "string", "description": "Field selector; KFO adds 4-7."}
    return schema


PU_TO_CLIENT = _widen_pu(aolib.wire.s2c_schemas["PU"])


def _sc_names(schema: Dict[str, Any]) -> Dict[str, Any]:
    """KFO's SC carries bare character folder names."""
    schema = copy.deepcopy(schema)
    schema["properties"]["char_data"]["items"] = {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    }
    return schema


SC_TO_CLIENT = _sc_names(aolib.wire.s2c_schemas["SC"])


def _dro_ms(schema: Dict[str, Any]) -> Dict[str, Any]:
    """DRO reads legacy slots 16-21 as single tokens, not AO2 objects."""
    schema = copy.deepcopy(schema)
    props = schema["properties"]
    for key in ("paired_charid", "paired_name", "paired_emote", "offset", "paired_offset", "paired_flip"):
        props[key] = {"type": "string"}
    return schema


MS_TO_DRO = _dro_ms(MS_TO_CLIENT)


def ms_split(stored: Dict[str, Any]) -> tuple:
    """Split a stored MS dict into (packet, extension extras)."""
    extras = {key: stored[key] for key in MS_EXTRAS if key in stored}
    packet = {key: value for key, value in stored.items() if key not in MS_EXTRAS}
    return packet, extras


RT_NAMES = {"testimony1": "witness_testimony", "testimony2": "cross_examination", "judgeruling": "not_guilty"}


def rt_args(name: Any, variant: Any = None) -> tuple:
    """Map a legacy RT wire pair onto (animation, custom name)."""
    text = str(name)
    variant = str(variant)
    if text == "testimony1" and variant == "1":
        return "end_animation", ""
    if text == "judgeruling" and variant == "1":
        return "guilty", ""
    if text in RT_NAMES and variant in ("None", "0"):
        return RT_NAMES[text], ""
    return "custom", text


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _music_effects(value: Any) -> Dict[str, bool]:
    bits = _int(value, 0)
    return {"fade_in": bool(bits & 1), "fade_out": bool(bits & 2), "sync_position": bool(bits & 4)}


def from_positional(header: str, args: list) -> tuple:
    """Convert a demo script's positional packet line into (packet, extras)."""
    def arg(index, default=""):
        return args[index] if index < len(args) else default

    if header == "MS":
        padded = [*args, *([""] * 36)][:36]
        packet = ms_packet(*padded[:30])
        extras = dict(zip(MS_EXTRAS, padded[30:36]))
        return packet, extras
    if header == "CT":
        return {"name": str(arg(0)), "message": str(arg(1)), "is_from_server": str(arg(2, "0")) == "1"}, {}
    if header == "MC":
        return {
            "name": str(arg(0)),
            "char_id": _int(arg(1, -1), -1),
            "showname": str(arg(2)),
            "looping": str(arg(3, "0")) not in ("0", ""),
            "channel": "ambience" if _int(arg(4, 0)) > 0 else "music",
            "effects": _music_effects(arg(5, 0)),
        }, {}
    if header == "BN":
        return {"background": str(arg(0)), "position": str(arg(1))}, {"overlay": str(arg(2)), "mode": _int(arg(3, 1), 1)}
    if header == "HP":
        return {"bar": "defense" if str(arg(0)) == "1" else "prosecution", "value": _int(arg(1))}, {}
    if header == "RT":
        animation, name = rt_args(arg(0), arg(1, None))
        return {"animation": animation, **({"name": name} if name else {})}, {}
    if header == "JD":
        state = {"-1": "by_position", "0": "hidden", "1": "shown"}.get(str(arg(0)), "by_position")
        return {"state": state}, {}
    if header == "GM":
        return {"subtheme": str(arg(0))}, {}
    if header == "ST":
        return {"subtheme": str(arg(0)), "reload": str(arg(1, "1")) in ("1", "true")}, {}
    raise ValueError(f"demo packet header {header!r} is not supported")


PLAYER_LIST_TYPES = ("ooc_name", "char_name", "showname", "area_id")
TIMER_COMMANDS = ("start", "pause", "show", "hide")
AREA_UPDATE_TYPES = ("player_count", "status", "case_manager", "locked")


def _enum_index(names: tuple, value: Any) -> str:
    return str(names.index(value) if value in names else 0)


def _effect_text(value: Any) -> str:
    if not isinstance(value, dict):
        return str(value or "")
    return f"{value.get('name', '')}|{value.get('folder', '')}|{value.get('sound', '')}"


def to_positional(header: str, packet: Dict[str, Any]) -> list:
    """Convert a decoded aolib packet into the legacy positional slots."""
    if header == "HI":
        return [packet.get("hdid", "")]
    if header == "ID":
        return [packet.get("software", ""), packet.get("version", "")]
    if header == "CH":
        return [str(packet.get("char_id", -1))]
    if header == "CC":
        return [str(packet.get("player_id", -1)), str(packet.get("char_id", -1)),
                packet.get("char_password", "")]
    if header == "CT":
        return [packet.get("name", ""), packet.get("message", "")]
    if header == "MS":
        paired = packet.get("paired_charid", -1)
        if packet.get("paired_order"):
            paired = f"{paired}^{packet['paired_order']}"
        offset = packet.get("offset") or {}
        slots = [
            _enum_index(DESK_MODIFIERS, packet.get("desk_modifier", "shown")),
            packet.get("preanim", ""),
            packet.get("character", ""),
            packet.get("emote", ""),
            packet.get("message", ""),
            packet.get("side", ""),
            packet.get("sfx_name", ""),
            _enum_index(EMOTE_MODIFIERS, packet.get("emote_modifier", "no_preanim")),
            str(packet.get("char_id", -1)),
            str(packet.get("sfx_delay", 0)),
            packet.get("shout_modifier", "0"),
            str(packet.get("evidence_id", 0)),
            _enum_index(FLIPS, packet.get("flip", "none")),
            "1" if packet.get("realization") else "0",
            _enum_index(TEXT_COLORS, packet.get("text_color", "white")),
            packet.get("showname", ""),
            str(paired),
            f"{offset.get('x', 0)}&{offset.get('y', 0)}",
            "1" if packet.get("noninterrupting_preanim") else "0",
            "1" if packet.get("sfx_looping") else "0",
            "1" if packet.get("screenshake") else "0",
            packet.get("frames_shake", "") or "-",
            packet.get("frames_realization", "") or "-",
            packet.get("frames_sfx", "") or "-",
            "1" if packet.get("additive") else "0",
            _effect_text(packet.get("effect")),
        ]
        if "third_charid" in packet:
            slots += [packet.get("third_charid", -1), packet.get("video", "")]
        return slots
    if header == "MC":
        effects = packet.get("effects") or {}
        bits = (1 if effects.get("fade_in") else 0) | (2 if effects.get("fade_out") else 0) | (4 if effects.get("sync_position") else 0)
        return [packet.get("name", ""), str(packet.get("char_id", -1)), packet.get("showname", ""),
                "1" if packet.get("looping") else "0", "1" if packet.get("channel") == "ambience" else "0",
                str(bits)]
    if header == "RT":
        animation = packet.get("animation", "")
        if animation == "witness_testimony":
            return ["testimony1"]
        if animation == "cross_examination":
            return ["testimony2"]
        if animation == "not_guilty":
            return ["judgeruling", "0"]
        if animation == "guilty":
            return ["judgeruling", "1"]
        if animation == "end_animation":
            return ["testimony1", "1"]
        return [packet.get("name", "")]
    if header == "HP":
        return ["1" if packet.get("bar") == "defense" else "2", str(packet.get("value", 0))]
    if header == "PE":
        return [packet.get("name", ""), packet.get("description", ""), packet.get("image", "")]
    if header == "DE":
        return [str(packet.get("id", 0))]
    if header == "EE":
        return [str(packet.get("id", 0)), packet.get("name", ""), packet.get("description", ""),
                packet.get("image", "")]
    if header == "ZZ":
        return [packet.get("reason", ""), str(packet.get("reported_player_id", -1))]
    if header in ("askchaa", "RC", "RM", "RD"):
        return []
    if header == "TT":
        return [str(packet.get("state", 0)), packet.get("char_name", ""), packet.get("emote", "")]
    if header == "CU":
        return [str(packet.get("authority", 0)), str(packet.get("action", 0)),
                packet.get("char_name", ""), packet.get("link", "")]
    raise KeyError(header)


def from_args(header: str, args: tuple) -> tuple:
    """Convert a legacy positional send_command call into (packet, extras)."""
    args = tuple(args)

    def arg(index, default=""):
        return args[index] if index < len(args) else default

    def text_list(values):
        return [str(value) for value in values]

    def flatten(values):
        if len(values) == 1 and isinstance(values[0], (list, tuple, set)):
            return list(values[0])
        return list(values)

    if header in ("MS", "RT", "BN", "CT", "MC", "HP", "JD", "GM", "ST"):
        return from_positional(header, list(args))
    if header in ("KK", "KB", "BD", "BB", "ZZ", "SP", "ASS", "JSN", "TOD"):
        field = {
            "KK": "reason", "KB": "reason", "BD": "reason", "BB": "message", "ZZ": "reason",
            "SP": "side", "ASS": "asset_url", "JSN": "data", "TOD": "time",
        }[header]
        return {field: str(arg(0))}, {}
    if header == "FL":
        return {"features": text_list(flatten(args))}, {}
    if header == "FA":
        return {"areas": text_list(flatten(args))}, {}
    if header in ("SM", "FM"):
        return {"music_list": [{"name": str(name)} for name in flatten(args)]}, {}
    if header == "SC":
        return {"char_data": [{"name": str(name)} for name in flatten(args)]}, {}
    if header == "SI":
        return {"char_count": _int(arg(0)), "evi_count": _int(arg(1)), "mus_count": _int(arg(2))}, {}
    if header == "PN":
        return {"player_count": _int(arg(0)), "max_players": _int(arg(1)), "server_description": str(arg(2))}, {}
    if header == "ID":
        return {"player_id": _int(arg(0)), "software": str(arg(1)), "version": str(arg(2))}, {}
    if header == "decryptor":
        return {"value": str(arg(0))}, {}
    if header == "PR":
        return {"id": _int(arg(0)), "type": "remove" if str(arg(1)) == "1" else "add"}, {}
    if header == "PU":
        return {"id": _int(arg(0)), "type": str(_int(arg(1))), "data": str(arg(2))}, {}
    if header == "PV":
        return {"player_id": _int(arg(0)), "char_id": _int(arg(2))}, {}
    if header == "CharsCheck":
        return {"taken": ["taken" if _int(value) != 0 else "free" for value in flatten(args)]}, {}
    if header == "LE":
        evidence = []
        for entry in args:
            parts = list(entry) if isinstance(entry, (tuple, list)) else [str(entry)]
            parts += [""] * (3 - len(parts))
            evidence.append({"name": str(parts[0]), "description": str(parts[1]), "image": str(parts[2])})
        return {"evidence": evidence}, {}
    if header == "ARUP":
        kind = _int(arg(0))
        values = list(args[1:])
        if kind == 0:
            values = [_int(value) for value in values]
        else:
            values = text_list(values)
        return {"update_type": AREA_UPDATE_TYPES[kind] if 0 <= kind < 4 else "status", "update_data": values}, {}
    if header == "TI":
        return {"timer_id": _int(arg(0)), "command": TIMER_COMMANDS[_int(arg(1))] if _int(arg(1)) in range(4) else "start",
                "time": _int(arg(2))}, {}
    if header == "CU":
        return {"authority": _int(arg(0)), "action": _int(arg(1)), "char_name": str(arg(2)), "link": str(arg(3))}, {}
    if header == "TT":
        return {"state": _int(arg(0)), "char_name": str(arg(1)), "emote": str(arg(2))}, {}
    if header == "SD":
        joined = str(arg(0))
        return {"positions": joined.split("*") if joined else []}, {}
    if header == "LP":
        entries = args[0] if len(args) == 1 and isinstance(args[0], (list, tuple)) else args
        return {"entries": text_list(entries)}, {}
    if header == "LIST_REASON":
        return {"reason": _int(arg(0)), "description": str(arg(1))}, {}
    if header == "MM":
        return {"mode": _int(arg(0))}, {}
    if header == "client_version":
        return {"parts": text_list(flatten(args))}, {}
    if header == "TST":
        return {"timer_id": _int(arg(0)), "time": _int(arg(1))}, {}
    if header == "TSR":
        return {"timer_id": _int(arg(0)), "format": str(arg(1))}, {}
    if header in ("TR", "TP"):
        return {"timer_id": _int(arg(0))}, {}
    if header == "TSS":
        return {"timer_id": _int(arg(0)), "step_length": _int(arg(1))}, {}
    if header == "TSF":
        return {"timer_id": _int(arg(0)), "interval": _int(arg(1))}, {}
    if header == "TIN":
        return {"timer_id": _int(arg(0)), "interval": _int(arg(1))}, {}
    if header == "TF":
        return {"timer_id": _int(arg(0)), "format": str(arg(1)), "time": _int(arg(2))}, {}
    if header in ("ackMS", "joined_area", "CHECK", "DONE"):
        return {}, {}
    raise KeyError(header)


def ms_packet(msg_type, pre, folder, anim, text, pos, sfx, emote_mod, cid, sfx_delay, button,
              evidence, flip_value, ding, color, showname, charid_pair, other_folder, other_emote,
              offset_pair, other_offset, other_flip, nonint_pre, sfx_looping, screenshake,
              frames_shake, frames_realization, frames_sfx, additive, effect_value) -> Dict[str, Any]:
    """Build an MS packet dict from the legacy positional slots."""
    paired_charid, paired_order = paired(charid_pair)
    return {
        "desk_modifier": desk_modifier(msg_type),
        "preanim": str(pre),
        "character": str(folder),
        "emote": str(anim),
        "message": str(text),
        "side": str(pos),
        "sfx_name": str(sfx),
        "emote_modifier": emote_modifier(emote_mod),
        "char_id": int(cid),
        "sfx_delay": int(sfx_delay or 0),
        "shout_modifier": "0" if button is None else str(button),
        "evidence_id": int(evidence or 0),
        "flip": flip(flip_value),
        "realization": bool(int(ding or 0)),
        "text_color": text_color(color),
        "showname": str(showname),
        "paired_charid": paired_charid,
        "paired_order": paired_order,
        "paired_name": str(other_folder),
        "paired_emote": str(other_emote),
        "offset": offset(offset_pair),
        "paired_offset": offset(other_offset),
        "paired_flip": flip(other_flip),
        "noninterrupting_preanim": bool(int(nonint_pre or 0)),
        "sfx_looping": bool(int(sfx_looping or 0)),
        "screenshake": bool(int(screenshake or 0)),
        "frames_shake": str(frames_shake or ""),
        "frames_realization": str(frames_realization or ""),
        "frames_sfx": str(frames_sfx or ""),
        "additive": bool(int(additive or 0)),
        "effect": effect(effect_value),
    }

