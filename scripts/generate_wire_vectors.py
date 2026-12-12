"""Regenerate tests/conformance/vectors.json (golden Fanta + JSON wire).

Run from the repo root: ``python scripts/generate_wire_vectors.py``.
Only regenerate for an intentional protocol change; the tests pin the bytes.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import aolib
from aolib.custom import decode_custom
from aolib.wire import c2s_schemas, decode as wire_decode, s2c_schemas
from wire_vectors import CUSTOM_VECTORS, VECTORS

from server.network import packets  # noqa: F401  registers KFO customs


def subset(expect, got):
    if isinstance(expect, dict):
        return isinstance(got, dict) and all(k in got and subset(v, got[k]) for k, v in expect.items())
    if isinstance(expect, list):
        return isinstance(got, list) and len(expect) == len(got) and all(subset(a, b) for a, b in zip(expect, got))
    return expect == got


def encode(header, direction, payload, mode):
    frames = []
    cfg = aolib.SessionConfig(send=frames.append)
    if direction == "custom":
        session = aolib.client(cfg)
        session.set_json_mode(mode == "json")
        session.send_custom(header, payload)
    else:
        factory = aolib.server if direction == "c2s" else aolib.client
        session = factory(cfg)
        session.set_json_mode(mode == "json")
        getattr(session.send, header)(payload)
    return frames[-1]


def decode(header, direction, wire):
    if direction == "custom":
        return decode_custom(header, wire)
    schemas = c2s_schemas if direction == "c2s" else s2c_schemas
    return wire_decode(schemas[header], wire)


def build(header, direction, vid, payload):
    fanta = encode(header, direction, payload, "fanta")
    js = encode(header, direction, payload, "json")
    expect = {"$header": header, **payload}
    for back, label in ((decode(header, direction, fanta), "fanta"),
                        (decode(header, direction, js), "json")):
        assert subset(expect, back), f"{vid} {label} roundtrip: {back} !~ {expect}"
    return {"id": vid, "direction": direction, "header": header,
            "packet": payload, "fanta": fanta, "json": js}


def main():
    rows = [build(header, direction, vid, payload) for header, direction, vid, payload in VECTORS]
    rows += [build(header, "custom", vid, payload) for header, vid, payload in CUSTOM_VECTORS]
    target = ROOT / "tests" / "conformance" / "vectors.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(rows)} vectors to {target}")


if __name__ == "__main__":
    main()
