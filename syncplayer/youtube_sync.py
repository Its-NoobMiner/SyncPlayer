"""Narrow WebChannel bridge and timestamp-aware YouTube transport state."""
import math
import time
from PySide6.QtCore import QObject,Signal,Slot

class YoutubeBridge(QObject):
    command=Signal(str)
    received=Signal(str)
    connected=Signal()
    @Slot(str)
    def publish(self,value):
        if isinstance(value,str) and len(value)<=16384:self.received.emit(value)
    @Slot(result=float)
    def clock(self):return time.monotonic()
    @Slot()
    def ready(self):self.connected.emit()

class YoutubeSync:
    def __init__(self):self.reset()
    def reset(self):
        self.pending={}; self.serial=0; self.sample_at=0.; self.position=0.; self.state=-1
        self.intent_revision=-1; self.intent_until=0.; self.correct_at=0.; self.drift_since=None
        self.timeline_state=None; self.align_pending=False
    def command(self,payload,now):
        kind=payload['type']
        if kind in ('load','play','pause','seek'):
            if kind=='load':
                previous=self.pending.get('load')
                if previous and previous[0].get('videoId')==payload.get('videoId') and now<previous[1]:return None
                self.pending.clear()
            if kind in ('play','pause'):self.pending.pop('pause' if kind=='play' else 'play',None)
            previous=self.pending.get(kind)
            if previous and now<previous[1] and all(previous[0].get(k)==v for k,v in payload.items()):return None
            self.serial+=1; payload={**payload,'cmdId':self.serial}
            self.pending[kind]=(dict(payload),now+3.)
        return payload
    def sample(self,event,now):
        at=float(event.get('sampleAt',now))
        if not math.isfinite(at) or at<now-3 or at>now+.2 or at<self.sample_at:return False
        position=float(event.get('position',0))
        if not math.isfinite(position):return False
        self.position=max(0.,position); self.state=int(event.get('state',-1)); self.sample_at=at
        acknowledged=set(event.get('acks',[]))
        for kind,(command,deadline) in list(self.pending.items()):
            if command['cmdId'] in acknowledged or now>=deadline:self.pending.pop(kind,None)
        return True
    def actual(self,now):return self.position+(max(0.,min(now-self.sample_at,1.)) if self.state==1 else 0.)
    def provisional(self,revision,now):self.intent_revision=revision; self.intent_until=now+2.5
    def waiting(self,revision,now):return revision<=self.intent_revision and now<self.intent_until
    def settling(self,now):
        return self.state in (-1,3,5) or any(now<deadline for _,deadline in self.pending.values()) or now-self.sample_at>.5
    def correct(self,error,now):
        if abs(error)<.25:self.drift_since=None
        elif abs(error)>.4:
            if self.drift_since is None:self.drift_since=now
            if now-self.drift_since>=1 and now-self.correct_at>=2:
                self.correct_at=now; self.drift_since=None; return True
        return False
    def decisions(self,state,server_now,duration,playable,now):
        target=state.position_at(server_now,duration); error=target-self.actual(now); commands=[]
        if self.waiting(state.revision,now):return commands,error
        previous=self.timeline_state
        if previous is None or previous.revision!=state.revision:
            self.align_pending=previous is None or (previous.playing==state.playing and abs(state.position-previous.position_at(state.at,duration))>.005) or (previous.playing!=state.playing and abs(error)>.5)
            self.timeline_state=state
        stable=not self.settling(now)
        seekable=stable or (self.state in (2,5) and not any(k in self.pending for k in ('load','seek')))
        if self.align_pending and seekable:
            if abs(error)>.1:commands.append(dict(type='seek',position=target)); self.correct_at=now
            self.align_pending=False
        elif stable and state.playing and playable and self.correct(error,now):commands.append(dict(type='seek',position=target))
        playing=state.playing and playable
        if playing and self.state not in (1,3):commands.append(dict(type='play'))
        elif not playing and self.state in (1,3):commands.append(dict(type='pause'))
        return commands,error
