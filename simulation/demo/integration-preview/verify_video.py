"""Decode every frame, flag blank runs, and extract sample frames for visual inspection."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

import imageio_ffmpeg
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
video = HERE / 'SolarSweeper_Simulation_Demo.mp4'
ff = imageio_ffmpeg.get_ffmpeg_exe()


def run(*args):
    return subprocess.run([ff, '-hide_banner', *args], check=True, capture_output=True, text=True).stderr


decode = run('-xerror','-i',str(video),'-vf','blackdetect=d=0.1:pix_th=0.1:pic_th=0.98',
             '-an','-f','null','-')
(HERE/'decode.log').write_text(decode,encoding='utf-8')
assert 'black_start:' not in decode, 'Unexpected blank run'
assert re.search(r'frame=\s*2112\b', decode), 'Expected 2,112 decoded frames'
assert '1920x1080' in decode and '00:01:28.00' in decode
sample_times = [3,9,15,29,39,57,77,84]
sheet = Image.new('RGB',(1280,1568),'#0a1421')
d = ImageDraw.Draw(sheet)
for i,sec in enumerate(sample_times):
    still = HERE/f'frame_{sec:02d}s.png'
    run('-loglevel','error','-y','-ss',str(sec),'-i',str(video),'-frames:v','1','-threads','1',str(still))
    with Image.open(still) as img:
        x,y=(i%2)*640,(i//2)*392
        sheet.paste(img.resize((640,360),Image.Resampling.LANCZOS),(x,y))
        d.text((x+15,y+369),f'00:{sec:02d}' if sec<60 else f'01:{sec-60:02d}',fill='white')
sheet.save(HERE/'contact_sheet.jpg',quality=91)
record = {'file':video.name,'codec':'H.264 / yuv420p','width':1920,'height':1080,
          'fps':24,'frames_decoded':2112,'duration_s':88,'decode_errors':0,'black_runs':0,
          'samples_seconds':sample_times,'bytes':video.stat().st_size,
          'sha256':hashlib.sha256(video.read_bytes()).hexdigest()}
(HERE/'video_verification.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps(record,indent=2))
