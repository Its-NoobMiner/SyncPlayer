import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import io
import ipaddress
import json
import logging
import socket
import ssl

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed, InvalidStatus, InvalidProxyStatus
import syncplayer.connection as connection
from syncplayer.connection import open_connection, join_room, validate_url, RoomRejected
from syncplayer.diagnostics import Redactor, Trace
from syncplayer.server import SyncServer

@pytest.fixture
def capture():
    output = io.StringIO()
    logger = logging.Logger("private-test", level=logging.INFO)
    logger.addHandler(logging.StreamHandler(output))
    return Trace(logger=logger, redactor=Redactor()), output

@asynccontextmanager
async def room_server(**kwargs):
    coordinator = SyncServer()
    async with serve(coordinator.handler, "127.0.0.1", 0, **kwargs) as listener:
        port = listener.sockets[0].getsockname()[1]
        yield coordinator, port

async def test_actual_room_protocol_and_no_sensitive_frames(capture):
    trace, output = capture
    async with room_server() as (server, port):
        async with open_connection(f"ws://127.0.0.1:{port}", "direct", trace) as (ws, runtime, proxy):
            response = await join_room(ws, trace, "PRIVATE-DISPLAY-NAME", "", True)
            code, member_id = response["room"], response["id"]
            assert code in server.rooms and runtime["websockets"] == "15.0.1"
            assert not proxy["selected"]
    log = output.getvalue()
    assert all(secret not in log for secret in (code, member_id, "PRIVATE-DISPLAY-NAME"))
    for marker in ("dns_ok", "tcp_ok", "handshake_ok", "join_request_sent", "join_response_received", '"close_code": 1000'):
        assert marker in log

async def test_direct_ignores_proxy_environment(monkeypatch, capture):
    trace, output = capture
    monkeypatch.setenv("HTTPS_PROXY", "http://private-user:private-password@127.0.0.1:1")
    monkeypatch.setenv("ALL_PROXY", "socks5://private-user:private-password@127.0.0.1:1")
    async with room_server() as (_, port):
        async with open_connection(f"ws://127.0.0.1:{port}", "direct", trace) as (ws, _, proxy):
            await join_room(ws, trace, "tester", "", True)
            assert not proxy["selected"] and proxy["environment_present"]["HTTPS_PROXY"]
    assert "private-password" not in output.getvalue()
    assert "private-user" not in output.getvalue()

async def test_dns_failure_has_real_traceback_and_phase(monkeypatch, capture):
    trace, output = capture
    async def fail_dns(host, port, **kwargs):
        assert (host, port) == ("sync.sculkmc.ir", 443)
        raise socket.gaierror(11001, "getaddrinfo failed")
    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", fail_dns)
    with pytest.raises(socket.gaierror) as caught:
        async with open_connection("wss://sync.sculkmc.ir", "direct", trace): pass
    failure = trace.failure(caught.value)
    assert failure["stage"] == "dns" and failure["errno"] == 11001
    assert "Traceback (most recent call last)" in output.getvalue()
    assert "tcp_ok" not in output.getvalue()

async def test_tcp_refused_is_not_reported_as_tls(capture):
    trace, _ = capture
    sock = socket.socket(); sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]; sock.close()
    with pytest.raises(OSError) as caught:
        async with open_connection(f"ws://127.0.0.1:{port}", "direct", trace): pass
    assert trace.failure(caught.value)["stage"] == "tcp"

