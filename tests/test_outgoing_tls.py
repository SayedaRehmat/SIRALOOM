"""A hospital with its own certificate authority: its servers are refused until the authority is given, then trusted."""
import ssl
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from backend.app.config import settings
from backend.app.infrastructure.outgoing_tls import certificate_problem
from backend.app.integration.service import send_https, send_mllp


def _certificate(name, issuer=None, issuer_key=None):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.now(UTC)
    made = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer or subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=issuer is None, path_length=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key((issuer_key or key).public_key()), critical=False)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=issuer is None, crl_sign=issuer is None, content_commitment=False, key_encipherment=False,
                                         data_encipherment=False, key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
            .sign(issuer_key or key, hashes.SHA256()))
    return key, made


@pytest.fixture
def hospital(tmp_path):
    ca_key, ca = _certificate("hospital-ca")
    key, certificate = _certificate("localhost", ca.subject, ca_key)
    (tmp_path / "ca.pem").write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    (tmp_path / "s.pem").write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    (tmp_path / "s.key").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"MSA|AA|1")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / "s.pem", tmp_path / "s.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"https://localhost:{server.server_port}/", tmp_path / "ca.pem"
    server.shutdown()


def test_the_hospitals_own_authority(hospital, monkeypatch):
    url, authority = hospital
    monkeypatch.setattr(settings, "trusted_ca_file", str(authority.parent / "missing.pem"))
    with pytest.raises(OSError) as refused:
        send_https(url, "MSH", "text/plain")
    assert "trusted-ca.pem" in certificate_problem(refused.value)
    with pytest.raises(OSError) as refused:   # the direct line raises the error itself
        send_mllp("localhost", int(url.rstrip("/").rpartition(":")[2]), "MSH", True)
    assert "trusted-ca.pem" in certificate_problem(refused.value)
    monkeypatch.setattr(settings, "trusted_ca_file", str(authority))
    assert send_https(url, "MSH", "text/plain") == (200, "MSA|AA|1")
