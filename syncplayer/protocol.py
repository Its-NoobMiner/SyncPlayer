"""Shared, media-free wire protocol and monotonic playback timeline."""
from __future__ import annotations
import math
import re
from urllib.parse import urlsplit
from dataclasses import dataclass

VERSION = 1
MAX_MESSAGE = 8192
CAPABILITIES = ["webrtc-voice-v1", "persistent-rooms-v1", "chat-reply-v1", "permissions", "chat", "youtube-iframe", "http-stream-sync", "hybrid-media-v1", "pause-cache-v1"]

class ProtocolError(ValueError):
    pass

def number(value, low=0.0, high=1e9):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProtocolError("Invalid number")
    if not math.isfinite(value) or not low <= value <= high:
        raise ProtocolError("Number out of range")
    return float(value)

def text(value, limit=40):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ProtocolError("Invalid text")
    if any(ord(c) < 32 for c in value):
        raise ProtocolError("Invalid text")
    return value.strip()

def stream_url(value):
    if not isinstance(value, str) or len(value.encode('utf-8')) > 4096 or any(c in value for c in '\\"<>') or any(ord(c)<33 for c in value):
        raise ProtocolError("Invalid direct link")
    try:
        parsed=urlsplit(value)
        if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
            raise ValueError()
        parsed.port
    except ValueError: raise ProtocolError("Only HTTP/HTTPS direct links without credentials are accepted")
    return value

def media_info(value):
    if value is None:
        return None
    if not isinstance(value, dict): raise ProtocolError("Invalid media details")
    if value.get('source') == 'http':
        if set(value)-{'fingerprint','details'} != {'source','streamId','size','duration'} or not isinstance(value['streamId'],str) or not re.fullmatch(r'[a-f0-9]{32}',value['streamId']):
            raise ProtocolError('Invalid stream selection ID')
        size=value['size']
        if type(size) is not int or not 0<size<=10**14: raise ProtocolError('Invalid media size')
        result=dict(source='http',streamId=value['streamId'],size=size,duration=number(value['duration'],.01,1e7))
        if 'fingerprint' in value:
            if not isinstance(value['fingerprint'],str) or not re.fullmatch(r'[a-f0-9]{64}',value['fingerprint']):raise ProtocolError('Invalid fingerprint')
            result['fingerprint']=value['fingerprint']
        return media_details(result,value)
    if value.get("source") == "youtube":
        if set(value) != {"source", "videoId", "duration"}: raise ProtocolError("Invalid YouTube details")
        video_id = value["videoId"]
        if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise ProtocolError("Invalid YouTube ID")
        return {"source": "youtube", "videoId": video_id, "duration": number(value["duration"], .01, 1e7)}
    if set(value)-{'details'} != {"sha256", "size", "duration"}:
        raise ProtocolError("Only file verification details are allowed")
    digest = value["sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ProtocolError("Invalid file ID")
    size = value["size"]
    if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= 10**14:
        raise ProtocolError("Invalid file size")
    return media_details({"sha256": digest, "size": size, "duration": number(value["duration"], .01, 1e7)},value)

def media_details(result,value):
    if 'details' not in value:return result
    details=value['details']
    allowed={'width','height','fps','codec','container','audioTracks','subtitleTracks'}
    if not isinstance(details,dict) or set(details)-allowed:raise ProtocolError('Invalid video details')
    clean={}
    for key,item in details.items():
        if key in ('codec','container'):
            if not isinstance(item,str) or len(item)>64:raise ProtocolError('Invalid codec details')
            clean[key]=item
        else:clean[key]=number(item,0,32768 if key in ('width','height') else 1000)
    result['details']=clean
    return result

def same_movie(first,second):
    # Duration is compared at the HH:MM:SS resolution shown to the user.
    # Filename, hash, codec and encoding/track differences never block playback.
    return int(first['duration'])==int(second['duration'])

def media_matches(first, second):
    if not first or not second: return False
    if first.get('source')=='http' or second.get('source')=='http':
        return (first.get('source')==second.get('source')=='http' and first.get('streamId')==second.get('streamId') and
                same_movie(first,second))
    if first.get("source") == "youtube" or second.get("source") == "youtube":
        return (first.get("source") == second.get("source") == "youtube" and
                first.get("videoId") == second.get("videoId") and
                abs(first["duration"]-second["duration"]) < .5)
    return same_movie(first,second)

@dataclass(frozen=True)
class State:
    at: float
    position: float
    playing: bool
    revision: int = 0

    def position_at(self, now, duration):
        return min(duration, max(0., self.position + (max(0., now - self.at) if self.playing else 0.)))

    def wire(self):
        return dict(at=self.at, position=self.position, playing=self.playing, revision=self.revision)

class Timeline:
    def __init__(self, now=0.):
        self.events = [State(now, 0., False)]
        self.revision = 0

    def state_at(self, now):
        return next((s for s in reversed(self.events) if s.at <= now), self.events[0])

    def snapshot(self, now, duration):
        current = self.state_at(now)
        base = State(now, current.position_at(now, duration), current.playing, current.revision)
        return [base.wire()] + [s.wire() for s in self.events if s.at > now]

    def schedule(self, action, position, now, lead, duration):
        at = max(now + lead, self.events[-1].at + .01)
        previous = self.state_at(at)
        pos = previous.position_at(at, duration)
        playing = previous.playing
        if action == "play":
            playing = True
            if pos >= duration: pos = 0.
        elif action == "pause": playing = False
        elif action == "stop": playing, pos = False, 0.
        elif action == "seek": pos = min(duration, number(position))
        else: raise ProtocolError("Unknown playback command")
        self.revision += 1
        result = State(at, pos, playing, self.revision)
        # Retain just the current state and pending events.
        self.events = [self.state_at(now)] + [s for s in self.events if s.at > now] + [result]
        return result

    def freeze(self, now, duration):
        current = self.state_at(now)
        self.revision += 1
        self.events = [State(now, current.position_at(now, duration), False, self.revision)]

class ClockSync:
    """NTP-style offset, using the lowest-latency recent monotonic samples."""
    def __init__(self):
        self.samples = []
        self.offset = 0.
        self.rtt = 0.

    def add(self, sent, received, server_received, server_sent):
        rtt = max(0., received - sent - (server_sent - server_received))
        offset = ((server_received - sent) + (server_sent - received)) / 2
        self.samples.append((rtt, offset))
        self.samples = self.samples[-30:]
        best = sorted(self.samples)[:max(1, min(5, len(self.samples) // 3))]
        self.offset = sum(s[1] for s in best) / len(best)
        self.rtt = rtt

    @property
    def ready(self):
        return len(self.samples) >= 3

def correction(error):
    """Compatibility helper: movie drift never changes rate or triggers a seek.

    Explicit shared commands and optional local resync are handled separately
    by SmoothPlayback. Continuous audio takes priority over millisecond chasing.
    """
    return False, 1.
