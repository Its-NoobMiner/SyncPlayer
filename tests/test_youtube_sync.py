from syncplayer.youtube_sync import YoutubeSync
from syncplayer.protocol import State

def sample(sync,at,position=0,state=2,acks=None):
    assert sync.sample(dict(sampleAt=at,position=position,state=state,acks=acks or []),at)

def test_timestamp_extrapolation_and_stale_sample_rejection():
    sync=YoutubeSync(); sample(sync,100,10,1)
    assert abs(sync.actual(100.2)-10.2)<.0001
    assert not sync.sample(dict(sampleAt=99,position=8,state=1),100.1)

def test_user_play_is_not_paused_again_while_server_schedules_start():
    sync=YoutubeSync(); sample(sync,100,10,1); sync.provisional(3,100)
    commands,_=sync.decisions(State(100,10,False,3),100,200,True,100)
    assert commands==[]
    commands,_=sync.decisions(State(100.5,10,True,4),100.5,200,True,100.5)
    assert all(c['type']!='pause' for c in commands)

def test_pending_transport_is_deduplicated_and_acknowledged():
    sync=YoutubeSync()
    first=sync.command(dict(type='play'),100)
    assert first['cmdId']>0 and sync.command(dict(type='play'),100.2) is None
    sample(sync,100.4,0,1,[first['cmdId']]); assert not sync.pending

def test_buffering_does_not_trigger_play_or_drift_chasing():
    sync=YoutubeSync(); sample(sync,100,0,3)
    commands,_=sync.decisions(State(100,20,True,2),100,200,True,100)
    assert commands==[]

def test_sustained_drift_recovery_has_hysteresis_and_cooldown():
    sync=YoutubeSync()
    assert not sync.correct(.8,100)
    assert sync.correct(.8,101)
    assert not sync.correct(.8,101.1)
    assert not sync.correct(.8,102)
    assert sync.correct(.8,103)
