# Custom packets: adding features without touching the AO spec

This page explains how to add your own packets and your own fields to the
KFO server **without forking or editing the AO wire spec**. You get a
supported extension path that is safe for every client on the server:
standard clients never see anything they cannot parse, and KFO clients get
the new feature.

The wire has two encodings, and they are **not equally forgiving**:

| | JSON envelope | FantaCode |
|---|---|---|
| Shape | `{"$header":"MS",…,"emote":"normal"}` — self-describing keys | `MS#0#…#%` — positional slots, `#`-separated |
| Unknown data | tolerated: unknown keys ride along or are ignored | not tolerated: an extra slot shifts every field after it |
| Escape rules | none | `#` `&` `%` `$` must be escaped |

**The one rule that keeps the wire intact:** never hand-roll a positional
FantaCode frame, and never rename a spec header. The aolib library owns
framing, escaping and header identity. Everything on this page goes through
aolib's custom-packet registry, so your extension cannot step on the spec.

The pieces all live in a few places:

- `server/network/packets.py` — the KFO packet registry (`CUSTOM_HEADERS`,
  the `_register()` helper) and the widened JSON schemas for KFO-only fields.
- `server/network/aoprotocol.py` — `_register_handlers()` connects incoming
  custom headers to command handlers, and `net_cmd_*` handlers read them.
- `server/client_manager.py` — `_send_packet()` routes every custom header
  through `self.ao.send_custom(...)` and merges `$extras` into spec packets.

**How to read the labels.** Every path below is tagged with its wire reach:

- **JSON-only (recommended)** — the packet exists only on the JSON wire.
  KFO peers see it; FantaCode peers never do, so the classic wire cannot be
  affected. This is the recommended path for new KFO features.
- **Fanta + JSON** — the packet exists on both wires. Use this only when
  the packet must also reach clients that only speak FantaCode.

---

## 1. Add fields to an existing packet (the quick path) — **JSON-only (recommended)**

If your data belongs on a packet that already exists, do **not** add a slot
to its FantaCode form — put it in `$extras`. It is JSON-only: KFO peers see
it, FantaCode peers never do, and the spec wire is untouched.

The triplex/video feature works exactly like this. The fields are declared
once in `packets.py`:

```python
MS_EXTRA_FIELDS = ("third_charid", "third_folder", "third_emote",
                   "third_offset", "third_flip", "video")
```

`client_manager.py::send_ms` merges them into the outbound MS packet before
encoding:

```python
merged = {**packets.MS_EXTRAS, **extras}
self._write_wire(
    aolib.wire.encode(packets.MS_TO_CLIENT, {**packet, "$extras": merged}, "json")
)
```

On the wire the extras are top-level keys next to the spec fields:

```json
{"$header":"MS","character":"Edgeworth","emote":"point","message":"…",
 "side":"pro","char_id":2,"third_charid":2,"third_folder":"Edgeworth",
 "third_emote":"point","third_offset":"10&-10","third_flip":"1","video":"vid.mp4"}
```

Notes:

- Extras are dropped on FantaCode automatically — the MS above still
  reaches standard clients as a normal spec MS.
- Extras are **not type-checked**. Validate them yourself in the receiver.

---

## 2. Register a custom packet (a brand-new header) — the worked example — **Fanta + JSON**

The **TT** packet (the typing indicator) is a real KFO packet that follows
this exact recipe end to end. You can copy it for any new header.

### Step 1 — register the header with a schema

In `server/network/packets.py`, add the header to `CUSTOM_HEADERS` and give
it a JSON Schema in the same format the spec uses. The `_register()` helper
does the wrapping:

```python
_register("TT",
    {"state":     {"type": "integer"},
     "char_name": {"type": "string"},
     "emote":     {"type": "string"}},
    ("state", "char_name", "emote"))
```

That one call is the whole definition:

- **JSON wire form** — named fields, validated against the schema, written
  in schema order.
- **FantaCode wire form** — derived from the schema by aolib's walker
  rules (positional slots, escaping handled for you).

The registered header is rejected if it collides with a spec header, so you
can never accidentally redefine `MS` or `PN`.

### Step 2 — receive it

In `server/network/aoprotocol.py` the dispatcher already routes any
`CUSTOM_HEADERS` entry to your handler (see `_register_handlers()`). Add the
handler next to the others:

```python
def net_cmd_tt(self, packet):
    state = int(packet["state"])
    char_name = str(packet.get("char_name") or "")
    emote = str(packet.get("emote") or "")
    if state in (0, 1):
        for c in self.client.area.clients:
            if c.id != self.client.id:
                c.send_packet("TT", {"state": state,
                                     "char_name": char_name,
                                     "emote": emote})

# in the dispatcher dict:
    "TT": net_cmd_tt,
```

The `packet` argument is a plain dict of the schema fields, already decoded
and validated — no escaping or slot counting on your side.

### Step 3 — send it

Anywhere in the server, `Client.send_packet()` routes custom headers through
aolib automatically (`client_manager.py::_send_packet` checks
`packets.CUSTOM_HEADERS` and calls `self.ao.send_custom(header, packet)`):

```python
c.send_packet("TT", {"state": 1, "char_name": "Phoenix", "emote": "normal"})
```

Both wire forms come out of that one call:

```
TT#1#Phoenix#normal#%
```

```json
{"$header":"TT","state":1,"char_name":"Phoenix","emote":"normal"}
```

### A packet with an unusual FantaCode shape

Most packets work with a plain schema. When a header needs a FantaCode form
the walker rules cannot express, `packets.py` shows how to override it — see
`_cu_encode` / `_cu_decode` and `_sd_encode` / `_sd_decode`, which pass
`aolib.FantaForm(encode=…, decode=…)` to the registration. Keep this as the
exception, not the rule: positional wire is the part that is easy to break.

