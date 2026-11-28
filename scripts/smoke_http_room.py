"""Two independent desktop processes, matching two users' native renderers."""
import json,multiprocessing as mp,queue,socket,sys,tempfile,time
from collections import deque
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
ROOT=Path(__file__).resolve().parents[1]

def desktop(commands,events,settings_file):
    from PySide6.QtWebEngineQuick import QtWebEngineQuick
    QtWebEngineQuick.initialize()
    from PySide6.QtCore import QSettings,QUrl,QTimer
    from PySide6.QtQuick import QQuickView
    from PySide6.QtWidgets import QApplication
    from syncplayer.app import Controller
    app=QApplication([]); w=QQuickView(); w.setResizeMode(QQuickView.SizeRootObjectToView); w.resize(1100,760)
    c=Controller(w,QSettings(settings_file,QSettings.IniFormat))
    w.rootContext().setContextProperty('backend',c); w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml'))); w.show()
    snapshots=deque(maxlen=8)
    c.net.received.connect(lambda packet:snapshots.append(dict(youtube=packet.get("youtubeId"),stream=(packet.get("stream") or {}).get("id"))) if packet.get("type")=="state" else None)
    def tick():
        try:
            while True:
                command=commands.get_nowait(); action=command[0]
                if action=='host': c.joinLocal(str(command[1]),'Host',True)
                elif action=='join': c.joinLocal(f'127.0.0.1:{command[1]}','Guest',False)
                elif action=='stream': c.share_stream(command[1])
                elif action=='transition-stream': c.open_stream(command[1],c.stream_id,shared=True)
                elif action=='youtube': c.net.send(dict(type='youtube',videoId='M7lc1UVf-VE'))
                elif action=='control': c.control(command[1],command[2])
                elif action=='retry': c.retryStream()
                elif action=='local': c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi')
                elif action=='personal-local':c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi',personal=True)
                elif action=='room-link':c.openRoomLink()
                elif action=='personal-stream':c.open_stream(command[1],c.room_stream['id'])
                elif action=='close': app.quit(); return
        except queue.Empty: pass
        events.put(dict(connected=c.data['connected'],owner=c.data['isOwner'],loaded=c.data['fileLoaded'],
                        playable=c.data['playable'],playing=c.data['playing'],mode=c.data['mediaMode'],roomLink=c.data['roomLink'],sourceLink=c.stream_link,
                        error=c.data['error'],position=c.player.position,timelinePosition=c.data['timelinePosition'],seekPending=c.pending_seek is not None,streamId=c.stream_id,hashing=c.data['hashing'],
                        seeks=c.player.seek_count,prefetch=c.player.prefetch,aligned=c.stream_aligned,
                        buffering=c.buffering,seeking=c.seeking,prepared=c.stream_prepare,
                        cache=(c.player.engine.demuxer_cache_state if c.player.engine else None),
                        cacheDuration=(c.player.engine.demuxer_cache_duration if c.player.engine else None),roomStates=list(snapshots)))
    timer=QTimer(); timer.timeout.connect(tick); timer.start(75)
    app.aboutToQuit.connect(c.close)
    app.exec(); app.shutdown()

