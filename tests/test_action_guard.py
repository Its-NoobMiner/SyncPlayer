from syncplayer.action_guard import ActionGuard

def test_repeated_requests_recover_without_a_fixed_lockout():
    now = [0.]
    notices = []
    guard = ActionGuard(lambda: notices.append(now[0]), lambda: now[0])
    assert all(guard.allow('request:join') for _ in range(16))
    assert not guard.allow('request:join')
    assert not guard.allow('request:join')
    assert notices == [0.]
    assert guard.allow('request:directory')
    assert guard.allow('request:join', bypass=True)
    now[0] = 9.9
    assert not guard.allow('request:join')
    now[0] = 10.
    assert guard.allow('request:join')


def test_playback_and_chat_never_accumulate_client_side_clicks():
    guard = ActionGuard(clock=lambda: 0.)
    for key in ('request:seek', 'request:transport', 'request:chat', 'request:voice'):
        assert all(guard.allow(key) for _ in range(50))
    assert not guard.entries


def test_local_controls_never_accumulate_or_report_cooldown():
    notices=[];guard=ActionGuard(lambda:notices.append(True),lambda:0.)
    for _ in range(30):
        for key in ('settings','icon:networkButton','shortcut:F','shortcut:M','menu:subtitle','combo:font'):
            assert guard.allow(key)
    assert not guard.entries and not notices
