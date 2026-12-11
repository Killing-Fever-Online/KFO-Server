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


LEGACY_RT_ARGS = {
    "witness_testimony": ("testimony1",),
    "cross_examination": ("testimony2",),
    "not_guilty": ("judgeruling",),
    "guilty": ("judgeruling", "1"),
    "end_animation": ("testimony1", "1"),
}


def rt_fanta(packet: Dict[str, Any]) -> str:
    """Build KFO's legacy RT frame: relayed args keep their original arity."""
    args = packet.get("legacy_args")
    if not args:
        animation = str(packet.get("animation", ""))
        args = LEGACY_RT_ARGS.get(animation, (str(packet.get("name", "")),))
    return "RT#" + "#".join(aolib.escape_fanta(str(arg)) for arg in args) + "#%"


def legacy_fanta(header: str, meta: Dict[str, Any], wire: str) -> str:
    """Reshape aolib's canonical Fanta frame into KFO's legacy slot layout.

    Only trailing/default slots differ; payload bytes stay aolib-encoded, so
    old clients receive exactly the frames master emitted.
    """
    if wire.startswith("{"):
        return wire
    if header == "RT":
        return rt_fanta(meta)
    args = wire[:-2].split("#")[1:]
    if header == "PN":
        # Legacy PN had no server-description slot.
        if len(args) == 3 and args[2] == "":
            args = args[:2]
    elif header == "CT":
        # Legacy client CT had no is-from-server slot.
        if not meta.get("is_from_server") and len(args) == 3 and args[2] in ("0", ""):
            args = args[:2]
    elif header == "MS":
        # Legacy KFO sent an empty effect slot, not the canonical "||".
        if len(args) > 29 and args[29] == "||":
            args[29] = ""
    elif header == "MC":
        # Legacy MC preserved the raw channel (0 music, 1 ambience, 3 sfx).
        raw = meta.get("channel_raw")
        if raw is not None and len(args) > 4:
            args[4] = str(raw)
    return header + "#" + "#".join(args) + "#%"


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
    """KFO text colours are unbound (theme-defined since 2.8): keep raw indices."""
    if isinstance(value, bool):
        value = int(value)
    if isinstance(value, int):
        return str(value)
    text = str(value).strip()
    if text in TEXT_COLORS:
        return str(TEXT_COLORS.index(text))
    if text.lstrip("-").isdigit():
        return text
    return "0"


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


def enum_position(names: tuple, value: Any, default: int = 0) -> int:
    """Map a decoded enum name (or a raw legacy int) onto its wire index."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    text = "" if value is None else str(value).strip()
    if text in names:
        return names.index(text)
    if text.lstrip("-").isdigit():
        return int(text)
    return default


def legacy_button(value: Any) -> str:
    """Map a decoded shout modifier back onto KFO's legacy numeric slot."""
    text = "none" if value is None else str(value)
    text = {"none": "0", "hold_it": "1", "objection": "2", "take_that": "3"}.get(text, text)
    # KFO's legacy slot kept the wire escape; downstream code splits on "<and>".
    return text.replace("&", "<and>")


def offset_text(value: Any) -> str:
    """Render an Offset object (or legacy slot) as the ``x&y`` text KFO stores."""
    if isinstance(value, dict):
        return f"{value.get('x', 0)}&{value.get('y', 0)}"
    return str(value) if value not in (None, "") else "0&0"


def effect_text(value: Any) -> str:
    """Render an effect object (or legacy slot) as ``name|folder|sound``."""
    if isinstance(value, dict):
        return f"{value.get('name', '')}|{value.get('folder', '')}|{value.get('sound', '')}"
    return str(value or "")


def ms_int(value: Any, default: int = -1) -> int:
    """Coerce an MS extension slot (which arrives as a string) to int."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _widen_ms(schema: Dict[str, Any], inbound: bool = False) -> Dict[str, Any]:
    schema = copy.deepcopy(schema)
    props = schema["properties"]
    props["side"] = {"type": "string", "description": "Position name; KFO allows custom positions."}
    props["shout_modifier"] = {"type": "string", "description": "Shout selector; KFO allows custom objections."}
    # Colours are unbound: the client theme decides. KFO passes raw indices.
    props["text_color"] = {"type": "string", "description": "Colour index; theme-defined, unbounded."}
    return schema


MS_TO_CLIENT = _widen_ms(aolib.wire.s2c_schemas["MS"])
MS_TO_SERVER = _widen_ms(aolib.wire.c2s_schemas["MS"], inbound=True)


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


def music_effects(value: Any) -> Dict[str, bool]:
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
            "effects": music_effects(arg(5, 0)),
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


def positions(value: Any) -> List[str]:
    """Split KFO's ``pos1*pos2`` position-lock slot."""
    if isinstance(value, (list, tuple)):
        return [str(pos) for pos in value]
    text = str(value or "")
    return text.split("*") if text else []


def text_list(values: Any) -> List[str]:
    if isinstance(values, (list, tuple, set)):
        return [str(value) for value in values]
    return [str(values)]


def music_list(names: Any) -> List[Dict[str, str]]:
    return [{"name": str(name)} for name in names]


def char_data(names: Any) -> List[Dict[str, str]]:
    return [{"name": str(name)} for name in names]


def chars_check(values: Any) -> List[str]:
    return ["taken" if _int(value) != 0 else "free" for value in values]


def evidence_list(entries: Any) -> List[Dict[str, str]]:
    evidence = []
    for entry in entries:
        parts = list(entry) if isinstance(entry, (tuple, list)) else [str(entry)]
        parts += [""] * (3 - len(parts))
        evidence.append({"name": str(parts[0]), "description": str(parts[1]), "image": str(parts[2])})
    return evidence


def jd_state(value: Any) -> str:
    return {"-1": "by_position", "0": "hidden", "1": "shown"}.get(str(value), "by_position")


def st_reload(value: Any) -> bool:
    return str(value).strip() in ("1", "true")


def arup(values: list) -> Dict[str, Any]:
    """Build a typed ARUP packet from ``[kind, *data]``."""
    kind = _int(values[0])
    data = [int(value) for value in values[1:]] if kind == 0 else [str(value) for value in values[1:]]
    return {
        "update_type": AREA_UPDATE_TYPES[kind] if 0 <= kind < 4 else "status",
        "update_data": data,
    }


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

