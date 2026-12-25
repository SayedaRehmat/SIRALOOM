"""Direct line for HL7 v2 orders: MLLP over TCP, optionally with TLS.

Most laboratory systems send HL7 v2 this way; with this listener no interface engine is needed. MLLP carries no
password, so the installation names who may connect (``LIMS_MLLP_ALLOWED_SOURCES``) and the integration key whose
laboratory the orders belong to (``LIMS_MLLP_KEY``). A key revoked in Settings is refused at the next message.

Every message is answered with the same acknowledgement as ``POST /integration/hl7v2``. If SIRALOOM cannot store a
message (the database is away), the connection is closed without an answer: the sender then keeps the message and
sends it again, and a message that was stored after all is recognized by its control ID.

    python -m backend.app.integration.mllp_listener
"""
from __future__ import annotations

import ipaddress
import logging
import signal
import socket
import socketserver
import ssl
import sys
import threading
from uuid import uuid4

from backend.app.config import settings
from backend.app.integration import hl7v2

log = logging.getLogger("siraloom.mllp")
START, END = b"\x0b", b"\x1c"
MAX_MESSAGE_BYTES = 5_000_000
MAX_CONNECTIONS = 50
HANDSHAKE_SECONDS = 10


class ConfigurationError(ValueError):
    """The listener cannot start with these settings."""


def allowed_networks(value: str) -> list:
    parts = [p.strip() for p in str(value or "").split(",") if p.strip()]
    if not parts:
        raise ConfigurationError("LIMS_MLLP_ALLOWED_SOURCES is empty: enter the address of the LIMS or interface engine")
    try:
        return [ipaddress.ip_network(p, strict=False) for p in parts]
    except ValueError as exc:
        raise ConfigurationError(f"LIMS_MLLP_ALLOWED_SOURCES: {exc}") from exc


def is_allowed(address: str, networks: list) -> bool:
    source = ipaddress.ip_address(address.split("%")[0])
    source = getattr(source, "ipv4_mapped", None) or source
    return any(source in network for network in networks)


def messages(receive):
    """The messages of one connection, one after another. ``receive`` returns bytes, or b"" at the end."""
    buffer = b""
    while True:
        end = buffer.find(END)
        if end < 0:
            if len(buffer) > MAX_MESSAGE_BYTES:
                raise hl7v2.HL7ParseError("HL7 message is too large")
            chunk = receive()
            if not chunk:
                if buffer.strip(b"\r\n " + START):
                    log.warning("Connection ended in the middle of a message; it was not accepted")
                return
            buffer += chunk
            continue
        frame, buffer = buffer[:end], buffer[end + 1:].lstrip(b"\r\n")
        begin = frame.rfind(START)   # a sender that broke off starts again with a new begin mark
        frame = frame[begin + 1:]
        if frame.strip():
            yield frame


def answer(data: bytes) -> bytes:
    """Store one message and return its acknowledgement. Database errors are left to the caller."""
    from backend.app.infrastructure.db.session import SessionLocal
    from backend.app.integration import service

    with SessionLocal() as db:
        try:
            credential = service.authenticate(db, settings.lims_mllp_key.strip())
        except service.IntegrationAuthError as exc:
            log.error("LIMS_MLLP_KEY is not accepted: %s", exc)
            return hl7v2.acknowledgement(None, code="AR", control_id=f"SL{uuid4().hex[:16].upper()}",
                                         text="SIRALOOM does not accept orders on this line: its integration key is not valid").encode()
        reply, code = service.receive_hl7_bytes(db, credential=credential, data=data)
        log.info("Message answered %s", code)
        return reply


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        connection = self.request
        connection.settimeout(HANDSHAKE_SECONDS)
        try:
            if self.server.tls is not None:
                connection = self.server.tls.wrap_socket(connection, server_side=True)
            connection.settimeout(None)   # a LIMS keeps its line open for days; TCP keep-alive finds a dead one
            for message in messages(lambda: connection.recv(65536)):
                connection.sendall(START + answer(message) + END + b"\r")
        except hl7v2.HL7ParseError as exc:
            log.warning("Connection closed: %s", exc)
        except (OSError, ssl.SSLError) as exc:
            log.warning("Connection with %s ended: %s", self.client_address[0], exc)
        except Exception:
            # Never the message itself in the log: it holds patient data.
            log.error("A message could not be stored; closed without an answer so that the sender repeats it (%s)",
                      sys.exc_info()[0].__name__)
        finally:
            if connection is not self.request:
                connection.close()


class Listener(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 50

    def __init__(self, address, *, networks, tls=None):
        self.networks, self.tls = networks, tls
        self.quiet: set[str] = set()   # each refused address is logged once
        self._places = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__(address, _Handler)

    def verify_request(self, request, client_address):
        if is_allowed(client_address[0], self.networks):
            request.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            for option, value in (("TCP_KEEPIDLE", 60), ("TCP_KEEPINTVL", 30), ("TCP_KEEPCNT", 4)):
                if hasattr(socket, option):
                    request.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), value)
            return True
        if client_address[0] not in self.quiet:
            self.quiet.add(client_address[0])
            log.warning("Refused a connection from %s: not in LIMS_MLLP_ALLOWED_SOURCES", client_address[0])
        return False

    def process_request(self, request, client_address):
        if not self._places.acquire(blocking=False):
            log.warning("Refused a connection from %s: %s are open already", client_address[0], MAX_CONNECTIONS)
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._places.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._places.release()


def tls_context():
    if not settings.lims_mllp_tls_cert and not settings.lims_mllp_tls_client_ca:
        return None
    if not settings.lims_mllp_tls_cert or not settings.lims_mllp_tls_key:
        raise ConfigurationError("TLS needs both LIMS_MLLP_TLS_CERT and LIMS_MLLP_TLS_KEY")
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    try:
        context.load_cert_chain(settings.lims_mllp_tls_cert, settings.lims_mllp_tls_key)
        if settings.lims_mllp_tls_client_ca:
            context.load_verify_locations(settings.lims_mllp_tls_client_ca)
            context.verify_mode = ssl.CERT_REQUIRED
    except (OSError, ssl.SSLError) as exc:
        raise ConfigurationError(f"The TLS certificate files cannot be read: {exc}") from exc
    return context


def build(host: str = "0.0.0.0", port: int | None = None) -> Listener:
    if not settings.lims_mllp_key.strip().startswith("slk_"):
        raise ConfigurationError("LIMS_MLLP_KEY is missing: create an integration key in Settings and enter it")
    if port is None:
        if not settings.lims_mllp_port.strip().isdigit():
            raise ConfigurationError("LIMS_MLLP_PORT must be a number, for example 2575")
        port = int(settings.lims_mllp_port)
    return Listener((host, port),
                    networks=allowed_networks(settings.lims_mllp_allowed_sources), tls=tls_context())


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not settings.lims_mllp_port.strip():
        log.error("LIMS_MLLP_PORT is not set: the direct line is switched off")
        return 1
    try:
        server = build()
    except ConfigurationError as exc:
        log.error("%s", exc)
        return 1
    except OSError as exc:
        log.error("Port %s cannot be opened: %s", settings.lims_mllp_port, exc.strerror or exc)
        return 1
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown).start())
    log.info("Waiting for orders on port %s (%s)", settings.lims_mllp_port, "TLS" if server.tls else "no encryption")
    with server:
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