---

## 3. From scratch: build a brand-new packet in five minutes — **Fanta + JSON**

The TT example above is real; here is the same recipe applied to a packet
that does not exist yet, so you can watch every step. The goal: a **MOOD**
packet that tells the other players in the area what mood you are in.

**Step 1 — the schema.** Add the header to `CUSTOM_HEADERS` in
`server/network/packets.py` and register it:

```python
_register("MOOD",
    {"mood":  {"type": "string"},
     "until": {"type": "integer", "default": 0}},
    ("mood",))
```

That is the entire wire definition: JSON fields `mood` (required) and
`until` (defaults to `0` when omitted), plus the FantaCode form
`MOOD#<mood>#<until>#%` derived by the walker.

**Step 2 — receive it.** Add a handler next to `net_cmd_tt` in
`server/network/aoprotocol.py` and one line in the dispatcher dict:

```python
def net_cmd_mood(self, packet):
    mood = str(packet.get("mood") or "")
    until = int(packet.get("until") or 0)
    for c in self.client.area.clients:
        c.send_packet("MOOD", {"mood": mood, "until": until})

# in the dispatcher dict:
    "MOOD": net_cmd_mood,
```

**Step 3 — send it.** From a command, one call:

```python
client.send_packet("MOOD", {"mood": "happy", "until": 60})
```

**Step 4 — what goes on the wire.** Both forms, from the same call:

```
MOOD#happy#60#%
```

```json
{"$header":"MOOD","mood":"happy","until":60}
```

**Step 5 — done.** No changes to aolib, no changes to the spec, and
standard FantaCode clients receive `MOOD#happy#60#%` exactly like KFO
clients receive the JSON. Add a test and you are finished.

Want the packet to be **JSON-only** instead (never reach FantaCode peers)?
That is the CHEER example in the next section.

---

## 4. JSON-only packets — **JSON-only (recommended)**

When the packet should only ever exist on the JSON wire, register it with
**no schema at all**. Here is the full recipe for a **CHEER** packet —
a purely JSON-only custom packet with a field.

**Step 1 — register it (no schema):**

```python
aolib.register_packet("CHEER", PacketOptions())   # no schema: JSON-only
```

That one line is the whole definition. No FantaCode form exists, so this
packet can never corrupt a positional frame on the classic wire.

**Step 2 — receive it.** The dispatcher and handler work exactly like any
other custom packet (see the TT example):

```python
def net_cmd_cheer(self, packet):
    count = int(packet.get("count") or 0)
    # ...applaud with `count` claps...

# in the dispatcher dict:
    "CHEER": net_cmd_cheer,
```

**Step 3 — send it.** Gate on the peer's wire mode, because a FantaCode
session cannot carry a JSON-only packet — aolib raises if you try:

```python
if client.ao.json_mode:
    client.send_packet("CHEER", {"count": 3})
```

**Step 4 — what goes on the wire.** JSON only:

```json
{"$header":"CHEER","count":3}
```

FantaCode peers never see the packet at all. The fields are **not
validated** (there is no schema), so check them yourself in the receiver.

> Note: `_register("ackMS", {})` passes an *empty schema*, which is
> different: an empty schema still derives a FantaCode form (`ackMS#%`).
> Use that when a packet may also appear on the Fanta wire, even with no
> fields.

---

## 5. Widen a spec packet's JSON form for KFO-only fields — **JSON-only (recommended)**

Some KFO features extend a spec packet itself (not a new header). In those
cases the JSON form is widened while **FantaCode stays stock**, so standard
clients keep receiving exactly the spec fields:

- `PU_TO_CLIENT` (`_widen_pu` in `packets.py`) accepts KFO update types
  `4`–`7`; the FantaCode path maps them down with `pu_fanta()` and skips
  the packet entirely for a Fanta peer when no spec form exists.
- `SC_TO_CLIENT` (`_sc_names`) accepts name-only character rows on JSON;
  FantaCode keeps the stock `SC` shape.
- `MS_TO_CLIENT` (`_widen_ms`) accepts KFO custom positions, unbound
  colours (`text_color`) and inline custom objections (`shout_modifier`) on
  JSON, while FantaCode uses the spec's enum values.

The pattern is always the same: **widen JSON, keep Fanta spec, map down or
skip for Fanta peers.**

---

## Which path should I pick?

| What you are adding | Path | Wire reach | When to use |
|---|---|---|---|
| Fields on an existing packet | `$extras` | JSON-only | Recommended default |
| A brand-new header, KFO peers only | Register with **no schema** | JSON-only | Recommended default |
| KFO fields on a spec packet | Widened JSON schema | JSON-only (Fanta stays stock) | Recommended |
| A brand-new header everyone must see | Register with **a schema** | Fanta + JSON | Only when Fanta-only peers must receive it |

---

## Checklist

- [ ] New header added to `CUSTOM_HEADERS` and registered in `packets.py`
      (never a spec header).
- [ ] New fields on an existing packet go into `$extras`, not a new Fanta slot.
- [ ] KFO-only behaviour is gated on the peer's wire mode (Fanta peers get
      the spec subset, or nothing).
- [ ] FantaCode forms, if any, are produced by the library (schema walker or
      a reviewed `FantaForm`), never by string concatenation.
- [ ] Tests pass: `python -m pytest`.
- [ ] Conformance vectors (`tests/conformance/vectors.json`) are regenerated
      **only** for an intentional protocol change:
      `python scripts/generate_wire_vectors.py`.

The C++ counterpart of this page lives in the
[KFO-Client](https://github.com/Killing-Fever-Online/KFO-Client) repository
as `CUSTOM_PACKETS.md` — the same mental model, in C++.

can never accidentally redefine `MS` or `PN`.
