"""Shared connection path for the desktop and frozen command-line diagnostics."""
from __future__ import annotations
import asyncio
from contextlib import asynccontextmanager
import inspect
import json
import os
import socket
import ssl
import sys
import unicodedata
from urllib.parse import urlsplit, urlunsplit
from urllib.request import getproxies
import websockets
from websockets.asyncio.client import ClientConnection, connect
from websockets.uri import get_proxy, parse_uri
from . import __version__
from .diagnostics import Trace, log_path
from .protocol import MAX_MESSAGE, VERSION, ProtocolError, text

class RoomRejected(ProtocolError): pass

def validate_url(url, lan=False):
    if not isinstance(url, str): raise ValueError("Invalid server address")
    # Strip ordinary edge whitespace, but don't silently reinterpret hidden characters or line breaks.
    if any(unicodedata.category(c).startswith("C") for c in url):
        raise ValueError("The address contains hidden characters; type it again")
    url = url.strip()
    if any(c.isspace() for c in url): raise ValueError("The address must not contain spaces")
    try:
        parsed = urlsplit(url)
        port = parsed.port
        host = parsed.hostname
    except ValueError as exc:
        raise ValueError("Invalid server address or port") from exc
    if parsed.scheme not in ("wss", "ws") or not host or parsed.username is not None or parsed.password is not None:
        raise ValueError("Use wss://sync.example.com without credentials")
    if lan:
        from .lan import lan_url
        if parsed.scheme != "ws" or parsed.path not in ("", "/"): raise ValueError("Invalid LAN address")
        lan_url(parsed.netloc)
    if parsed.scheme == "ws" and not lan and host not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Use a secure wss:// address for internet connections")
    if "?" in url or "#" in url:
        raise ValueError("The server address must not contain query parameters or a fragment")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("Invalid server port")
    try:
        # Normalize IDNs and case, while retaining the exact WebSocket resource path.
        normalized_host = host.encode("idna").decode("ascii").lower()
        if any(c in normalized_host for c in "\\/%@<>\"'"): raise ValueError()
        authority = f"[{normalized_host}]" if ":" in normalized_host else normalized_host
        if port is not None: authority += f":{port}"
        normalized = urlunsplit((parsed.scheme, authority, parsed.path, "", ""))
        parse_uri(normalized)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Invalid server hostname") from exc
    return normalized

def proxy_summary(url, mode, trace):
    if mode not in ("direct", "system"): raise ValueError("Invalid proxy mode")
    proxies = getproxies()
    for value in proxies.values():
        if isinstance(value, str): trace.redactor.remember_url(value)
    env = {key.upper(): bool(value) for key, value in os.environ.items()
           if key.upper() in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "WS_PROXY", "WSS_PROXY")}
    registry = dict(available=False)
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
                def read(name, default=None):
                    try: return winreg.QueryValueEx(key, name)[0]
                    except OSError: return default
                registry = dict(available=True, enabled=bool(read("ProxyEnable", 0)),
                                endpoint_configured=bool(read("ProxyServer", "")),
                                pac_configured=bool(read("AutoConfigURL", "")))
        except OSError: pass
    selected = get_proxy(parse_uri(url)) if mode == "system" else None
    summary = dict(mode=mode, environment_present=env, registry=registry,
                   discovered_categories=sorted(proxies), selected=False)
    if selected:
        trace.redactor.remember_url(selected)
        proxy = urlsplit(selected)
        summary.update(selected=True, selected_scheme=proxy.scheme,
                       selected_port=proxy.port, selected_loopback=proxy.hostname in ("localhost", "127.0.0.1", "::1"),
                       credentials_present=proxy.username is not None)
    trace.event("proxy_configuration", **summary)
    return selected, summary

def runtime_metadata():
    return dict(app=__version__, python=sys.version.split()[0], websockets=websockets.__version__,
                expected_websockets="15.0.1", frozen=bool(getattr(sys, "frozen", False)), openssl=ssl.OPENSSL_VERSION)