@pytest.fixture
def tls_material(tmp_path):
    # Ephemeral, test-only key; never logged, packaged, or added to the trust store.
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(days=1))
            .not_valid_after(now+timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    cert_path, key_path = tmp_path / "test-cert.pem", tmp_path / "test-key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    return context, cert_path

async def test_untrusted_tls_certificate_is_rejected(tls_material, capture):
    trace, output = capture
    context, _ = tls_material
    async with room_server(ssl=context) as (_, port):
        with pytest.raises(ssl.SSLCertVerificationError) as caught:
            async with open_connection(f"wss://127.0.0.1:{port}", "direct", trace): pass
        assert trace.failure(caught.value)["stage"] == "tls"
    assert "tcp_ok" in output.getvalue() and "handshake_ok" not in output.getvalue()
    assert "PRIVATE KEY" not in output.getvalue()

async def test_trusted_tls_keeps_hostname_verification_and_disables_keylogging(tls_material, monkeypatch, tmp_path, capture):
    trace, output = capture
    context, cert_path = tls_material
    real_factory = ssl.create_default_context
    created = []
    def trusted_context():
        client = real_factory(cafile=str(cert_path))
        created.append(client)
        return client
    monkeypatch.setenv("SSLKEYLOGFILE", str(tmp_path / "keys.log"))
    monkeypatch.setattr(connection.ssl, "create_default_context", trusted_context)
    async with room_server(ssl=context) as (_, port):
        async with open_connection(f"wss://127.0.0.1:{port}", "direct", trace) as (ws, _, _):
            await join_room(ws, trace, "tester", "", True)
    assert all(c.check_hostname and c.verify_mode == ssl.CERT_REQUIRED and c.keylog_filename is None for c in created)
    assert "tls_ok" in output.getvalue()
    if (tmp_path / "keys.log").exists():
        assert "TRAFFIC_SECRET" not in (tmp_path / "keys.log").read_text()

async def test_tls_hostname_mismatch_is_rejected(tls_material, monkeypatch, capture):
    trace, _ = capture
    context, cert_path = tls_material
    real_factory = ssl.create_default_context
    monkeypatch.setattr(connection.ssl, "create_default_context", lambda: real_factory(cafile=str(cert_path)))
    original = connection.tcp_socket
    async with room_server(ssl=context) as (_, port):
        async def connect_local(host, ignored_port, trace, timeout):
            return await original("127.0.0.1", port, trace, timeout)
        monkeypatch.setattr(connection, "tcp_socket", connect_local)
        with pytest.raises(ssl.SSLCertVerificationError) as caught:
            async with open_connection("wss://wrong-host.invalid", "direct", trace): pass
        assert trace.failure(caught.value)["stage"] == "tls"

async def test_http_rejection_is_handshake_stage(capture):
    trace, _ = capture
    async def http_server(reader, writer):
        try:
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
        finally: writer.close(); await writer.wait_closed()
    async with await asyncio.start_server(http_server, "127.0.0.1", 0) as listener:
        port = listener.sockets[0].getsockname()[1]
        with pytest.raises(InvalidStatus) as caught:
            async with open_connection(f"ws://127.0.0.1:{port}", "direct", trace): pass
    failure = trace.failure(caught.value)
    assert failure["stage"] == "handshake" and failure["http_status"] == 403

async def test_handshake_timeout_uses_last_confirmed_stage(capture):
    trace, _ = capture
    async def blackhole(reader, writer):
        try: await reader.read()
        finally: writer.close(); await writer.wait_closed()
    async with await asyncio.start_server(blackhole, "127.0.0.1", 0) as listener:
        port = listener.sockets[0].getsockname()[1]
        with pytest.raises(TimeoutError) as caught:
            async with open_connection(f"ws://127.0.0.1:{port}", "direct", trace, timeout=.2): pass
    assert trace.failure(caught.value)["stage"] == "handshake"

async def test_join_timeout_is_distinct_from_handshake(capture):
    trace, output = capture
    async def silent(ws):
        await ws.recv(); await ws.wait_closed()
    async with serve(silent, "127.0.0.1", 0) as listener:
        port = listener.sockets[0].getsockname()[1]
        async with open_connection(f"ws://127.0.0.1:{port}", "direct", trace) as (ws, _, _):
            with pytest.raises(TimeoutError) as caught: await join_room(ws, trace, "tester", "", True, timeout=.05)
            assert trace.failure(caught.value)["stage"] == "join_response"
    assert "handshake_ok" in output.getvalue()

async def test_room_rejection_does_not_leak_code_or_credentials(capture):
    trace, output = capture
    code = "PRIVATECODE123"
    async def reject(ws):
        await ws.recv()
        await ws.send(json.dumps(dict(v=1,type="error",message="room="+code+" password=never-log-this")))
    async with serve(reject, "127.0.0.1", 0) as listener:
        port = listener.sockets[0].getsockname()[1]
        async with open_connection(f"ws://127.0.0.1:{port}", "direct", trace) as (ws, _, _):
            with pytest.raises(RoomRejected) as caught: await join_room(ws, trace, "tester", code, False)
            assert trace.failure(caught.value)["stage"] == "join_response"
    assert code not in output.getvalue() and "never-log-this" not in output.getvalue()

async def test_close_code_and_sanitized_reason(capture):
    trace, output = capture
    async def close(ws):
        await ws.recv(); await ws.close(code=4403, reason="room=PRIVATECODE123 token=private-token")
    async with serve(close, "127.0.0.1", 0) as listener:
        port = listener.sockets[0].getsockname()[1]
        async with open_connection(f"ws://127.0.0.1:{port}", "direct", trace) as (ws, _, _):
            with pytest.raises(ConnectionClosed) as caught: await join_room(ws, trace, "tester", "PRIVATECODE123", False)
            trace.closed(ws, caught.value)
            trace.failure(caught.value)
    assert '"rcvd_code": 4403' in output.getvalue()
    assert '"close_reason"' in output.getvalue()
    assert "PRIVATECODE123" not in output.getvalue() and "private-token" not in output.getvalue()

async def test_system_http_proxy_reports_proxy_failure(monkeypatch, capture):
    trace, output = capture
    async def reject_proxy(reader, writer):
        try:
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
        finally: writer.close(); await writer.wait_closed()
    async with await asyncio.start_server(reject_proxy, "127.0.0.1", 0) as proxy:
        port = proxy.sockets[0].getsockname()[1]
        monkeypatch.setattr(connection, "get_proxy", lambda _: f"http://private-user:private-pass@127.0.0.1:{port}")
        with pytest.raises(InvalidProxyStatus) as caught:
            async with open_connection("wss://example.invalid", "system", trace): pass
        assert trace.failure(caught.value)["stage"] == "proxy"
    assert "private-user" not in output.getvalue() and "private-pass" not in output.getvalue()

def test_redaction_preserves_json_and_does_not_capture_locals(capture):
    trace, output = capture
    secret = 'person"with-quotes'
    trace.redactor.remember(secret, "ROOMSECRET")
    trace.event("connection_closed", close_code=1008, close_reason=f'room=ROOMSECRET token=token-secret name="{secret}"')
    record = json.loads(output.getvalue().splitlines()[0])
    assert record["close_code"] == 1008
    assert all(v not in output.getvalue() for v in (secret, "ROOMSECRET", "token-secret"))
    try:
        never_capture_this_local = "LOCAL-SECRET-UNREGISTERED"
        raise ValueError("controlled error")
    except ValueError as exc: trace.failure(exc)
    assert never_capture_this_local not in output.getvalue()

@pytest.mark.parametrize("character", ["\u200b", "\u200e", "\u200f", "\ufeff", "\u202e", "\r", "\n", "\t"])
def test_hidden_or_control_characters_are_rejected(character):
    with pytest.raises(ValueError): validate_url("wss://sync.example.com"+character)

def test_edge_spaces_and_case_are_normalized():
    assert validate_url("  WSS://SYNC.EXAMPLE.COM  ") == "wss://sync.example.com"
    with pytest.raises(ValueError): validate_url("wss://bad\u00a0host")

def test_api_check_is_explicit(monkeypatch, capture):
    trace, _ = capture
    monkeypatch.setattr(connection, "connect", lambda uri: None)
    with pytest.raises(RuntimeError) as caught: connection.runtime_info(trace)
    assert trace.failure(caught.value)["stage"] == "api"

@pytest.mark.parametrize("mode", ["direct", "system"])
async def test_missing_tls_runtime_resource_is_reported_before_handshake(mode, monkeypatch, capture):
    trace, output = capture
    def missing_context(): raise FileNotFoundError(2, "Missing TLS runtime resource")
    monkeypatch.setattr(connection.ssl, "create_default_context", missing_context)
    if mode == "system": monkeypatch.setattr(connection, "get_proxy", lambda _: "http://127.0.0.1:1")
    async with room_server() as (_, port):
        with pytest.raises(FileNotFoundError) as caught:
            async with open_connection(f"wss://127.0.0.1:{port}", mode, trace): pass
        failure = trace.failure(caught.value)
        assert failure["stage"] == "tls" and failure["error_type"] == "FileNotFoundError"
        assert "handshake_ok" not in output.getvalue() and "join_request_sent" not in output.getvalue()

def test_insecure_context_is_never_used(monkeypatch):
    class InsecureContext:
        check_hostname = False
        verify_mode = ssl.CERT_NONE
    monkeypatch.setattr(connection.ssl, "create_default_context", InsecureContext)
    with pytest.raises(RuntimeError): connection.secure_context()

async def test_writer_errors_are_observed_and_assigned_to_send(capture):
    from syncplayer.network import Network
    trace, output = capture
    class FailingSocket:
        def __aiter__(self): return self
        async def __anext__(self): await asyncio.Future()
        async def send(self, raw):
            if json.loads(raw)["type"] == "control": raise BrokenPipeError("socket write failed")
    queue = asyncio.Queue()
    queue.put_nowait(dict(v=1,type="control",action="pause",id="PRIVATE-CONTROL-ID"))
    with pytest.raises(BrokenPipeError) as caught:
        await Network()._active(FailingSocket(), queue, trace, lambda *args: None)
    assert trace.failure(caught.value)["stage"] == "send"
    assert "PRIVATE-CONTROL-ID" not in output.getvalue()
