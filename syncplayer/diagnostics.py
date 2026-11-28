"""Bounded, private connection logs. Never enable WebSocket frame debug logging."""
from __future__ import annotations
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import sys
import threading
import time
import traceback
from urllib.parse import unquote, urlsplit
import uuid

STAGES = {
    "url": "URL validation", "api": "Connection library", "proxy": "Proxy",
    "dns": "DNS", "tcp": "TCP", "tls": "TLS", "handshake": "WebSocket handshake",
    "join_send": "Sending room request", "join_response": "Room response",
    "receive": "Receiving messages", "send": "Send message", "ping": "Ping response",
    "connected": "Connected", "client": "Client",
}

class Redactor:
    def __init__(self):
        self.secrets = set()
        self.lock = threading.RLock()

    def remember(self, *values):
        with self.lock:
            for value in values:
                if isinstance(value, str) and value:
                    self.secrets.update((value, json.dumps(value, ensure_ascii=False)[1:-1], json.dumps(value)[1:-1]))

    def remember_url(self, value):
        self.remember(value)
        try:
            parsed = urlsplit(value)
            self.remember(parsed.username, parsed.password,
                          unquote(parsed.username or ""), unquote(parsed.password or ""))
        except ValueError: pass

    def clean(self, value):
        result = str(value)
        with self.lock:
            for secret in sorted(self.secrets, key=len, reverse=True):
                if len(secret) >= 3: result = result.replace(secret, "<redacted>")
                else: result = re.sub(r"(?<!\w)"+re.escape(secret)+r"(?!\w)", "<redacted>", result)
        result = re.sub(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s\"'<>]+", "<url-redacted>", result)
        result = re.sub(r"(?im)\b(authorization|proxy-authorization|set-cookie|cookie)\s*:[^\r\n]+", r"\1: <redacted>", result)
        result = re.sub(r"(?i)\b(password|passwd|token|secret|api[_-]?key|room(?:_code)?|code|name|sha256)\s*[=:]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)", r"\1=<redacted>", result)
        home = str(Path.home())
        for prefix in (home, home.replace("\\", "/")):
            result = re.sub(re.escape(prefix), "<HOME>", result, flags=re.IGNORECASE)
        return result

REDACTOR = Redactor()

def log_path():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "SyncPlayer"
    else:
        base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "syncplayer"
    return base / "logs/connection.log"

def connection_logger():
    logger = logging.getLogger("syncplayer.connection")
    if not logger.handlers:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if os.name != "nt": path.parent.chmod(0o700)
        handler = RotatingFileHandler(path, maxBytes=1024*1024, backupCount=3, encoding="utf-8")
        formatter = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s", datefmt="%Y-%m-%dT%H:%M:%S")
        formatter.converter = time.gmtime
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if os.name != "nt": path.chmod(0o600)
    return logger

class Trace:
    def __init__(self, callback=None, logger=None, redactor=None):
        self.logger = logger if logger is not None else connection_logger()
        self.redactor = redactor if redactor is not None else REDACTOR
        self.callback = callback
        self.id = uuid.uuid4().hex[:8]  # Diagnostic correlation ID; unrelated to room/member IDs.
        self.stage = "client"
        self.packet_types = set()

    def event(self, event, **fields):
        def sanitize(value):
            if isinstance(value, str): return self.redactor.clean(value)
            if isinstance(value, dict): return {k: sanitize(v) for k, v in value.items()}
            if isinstance(value, (list, tuple)): return [sanitize(v) for v in value]
            return value
        self.logger.info(json.dumps(sanitize(dict(event=event, attempt=self.id, **fields)), ensure_ascii=False))

    def phase(self, stage):
        self.stage = stage
        self.event("stage_started", stage=stage)
        if self.callback: self.callback(f"Connecting; stage: {STAGES.get(stage, stage)}…")

    def remember_packet(self, packet):
        self.redactor.remember(packet.get("room"), packet.get("id"), packet.get("resume"))
        if packet.get("type") == "voice_config":
            self.redactor.remember(packet.get("key"),packet.get("token"))
        for member in packet.get("members", []) if isinstance(packet.get("members", []), list) else []:
            if isinstance(member, dict): self.redactor.remember(member.get("name"), member.get("id"))

    def packet(self, direction, packet):
        if not isinstance(packet, dict): return
        self.remember_packet(packet)
        kind = packet.get("type")
        if kind not in ("join", "joined", "error", "state", "media", "control", "status", "ping", "pong"):
            kind = "unknown"
        key = (direction, kind)
        if kind in ("join", "joined", "error", "control") or key not in self.packet_types:
            self.event("protocol_message", direction=direction, message_type=kind)
            self.packet_types.add(key)

    def closed(self, ws=None, exc=None):
        fields = {}
        if ws is not None:
            fields.update(close_code=ws.close_code, close_reason=ws.close_reason)
        for side in ("rcvd", "sent"):
            close = getattr(exc, side, None)
            if close is not None:
                fields[side+"_code"], fields[side+"_reason"] = close.code, close.reason
        self.event("connection_closed", **fields)

    def failure(self, exc):
        import socket
        import ssl
        from websockets.exceptions import InvalidHandshake, ProxyError, InvalidProxy
        chain, seen, current = [], set(), exc
        while current is not None and id(current) not in seen:
            seen.add(id(current)); chain.append(current)
            current = current.__cause__ or current.__context__
        if any(isinstance(e, ssl.SSLError) for e in chain): stage = "tls"
        elif any(isinstance(e, socket.gaierror) for e in chain): stage = "dns"
        elif any(isinstance(e, (ProxyError, InvalidProxy)) for e in chain): stage = "proxy"
        elif any(isinstance(e, InvalidHandshake) for e in chain): stage = "handshake"
        else: stage = getattr(exc, "connection_stage", self.stage)
        underlying = next((e for e in reversed(chain) if isinstance(e, OSError)), exc)
        detail = self.redactor.clean(str(exc)).splitlines()[0:1]
        detail = detail[0][:300] if detail and detail[0] else type(exc).__name__
        result = dict(stage=stage, error_type=type(exc).__name__, detail=detail,
                      errno=getattr(underlying, "errno", None), winerror=getattr(underlying, "winerror", None))
        response = getattr(exc, "response", None)
        if response is not None: result["http_status"] = getattr(response, "status_code", None)
        self.event("connection_failed", **result)
        # Real frames and chained exceptions, without locals, payloads or unsanitized exception text.
        rendered = "".join(traceback.TracebackException.from_exception(exc, capture_locals=False).format())
        self.logger.error(self.redactor.clean(f"attempt={self.id} traceback:\n{rendered}"))
        result["message"] = f"Stage: {STAGES.get(stage, stage)} — {result['error_type']}: {detail}"
        return result
