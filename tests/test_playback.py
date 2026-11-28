import random
import pytest
from syncplayer.playback import SmoothPlayback
from syncplayer.protocol import State

def test_hour_of_jitter_and_rebased_heartbeats_never_seeks():
    policy = SmoothPlayback()
    assert policy.evaluate(State(0,0,True,1),0,0,7200,True).position is None
    rng = random.Random(37)
    for sample in range(1,7201):
        now = sample*.5
        # Same revision: clock updates, video frame quantization and GUI jitter.
        error = rng.uniform(-.45,.45)
        current = State(now,now,True,1)
        decision = policy.evaluate(current,now,now-error,7200,True)
        assert decision.position is None and not decision.paused
        assert not decision.needs_attention

def test_large_persistent_drift_notifies_without_chasing_or_accelerating():
    policy = SmoothPlayback()
    policy.evaluate(State(0,0,True,1),0,0,100,True)
    for step in range(1,21):
        now = step*.5
        decision = policy.evaluate(State(now,now,True,1),now,max(0,now-2),100,True)
        assert decision.position is None
    assert decision.needs_attention
    policy.aligned()
    assert not policy.needs_attention

def test_paused_frame_rounding_never_enters_seek_loop():
    policy = SmoothPlayback()
    paused = State(0,10,False,3)
    policy.evaluate(paused,0,10,100,True)
    for sample in range(1,100):
        decision = policy.evaluate(State(sample,10,False,3),sample,9.958,100,True)
        assert decision.paused and decision.position is None

def test_explicit_forward_backward_seek_and_stop_apply_once():
    policy = SmoothPlayback()
    policy.evaluate(State(0,0,True,1),0,0,100,True)
    forward = policy.evaluate(State(2,40,True,2),2,2,100,True)
    assert forward.position == 40 and forward.reason == "shared_position_change"
    for now in (2.01,2.1,2.5):
        assert policy.evaluate(State(now,40+now-2,True,2),now,2.1,100,True,settling=True).position is None
    backward = policy.evaluate(State(3,5,True,3),3,41,100,True)
    assert backward.position == 5
    stop = policy.evaluate(State(4,0,False,4),4,6,100,True)
    assert stop.paused and stop.position == 0

def test_normal_pause_and_resume_do_not_micro_seek():
    policy = SmoothPlayback()
    policy.evaluate(State(0,0,True,1),0,0,100,True)
    paused = policy.evaluate(State(2,2,False,2),2,1.96,100,True)
    assert paused.paused and paused.position is None
    resumed = policy.evaluate(State(4,2,True,3),4,1.96,100,True)
    assert not resumed.paused and resumed.position is None

def test_first_alignment_and_late_play_still_catch_up_once():
    policy = SmoothPlayback()
    first = policy.evaluate(State(0,30,False,10),0,0,100,True)
    assert first.position == 30
    assert policy.evaluate(State(1,30,False,10),1,0,100,True).position is None
    late_play = policy.evaluate(State(2,30,True,11),3,30,100,True)
    assert late_play.position == 31
    assert late_play.reason == "late_transport_alignment"

def test_seek_at_end_can_restart_and_reconnect_reset_can_realign():
    policy = SmoothPlayback()
    policy.evaluate(State(0,100,False,1),0,100,100,True)
    assert policy.evaluate(State(1,0,True,2),1,100,100,True).position == 0
    policy.reset()
    assert policy.evaluate(State(3,20,False,4),3,5,100,True).position == 20

def test_player_normal_rate_guard_does_not_rewrite_normal_audio_rate():
    from syncplayer.player import Player
    class Engine:
        def __init__(self): self.value=1.; self.writes=[]
        @property
        def speed(self): return self.value
        @speed.setter
        def speed(self,value): self.value=value; self.writes.append(value)
    from types import SimpleNamespace
    player = SimpleNamespace(engine=Engine())
    for _ in range(100): assert Player.normal_speed(player) is None
    assert not player.engine.writes
    player.engine.value=2.
    assert Player.normal_speed(player)==2.
    assert player.engine.writes==[1.]