def runtime_info(trace):
    trace.phase("api")
    info = runtime_metadata()
    trace.event("runtime", **info)
    if "proxy" not in inspect.signature(connect).parameters:
        raise RuntimeError("Incompatible websockets library; version 15.0.1 is required")
    return info

def secure_context():
    context = ssl.create_default_context()
    context.keylog_filename = None
    if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
        raise RuntimeError("TLS certificate and hostname verification must remain enabled")
    return context

def check_runtime():
    trace = Trace()
    result = dict(passed=False, runtime=runtime_metadata(), log_file=str(log_path()))
    try:
        runtime_info(trace)
        trace.phase("tls")
        context = secure_context()
        result.update(passed=True, stage="complete", certificate_verification=context.verify_mode == ssl.CERT_REQUIRED,
                      hostname_verification=context.check_hostname)
        trace.event("tls_runtime_check_passed", certificate_verification=True, hostname_verification=True)
    except Exception as exc: result.update(trace.failure(exc))
    return result

async def tcp_socket(host, port, trace, timeout=10):
    loop = asyncio.get_running_loop()
    trace.phase("dns")
    addresses = await asyncio.wait_for(loop.getaddrinfo(host, port, type=socket.SOCK_STREAM), timeout)
    addresses = list(dict.fromkeys(addresses))
    trace.event("dns_ok", addresses=len(addresses), families=sorted({a[0].name for a in addresses}))
    if not addresses: raise socket.gaierror("DNS returned no addresses")
    trace.phase("tcp")
    # Happy Eyeballs: a broken IPv6 route must not prevent trying IPv4 promptly.
    async def attempt(index, address):
        sock = None
        try:
            await asyncio.sleep(index*.25)
            family, kind, proto, _, endpoint = address
            sock = socket.socket(family, kind, proto)
            sock.setblocking(False)
            await loop.sock_connect(sock, endpoint)
            return sock
        except BaseException:
            if sock: sock.close()
            raise
    tasks = [asyncio.create_task(attempt(i, address)) for i, address in enumerate(addresses[:8])]
    winner = None
    async def race():
        nonlocal winner
        pending = set(tasks)
        last_error = OSError("TCP connection failed")
        while pending:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                try:
                    result = task.result()
                    if winner is None: winner = result
                    else: result.close()
                except OSError as exc:
                    last_error = exc
                    trace.event("tcp_address_failed", error_type=type(exc).__name__, errno=exc.errno,
                                winerror=getattr(exc, "winerror", None))
            if winner is not None: return winner
        raise last_error
    try:
        await asyncio.wait_for(race(), timeout)
        trace.event("tcp_ok")
        return winner
    finally:
        for task in tasks:
            if not task.done(): task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, socket.socket) and result is not winner: result.close()
        if winner is not None and asyncio.current_task().cancelling(): winner.close()

@asynccontextmanager
async def open_connection(url, mode, trace, timeout=15, lan=False):
    trace.phase("url")
    trace.redactor.remember_url(url)
    url = validate_url(url, lan=lan)
    info = runtime_info(trace)
    trace.phase("proxy")
    selected, summary = proxy_summary(url, mode, trace)
    uri = parse_uri(url)
    trace.event("target", scheme="wss" if uri.secure else "ws", host=uri.host, port=uri.port)
    sock, ws = None, None
    class TracedConnection(ClientConnection):
        def connection_made(self, transport):
            super().connection_made(transport)
            if selected: trace.event("proxy_transport_ok")
            tls = transport.get_extra_info("ssl_object")
            if tls: trace.event("tls_ok", protocol=tls.version(), certificate_verification=True)

        async def handshake(self, *args, **kwargs):
            trace.phase("handshake")
            await super().handshake(*args, **kwargs)
            trace.event("handshake_ok", http_status=self.response.status_code)
    try:
        kwargs = {}
        if selected is None:
            sock = await tcp_socket(uri.host, uri.port, trace, timeout=timeout)
            kwargs["sock"] = sock
            trace.phase("tls" if uri.secure else "handshake")
        if uri.secure:
            trace.phase("tls")
            kwargs.update(ssl=secure_context(), server_hostname=uri.host, ssl_handshake_timeout=timeout)
        if selected:
            if urlsplit(selected).scheme == "https": kwargs["proxy_ssl"] = secure_context()
            trace.phase("proxy")
        # Frame logging is explicitly disabled, even if a host configures root DEBUG logging.
        import logging
        wire_logger = logging.getLogger("syncplayer.private_wire")
        wire_logger.disabled = True
        async with connect(url, proxy=selected, max_size=MAX_MESSAGE, compression=None,
                           open_timeout=timeout, ping_interval=5, ping_timeout=5, close_timeout=3,
                           create_connection=TracedConnection, logger=wire_logger, **kwargs) as connection:
            ws = connection
            yield ws, info, summary
    finally:
        if ws is not None: trace.closed(ws)
        if sock is not None: sock.close()

