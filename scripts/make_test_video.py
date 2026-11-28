"""Create a numbered MJPEG AVI locally, without FFmpeg or external media."""
import io
from pathlib import Path
import struct
import math
from array import array
from PIL import Image, ImageDraw, ImageFont

def chunk(tag, data):
    return tag + struct.pack("<I", len(data)) + data + (b"\0" if len(data) % 2 else b"")

def make_video(path, seconds=40, fps=30):
    width, height = 640, 360
    frames = []
    font = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 38)
    small = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 20)
    for index in range(seconds*fps):
        im = Image.new("RGB", (width,height), "#0c1726")
        d = ImageDraw.Draw(im)
        d.rectangle((0, height-12, int(width*(index % fps)/fps), height), fill="#8edcfa")
        d.text((40,45), "SYNC PLAYER", fill="#8edcfa", font=small)
        d.text((40,120), f"FRAME {index:06}", fill="#e9f5ff", font=font)
        d.text((40,185), f"{index/fps:09.3f} s   |   {fps} fps", fill="#a6bcd4", font=small)
        d.text((40,280), "LOCAL FILE / NO UPLOAD", fill="#93dfcb", font=small)
        stream = io.BytesIO(); im.save(stream, "JPEG", quality=78)
        frames.append(stream.getvalue())
    largest = max(map(len,frames))
    sample_rate = 48000
    samples_per_frame = sample_rate // fps
    tones = [array("h", (int(500*math.sin(2*math.pi*hz*i/sample_rate)) for i in range(sample_rate))).tobytes() for hz in (440,660)]
    avih = struct.pack("<14I", int(1e6/fps), largest*fps+sample_rate*4, 0, 0x10, len(frames), 0, 3, largest, width, height, 0,0,0,0)
    strh = struct.pack("<4s4sIHH8I4h", b"vids", b"MJPG", 0, 0,0, 0,1,fps,0,len(frames),largest,0xffffffff,0, 0,0,width,height)
    strf = struct.pack("<IiiHH4sIiiII", 40,width,height,1,24,b"MJPG",width*height*3,0,0,0,0)
    audio_streams = []
    for hz in (440,660):
        ash = struct.pack("<4s4sIHH8I4h", b"auds", b"\0"*4, 0,0,0,0,2,sample_rate*2,0,seconds*sample_rate,samples_per_frame*2,0xffffffff,2,0,0,0,0)
        af = struct.pack("<HHIIHHH",1,1,sample_rate,sample_rate*2,2,16,0)
        audio_streams.append(chunk(b"LIST",b"strl"+chunk(b"strh",ash)+chunk(b"strf",af)+chunk(b"strn",f"Tone {hz} Hz".encode()+b"\0")))
    hdrl = chunk(b"LIST", b"hdrl" + chunk(b"avih",avih) + chunk(b"LIST", b"strl"+chunk(b"strh",strh)+chunk(b"strf",strf))+b"".join(audio_streams))
    data, index_data, offset = [], [], 4
    for frame_index, frame in enumerate(frames):
        start = (frame_index % fps)*samples_per_frame*2
        for tag, payload in ((b"00dc",frame),(b"01wb",tones[0][start:start+samples_per_frame*2]),(b"02wb",tones[1][start:start+samples_per_frame*2])):
            part = chunk(tag,payload)
            data.append(part)
            index_data.append(struct.pack("<4sIII", tag,0x10,offset,len(payload)))
            offset += len(part)
    body = b"AVI " + hdrl + chunk(b"LIST",b"movi"+b"".join(data)) + chunk(b"idx1",b"".join(index_data))
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(chunk(b"RIFF",body))
    path.with_suffix(".srt").write_text("1\n00:00:00,000 --> 00:00:40,000\nآزمون زیرنویس فارسی — ویدئو روی دستگاه شماست\n", encoding="utf-8")
    print("Generated numbered local test video")

if __name__ == "__main__": make_video("qa/ویدئوی آزمایشی.avi")
