import asyncio
from typing import Callable, Optional

import aolib


class MockClient:
    """
    Minimal client object used by AOProtocol during the connection phase.

    It wraps the raw asyncio transport so tests can observe bytes written by
    the protocol via `send_command` and allows clean disconnection.
    """

    def __init__(self, transport):
        self.transport = transport
        # A tiny identifier string used only for logging in the protocol
        self.ipid = "test-ipid"
        # Optional references the real server might add; kept for parity
        self.server = None
        self.area = None
        self.is_checked = False
        self.hdid = ""
        self.version = ""
        self.software = ""
        self.is_mod = False
        self.has_multilayer_audio = False
        self.evi_list = []
        self.ao = aolib.client(aolib.SessionConfig(send=self._write_wire))

    def _write_wire(self, wire: str) -> None:
        self.transport.write(wire.encode("utf-8"))

    def send_packet(self, header: str, packet: dict, extras=None) -> None:
        """Encode one typed packet the way the real Client does (legacy Fanta shape)."""
        from server.network import packets

        packet = dict(packet)
        if header == "RT":
            self._write_wire(packets.rt_fanta(packet))
            return
        meta = {"is_from_server": packet.get("is_from_server", False)}
        for key in ("channel_raw", "legacy_args"):
            if key in packet:
                meta[key] = packet.pop(key)
        if header in packets.CUSTOM_HEADERS:
            self.ao.send_custom(header, packet)
            return
        wire = aolib.wire.encode(aolib.wire.s2c_schemas[header], packet, "fanta")
        self._write_wire(packets.legacy_fanta(header, {**packet, **meta}, wire))

    # AOProtocol may call disconnect when timeouts happen
    def disconnect(self) -> None:
        try:
            self.transport.close()
        except Exception:
            pass


class MockClientManager:
    """Minimal client manager stub used by AOProtocol.

    Only the pre-auth limit is enforced; here we simply allow all connections.
    """

    def new_client_preauth(self, client: "MockClient") -> bool:  # noqa: ARG002
        return True

    def check_connection_rate(self, ipid) -> bool:  # noqa: ARG002
        """Allow all connections regardless of recent connect frequency."""
        return False


class MockServer:
    """Tiny server façade exposing only what AOProtocol touches in tests.

    Attributes
    - config: dict with at least `timeout` key
    - client_manager: object exposing `new_client_preauth`
    """

    def __init__(self, timeout: float = 1.0, client_factory: Optional[Callable] = None):
        self.config = {"timeout": timeout}
        self.client_manager = MockClientManager()
        self._client_factory = client_factory or (lambda transport: MockClient(transport))

    def new_client(self, transport):
        return self._client_factory(transport)

    def remove_client(self, client):  # noqa: ARG002
        # Not needed for initial handshake tests
        pass


def make_protocol_factory(server) -> Callable[[], object]:
    """Return a factory suitable for `loop.create_server`.

    Example usage:
        loop.create_server(make_protocol_factory(server), host, port)
    """
    from server.network.aoprotocol import AOProtocol

    return lambda: AOProtocol(server)
