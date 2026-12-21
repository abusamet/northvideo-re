import sys; sys.path.insert(0,'src')
from northvideo_re.core import *
info=analyze_mp4(demo_video_bytes())
print(info['duration_seconds'], [t['codec'] for t in info['tracks']])
print(analyze_frames(demo_frames())['scene_cuts'])
