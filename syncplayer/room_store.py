"""Durable room metadata. Never persist media locations or bearer credentials."""
import hashlib,json,sqlite3,time
from pathlib import Path

EMPTY_ROOM_TTL=120
MOVIE_ROOM_TTL=24*60*60

def token_hash(token):return hashlib.sha256(token.encode('ascii')).hexdigest()

class RoomStore:
    def __init__(self,path):
        Path(path).parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(path)
        self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=NORMAL')
        self.db.execute('CREATE TABLE IF NOT EXISTS rooms(code TEXT PRIMARY KEY, data TEXT NOT NULL)')
    def load(self):
        for code,raw in list(self.db.execute('SELECT code,data FROM rooms')):
            record=json.loads(raw)
            empty_since=record.get('emptySince',0)
            if empty_since and empty_since+(MOVIE_ROOM_TTL if record.get('movie') else EMPTY_ROOM_TTL)<=time.time():
                self.delete(code);continue
            if not empty_since:
                # Active at the last save: after restart, its empty period starts now.
                record['emptySince']=time.time()
                self.db.execute('UPDATE rooms SET data=? WHERE code=?',(json.dumps(record,ensure_ascii=False),code));self.db.commit()
            yield code,record
    def save(self,room):
        value=dict(founder=room.founder,creator=room.creator,capacity=room.capacity,public=room.public,
                   identities=room.identities,history=list(room.history),emptySince=room.empty_since)
        if room.stream and room.stream.get('hybrid') and room.media:
            now=time.monotonic()
            value['movie']=dict(identity=room.media,position=room.timeline.state_at(now).position_at(now,room.duration))
        self.db.execute('INSERT OR REPLACE INTO rooms VALUES (?,?)',(room.code,json.dumps(value,ensure_ascii=False)))
        self.db.commit()
    def delete(self,code):
        self.db.execute('DELETE FROM rooms WHERE code=?',(code,));self.db.commit()
    def close(self):self.db.close()
