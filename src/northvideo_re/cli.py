# SPDX-License-Identifier: MIT
"""CLI. Author: Abu Samet Ibna Haque"""
import argparse, json
from pathlib import Path
from .core import *
def main(argv=None):
    ap=argparse.ArgumentParser(prog="northvideo-re",description="Video reverse engineering toolkit (own/licensed videos only)")
    sub=ap.add_subparsers(dest="cmd",required=True)
    sub.add_parser("demo"); p=sub.add_parser("analyze"); p.add_argument("file"); p.add_argument("--html")
    p=sub.add_parser("frames"); p.add_argument("dir"); p.add_argument("--fps",type=float,default=25)
    p=sub.add_parser("ffmpeg"); p.add_argument("file",nargs="?",default="input.mp4")
    p=sub.add_parser("compare"); p.add_argument("a"); p.add_argument("b")
    a=ap.parse_args(argv)
    if a.cmd=="demo":
        info=analyze_mp4(demo_video_bytes()); fi=analyze_frames(demo_frames())
        print(json.dumps(build_report(info,fi,"demo.mp4"),indent=2,default=str)); return 0
    if a.cmd=="analyze":
        data=Path(a.file).read_bytes(); info=sniff_container(data); rep=build_report(info,name=a.file)
        rep["fingerprint"]=fingerprint(data); print(json.dumps(rep,indent=2,default=str))
        if a.html: Path(a.html).write_text(report_html(rep)); print("HTML:",a.html)
        return 0
    if a.cmd=="frames":
        frames=[read_ppm(p.read_bytes()) for p in sorted(Path(a.dir).glob("*.ppm"))]
        fi=analyze_frames(frames,a.fps); print(json.dumps({"frames":fi,"timeline":reconstruct_timeline(fi["scenes"],a.fps)},indent=2)); return 0
    if a.cmd=="ffmpeg": print(json.dumps(ffmpeg_commands(a.file),indent=2)); return 0
    if a.cmd=="compare":
        ha=[dhash(*read_ppm(p.read_bytes())) for p in sorted(Path(a.a).glob("*.ppm"))]
        hb=[dhash(*read_ppm(p.read_bytes())) for p in sorted(Path(a.b).glob("*.ppm"))]
        print(json.dumps(compare_videos(ha,hb),indent=2)); return 0
if __name__=="__main__": raise SystemExit(main())
