import math
import pytest
from syncplayer.protocol import Timeline, State, ClockSync, correction, media_info, media_matches, ProtocolError, number

def test_simultaneous_commands_are_ordered_and_seek_keeps_play_state():
    t = Timeline(10)
    a = t.schedule("play", None, 10, .5, 100)
    b = t.schedule("seek", 40, 10, .5, 100)
    c = t.schedule("pause", None, 10, .5, 100)
    assert a.at < b.at < c.at
    assert t.state_at(10.49).playing is False
    assert t.state_at(10.505).playing is True
    assert b.playing and b.position == 40
    assert c.position == pytest.approx(40.01)
    assert c.playing is False

def test_emergency_freeze_cancels_pending_play():
    t = Timeline(10)
    t.schedule("play", None, 10, 1, 100)
    t.freeze(10.2, 100)
    assert len(t.events) == 1
    assert not t.state_at(20).playing

def test_late_snapshot_extrapolates_and_clamps():
    assert State(20, 30, True).position_at(22, 100) == 32
    assert State(20, 99, True).position_at(22, 100) == 100

def test_clock_uses_low_latency_samples_despite_jitter():
    c = ClockSync()
    for i in range(10):
        delay = .01 if i % 2 == 0 else .3
        c.add(100+i, 100+i+2*delay, 150+i+delay, 150+i+delay)
    assert c.ready and c.offset == pytest.approx(50)
    c.add(111, 112, 161.9, 161.9)
    assert c.offset == pytest.approx(50)

@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1, True, "1", None])
def test_invalid_numbers(value):
    with pytest.raises(ProtocolError): number(value)

def test_media_never_contains_paths_or_payloads():
    good = dict(sha256="a"*64, size=100, duration=60)
    assert media_info(good) == good
    for key in ("path", "filename", "video", "content", "subtitle"):
        with pytest.raises(ProtocolError): media_info({**good, key: "secret"})

def test_youtube_media_is_an_id_and_duration_not_a_download_url():
    first = dict(source="youtube", videoId="M7lc1UVf-VE", duration=60)
    assert media_info(first) == {**first, "duration": 60.0}
    assert media_matches(first, {**first, "duration": 60.3})
    assert not media_matches(first, {**first, "videoId": "dQw4w9WgXcQ"})
    for bad in ({**first, "url": "https://youtube.com/watch?v=M7lc1UVf-VE"}, {**first, "videoId": "bad"}):
        with pytest.raises(ProtocolError): media_info(bad)

@pytest.mark.parametrize("error",[-10.,-1.,-.4,-.15,-.02,0.,.005,.1,.4,1.,10.])
def test_periodic_drift_never_changes_movie_rate_or_seeks(error):
    assert correction(error) == (False,1.)