def main():
    from http_fixture import MediaOrigin
    context=mp.get_context('spawn'); temp=tempfile.TemporaryDirectory()
    origin=MediaOrigin(ROOT/'qa/ویدئوی آزمایشی.avi')
    processes=[]; commands=[]; outputs=[]; states=[{},{}]; report=dict(passed=False,checks=[])
    def refresh():
        for i,out in enumerate(outputs):
            try:
                while True: states[i]=out.get_nowait()
            except queue.Empty: pass
    def wait(predicate,seconds=25):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            refresh()
            if predicate(): return
            if any(p.exitcode is not None for p in processes): break
            time.sleep(.05)
        refresh(); assert predicate(),states
    def both(key): return all(s.get(key) for s in states)
    last_command={}
    def control(action,position=0):
        # This suite validates cache/sync through normal accepted commands.
        # Burst rejection itself is covered by verify_settings_controls.py.
        key='seek' if action=='seek' else 'transport'
        delay=last_command.get(key,-1000)+1.1-time.monotonic()
        if delay>0:time.sleep(delay)
        commands[0].put(('control',action,position));last_command[key]=time.monotonic()
    def passed(label): report['checks'].append(label); print('PASS:',label,flush=True)
    try:
        for i in range(2):
            cmd=context.Queue(); out=context.Queue()
            process=context.Process(target=desktop,args=(cmd,out,str(Path(temp.name)/f'{i}.ini')))
            process.start(); processes.append(process); commands.append(cmd); outputs.append(out)
        with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
        commands[0].put(('host',port)); wait(lambda:states[0].get('connected') and states[0].get('owner'))
        commands[1].put(('join',port)); wait(lambda:both('connected'))
        commands[0].put(('stream',origin.url))
        wait(lambda:states[1].get('roomLink')==origin.url,40)
        assert not states[1]['loaded'] and not states[1]['sourceLink'],states[1]
        commands[1].put(('room-link',))
        wait(lambda:both('loaded') and both('playable'),40)
        assert states[0]['streamId']==states[1]['streamId']
        passed('The guest stays unloaded until explicitly opening the shared link')
        control('play'); wait(lambda:both('playing') and all(s['position']>1 for s in states))
        control('seek',15)
        wait(lambda:states[0].get('timelinePosition',0)>=14.55)
        deadline=time.monotonic()+8
        while states[0]['seekPending'] and time.monotonic()<deadline:
            assert states[0]['timelinePosition']==15,states[0]
            time.sleep(.05);refresh()
        assert not states[0]['seekPending'],states[0]
        wait(lambda:both('playing') and all(15<s['position']<22 for s in states))
        assert abs(states[0]['timelinePosition']-states[0]['position'])<.5
        assert abs(states[0]['position']-states[1]['position'])<.4
        passed('Shared play and seek keep the Windows timeline at the chosen point while playback catches up')
        commands[1].put(('personal-local',))
        wait(lambda:states[0].get('mode')=='http' and states[1].get('mode')=='local' and both('playable') and both('playing'))
        assert abs(states[0]['position']-states[1]['position'])<.4
        passed('Spectator independently selects the identical local file while host streams; both remain synchronized')
        assert states[0]['sourceLink']==origin.url
        commands[1].put(('personal-stream',origin.url+'?copy=guest'))
        wait(lambda:all(s.get('mode')=='http' for s in states) and both('playable') and both('playing'))
        assert states[0]['sourceLink']==origin.url and states[1]['sourceLink']==origin.url+'?copy=guest'
        control('pause'); wait(lambda:all(not s.get('playing') for s in states) and all(s.get('prefetch')==0 for s in states))
        seeks=[s['seeks'] for s in states]; requests=origin.ranges
        for _ in range(10):
            control('play'); wait(lambda:both('playing'))
            control('pause'); wait(lambda:all(not s.get('playing') for s in states))
        assert [s['seeks'] for s in states]==seeks,(seeks,states)
        assert origin.ranges==requests,(requests,origin.ranges)
        passed('Ten pause/resume cycles preserve RAM cache: no seek, no load and no new Range request; paused prefetch is zero')
        control('pause'); wait(lambda:all(not s.get('playing') for s in states))
        origin.block=True; control('seek',5); time.sleep(.5); control('pause'); origin.block=False
        wait(lambda:both('playable')); time.sleep(1); refresh()
        assert all(not s['playing'] for s in states)
        passed('Manual pause cancels automatic continuation during preparation')
        for position in (2,6,10,14,18):
            control('seek',position);wait(lambda:both('playable'))
            control('play');wait(lambda:both('playing'))
            control('pause');wait(lambda:all(not s.get('playing') for s in states))
        passed('Five paused seeks refill and resume without leaving a prepared group stuck')
        control('play'); wait(lambda:both('playing'))
        origin.block=True; commands[1].put(('retry',))
        wait(lambda:all(not s.get('playing') and not s.get('playable') for s in states))
        origin.block=False
        wait(lambda:both('playable') and both('playing'),35)
        assert abs(states[0]['position']-states[1]['position'])<.4
        passed('Blocked HTTP delivery pauses everyone; restored delivery automatically resumes in sync')
        for transition in range(6):
            commands[0].put(('youtube',))
            wait(lambda:all(s.get('mode')=='youtube' for s in states))
            commands[0].put(('transition-stream',origin.url))
            wait(lambda:states[1].get('roomLink')==origin.url)
            commands[1].put(('room-link',))
            wait(lambda:all(s.get('mode')=='http' for s in states) and both('playable'))
        passed('HTTP/YouTube view transitions restore streaming independently of external YouTube availability')
        previous=states[1]['streamId']
        commands[0].put(('local',))
        wait(lambda:states[0].get('mode')=='local' and states[1]['streamId']!=previous and both('playable'))
        assert states[1]['mode']=='http' and states[1]['sourceLink']==origin.url
        passed('Changing the shared movie leaves the guest source in place')
        selected=states[1]['streamId']
        commands[0].put(('transition-stream',origin.url.replace('/video.avi','/404')))
        wait(lambda:bool(states[0].get('error')))
        assert states[1]['streamId']==selected and states[1]['sourceLink']==origin.url
        passed('A broken link does not replace the shared movie')
        for cmd in commands: cmd.put(('close',))
        for process in processes:
            process.join(20); assert process.exitcode==0,process.exitcode
        passed('Both actual desktop processes close cleanly')
        report['passed']=True
    except Exception as exc:
        report['error']=str(exc); raise
    finally:
        origin.block=False
        for cmd in commands: cmd.put(('close',))
        for process in processes:
            process.join(5)
            if process.is_alive(): process.terminate(); process.join()
        origin.close()
        (ROOT/'qa/http-room.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

if __name__=='__main__': main()