def decode_packet(raw, trace):
    if not isinstance(raw, str): raise ProtocolError("Unexpected binary server message")
    packet = json.loads(raw)
    if not isinstance(packet, dict) or type(packet.get("v")) is not int or packet["v"] != VERSION:
        raise ProtocolError("Incompatible server response")
    trace.packet("receive", packet)
    return packet

async def join_room(ws, trace, name, code, create, timeout=8, resume="", capabilities=None,options=None,on_event=None):
    trace.redactor.remember(name, code)
    trace.phase("join_send")
    packet = dict(v=VERSION, type="join", name=name, code=code, create=create)
    if options:
        for key in ("capacity","public","restore"):
            if key in options:packet[key]=options[key]
    if resume: packet["resume"] = resume
    if capabilities is not None:packet['capabilities']=capabilities
    trace.packet("send", packet)
    await ws.send(json.dumps(packet))
    trace.event("join_request_sent", operation="create" if create else "join")
    trace.phase("join_response")
    response = decode_packet(await asyncio.wait_for(ws.recv(), timeout), trace)
    if response.get('type')=='join_pending':
        if on_event:on_event(response)
        response=decode_packet(await asyncio.wait_for(ws.recv(),65),trace)
    trace.redactor.remember(response.get("resume"))
    if response.get("type") == "error":
        if capabilities is not None and any(token in str(response.get('message','')) for token in ('extra data','\u062f\u0627\u062f\u0647\u0654 \u0627\u0636\u0627\u0641\u06cc')):
            return await join_room(ws,trace,name,code,create,timeout,resume)
        error=RoomRejected(str(response.get("message", "Room request rejected"))[:300]);error.code=response.get("code","");raise error
    if response.get("type") != "joined": raise ProtocolError("The server did not confirm joining")
    text(response.get("room"), 64); text(response.get("id"), 64)
    trace.event("join_response_received", message_type="joined", protocol=VERSION)
    trace.phase("connected")
    return response

async def diagnose(url, mode="direct"):
    trace = Trace()
    result = dict(passed=False, log_file=str(log_path()), proxy_mode=mode, runtime=runtime_metadata())
    try:
        async with open_connection(url, mode, trace) as (ws, runtime, proxy):
            result.update(runtime=runtime, proxy=proxy)
            await join_room(ws, trace, "SyncPlayerDiagnostics", "", True)
            trace.phase("ping")
            await ws.send(json.dumps(dict(v=VERSION, type="ping", t0=asyncio.get_running_loop().time())))
            async def wait_pong():
                while True:
                    if decode_packet(await ws.recv(), trace).get("type") == "pong": return
            await asyncio.wait_for(wait_pong(), 8)
            trace.event("diagnostic_passed", protocol=VERSION)
            result.update(passed=True, stage="complete")
    except Exception as exc:
        trace.closed(exc=exc)
        result.update(trace.failure(exc))
    return result
