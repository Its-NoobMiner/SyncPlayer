"""Continuous movie playback: shared commands, fixed 1x, no drift chasing.

Routine clock/position samples never seek or time-stretch the movie. Only the
first alignment, an authoritative transport change, or an explicit resync may
reposition it. A sustained large discrepancy becomes a non-interrupting notice.
"""
from dataclasses import dataclass
from .protocol import State

@dataclass(frozen=True)
class PlaybackDecision:
    position: float | None
    paused: bool
    drift: float
    reason: str
    needs_attention: bool

class SmoothPlayback:
    def __init__(self): self.reset()

    def reset(self):
        self.state = None
        self.drift_since = None
        self.needs_attention = False

    def aligned(self):
        self.drift_since = None
        self.needs_attention = False

    def evaluate(self, state: State, server_now, actual, duration, playable, settling=False):
        target = state.position_at(server_now,duration)
        error = target-actual
        position,reason = None,"continuous"
        previous = self.state
        changed = previous is None or state.revision != previous.revision
        if changed:
            if previous is None:
                if abs(error) > .100: position,reason = target,"initial_alignment"
            elif state.playing == previous.playing:
                # A seek/stop changes the authoritative position. Heartbeat
                # snapshots of the same revision do not constitute a command.
                jump = state.position-previous.position_at(state.at,duration)
                if abs(jump) > .005 and abs(error) > .001:
                    position,reason = target,"shared_position_change"
            elif abs(error) > .250:
                # A late play/pause or a seek+play received as one snapshot.
                position,reason = target,"late_transport_alignment"
            self.state = state
            self.aligned()
        if position is not None or settling or not state.playing or not playable:
            self.aligned()
        elif abs(error) > .750:
            if self.drift_since is None: self.drift_since = server_now
            if server_now-self.drift_since >= 3.: self.needs_attention = True
        elif abs(error) < .500:
            self.aligned()
        return PlaybackDecision(position,not(state.playing and playable),error,reason,self.needs_attention)
