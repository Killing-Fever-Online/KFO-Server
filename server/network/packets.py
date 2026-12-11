"""KFO-only packets outside the aolib spec (second-class packets).

Registered once at import; aolib derives both wire forms from each schema.
"""

from __future__ import annotations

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
