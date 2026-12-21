# SPDX-License-Identifier: MIT
"""NorthVideo RE core. Author: Abu Samet Ibna Haque"""
from __future__ import annotations
import csv, hashlib, html, io, json, math, struct, wave
from dataclasses import dataclass, field, asdict
from pathlib import Path

# ---------- MP4/MOV box parsing ----------
@dataclass
class Box:
    type: str; offset: int; size: int; children: list = field(default_factory=list); data: dict = field(default_factory=dict)
    def to_dict(self): return {"type":self.type,"offset":self.offset,"size":self.size,"data":self.data,"children":[c.to_dict() for c in self.children]}

CONTAINER_BOXES={"moov","trak","mdia","minf","stbl","edts","dinf","udta","meta","mvex","moof","traf"}

def _u32(b,o): return struct.unpack_from(">I",b,o)[0]
def _u64(b,o): return struct.unpack_from(">Q",b,o)[0]
def _u16(b,o): return struct.unpack_from(">H",b,o)[0]

def parse_boxes(data:bytes, start=0, end=None, depth=0):
    if end is None: end=len(data)
    boxes=[]; o=start
    while o+8<=end:
        size=_u32(data,o); typ=data[o+4:o+8].decode("latin1"); hdr=8
        if size==1:
            if o+16>end: break
            size=_u64(data,o+8); hdr=16
        elif size==0: size=end-o
        if size<hdr or o+size>end+8: break
        size=min(size,end-o)
        box=Box(typ,o,size)
        payload=data[o+hdr:o+size]
        try: box.data=decode_box(typ,payload)
        except Exception: box.data={}
        child_start=o+hdr+(4 if typ=="meta" else 0)
        if typ in CONTAINER_BOXES and depth<8:
            box.children=parse_boxes(data,child_start,o+size,depth+1)
        boxes.append(box); o+=size
        if size==0: break
    return boxes

def decode_box(typ,p):
    if typ=="ftyp" and len(p)>=8:
        brands=[p[i:i+4].decode("latin1") for i in range(8,len(p)-3,4)]
        return {"major_brand":p[:4].decode("latin1"),"minor_version":_u32(p,4),"compatible_brands":brands}
    if typ in ("mvhd","mdhd") and len(p)>=20:
        ver=p[0]
        if ver==1 and len(p)>=32: ts=_u32(p,20); dur=_u64(p,24)
        else: ts=_u32(p,12); dur=_u32(p,16)
        return {"version":ver,"timescale":ts,"duration_units":dur,"duration_seconds":round(dur/ts,3) if ts else None}
    if typ=="tkhd" and len(p)>=8:
        ver=p[0]; off=32 if ver==1 else 20
        w=h=None
        if len(p)>=off+8:
            # width/height are last 8 bytes fixed 16.16
            w=_u32(p,len(p)-8)/65536; h=_u32(p,len(p)-4)/65536
        tid=_u32(p,20) if ver==1 and len(p)>=24 else (_u32(p,12) if len(p)>=16 else None)
        return {"version":ver,"track_id":tid,"width":w,"height":h,"enabled":bool(p[3]&1)}
    if typ=="hdlr" and len(p)>=12:
        return {"handler_type":p[8:12].decode("latin1"),"name":p[24:].split(b"\x00")[0].decode("utf-8","replace") if len(p)>24 else ""}
    if typ=="stts" and len(p)>=8:
        n=_u32(p,4); entries=[]
        for i in range(min(n,(len(p)-8)//8)):
            entries.append({"count":_u32(p,8+i*8),"delta":_u32(p,12+i*8)})
        return {"entry_count":n,"entries":entries[:20],"total_samples":sum(e["count"] for e in entries)}
    if typ=="stsz" and len(p)>=12:
        ss=_u32(p,4); n=_u32(p,8); sizes=[]
        if ss==0:
            sizes=[_u32(p,12+i*4) for i in range(min(n,(len(p)-12)//4))]
        return {"sample_size":ss,"sample_count":n,"sizes":sizes[:50],"total_bytes":ss*n if ss else sum(sizes)}
    if typ=="stss" and len(p)>=8:
        n=_u32(p,4); return {"sync_sample_count":n,"sync_samples":[_u32(p,8+i*4) for i in range(min(n,(len(p)-8)//4))][:100]}
    if typ=="stco" and len(p)>=8:
        n=_u32(p,4); return {"chunk_count":n}
    if typ=="co64" and len(p)>=8:
        n=_u32(p,4); return {"chunk_count":n}
    if typ=="vmhd" and len(p)>=12:
        return {"graphics_mode":_u16(p,4),"opcolor":[_u16(p,6),_u16(p,8),_u16(p,10)]}
    if typ=="smhd" and len(p)>=6:
        return {"balance":struct.unpack_from(">h",p,4)[0]/256}
    if typ=="stsd" and len(p)>=16:
        n=_u32(p,4); fmt=p[12:16].decode("latin1") if len(p)>=16 else ""
        return {"entry_count":n,"first_format":fmt,"codec":CODEC_NAMES.get(fmt,fmt)}
    if typ=="elst" and len(p)>=8:
        return {"entry_count":_u32(p,4)}
    return {}

CODEC_NAMES={"avc1":"H.264/AVC","hev1":"H.265/HEVC","hvc1":"H.265/HEVC","av01":"AV1","vp09":"VP9","vp08":"VP8","mp4v":"MPEG-4 Visual","mp4a":"AAC","ac-3":"AC-3","ec-3":"E-AC-3","tx3g":"Timed text subtitle","text":"Text subtitle","sbtl":"Subtitle","mjpeg":"MJPEG","jpeg":"JPEG","png ":"PNG","Opus":"Opus","fLaC":"FLAC"}

def find_boxes(boxes,typ):
    out=[]
    for b in boxes:
        if b.type==typ: out.append(b)
        out+=find_boxes(b.children,typ)
    return out

def analyze_mp4(data:bytes):
    boxes=parse_boxes(data)
    mvhd=find_boxes(boxes,"mvhd"); dur=mvhd[0].data.get("duration_seconds") if mvhd else None
    tracks=[]
    for trak in find_boxes(boxes,"trak"):
        tk=find_boxes([trak],"tkhd"); md=find_boxes([trak],"mdhd"); hd=find_boxes([trak],"hdlr")
        st=find_boxes([trak],"stts"); sz=find_boxes([trak],"stsz"); ss=find_boxes([trak],"stss"); sd=find_boxes([trak],"stsd")
        handler=hd[0].data.get("handler_type") if hd else None
        kind={"vide":"video","soun":"audio","text":"subtitle","sbtl":"subtitle","hint":"hint"}.get(handler,handler or "unknown")
        samples=st[0].data.get("total_samples") if st else None
        tdur=md[0].data.get("duration_seconds") if md else None
        fps=round(samples/tdur,3) if samples and tdur else None
        total=sz[0].data.get("total_bytes") if sz else None
        tracks.append({"kind":kind,"handler":handler,"codec":sd[0].data.get("codec") if sd else None,
          "format":sd[0].data.get("first_format") if sd else None,
          "width":tk[0].data.get("width") if tk else None,"height":tk[0].data.get("height") if tk else None,
          "duration_seconds":tdur,"samples":samples,"fps":fps,
          "bitrate_kbps":round(total*8/tdur/1000,1) if total and tdur else None,
          "keyframes":ss[0].data.get("sync_samples",[]) if ss else [],
          "keyframe_count":ss[0].data.get("sync_sample_count") if ss else None})
    ftyp=find_boxes(boxes,"ftyp")
    return {"container":"mp4/mov","brands":ftyp[0].data if ftyp else {},"duration_seconds":dur,
      "tracks":tracks,"box_tree":[b.to_dict() for b in boxes],
      "has_faststart": bool(boxes and boxes[0].type=="ftyp" and any(b.type=="moov" for b in boxes[:3])),
      "file_size":len(data),"overall_bitrate_kbps":round(len(data)*8/dur/1000,1) if dur else None}

# ---------- WebM/EBML, AVI ----------
def sniff_webm(data:bytes):
    if data[:4]!=b"\x1a\x45\xdf\xa3": return {"container":"unknown","is_ebml":False}
    text=data[:4096]
    doc="webm" if b"webm" in text.lower() else ("matroska" if b"matroska" in text.lower() else "ebml")
    codecs=[c for c in (b"V_VP9",b"V_VP8",b"V_AV1",b"A_OPUS",b"A_VORBIS",b"S_TEXT") if c in data]
    return {"container":doc,"is_ebml":True,"codec_ids":[c.decode() for c in codecs],"file_size":len(data)}

def parse_avi(data:bytes):
    if data[:4]!=b"RIFF" or data[8:12]!=b"AVI ": return {"container":"unknown","chunks":[]}
    chunks=[]; o=12
    while o+8<=len(data):
        cid=data[o:o+4].decode("latin1"); size=struct.unpack_from("<I",data,o+4)[0]
        chunks.append({"id":cid,"offset":o,"size":size})
        if cid=="LIST" and o+12<=len(data): chunks[-1]["list_type"]=data[o+8:o+12].decode("latin1")
        o+=8+size+(size&1)
        if size>len(data): break
    return {"container":"avi","chunks":chunks,"file_size":len(data)}

def sniff_container(data:bytes):
    if len(data)>=8 and data[4:8] in (b"ftyp",b"moov",b"mdat",b"free",b"skip"): return analyze_mp4(data)
    if data[:4]==b"\x1a\x45\xdf\xa3": return sniff_webm(data)
    if data[:4]==b"RIFF": return parse_avi(data)
    return {"container":"unknown","file_size":len(data),"magic_hex":data[:16].hex()}

# ---------- frames: PPM ----------
def read_ppm(data:bytes):
    # P6 binary or P3 ascii, maxval<=255
    tokens=[]; i=0
    while len(tokens)<4:
        while i<len(data) and chr(data[i]) in " \t\r\n": i+=1
        if data[i:i+1]==b"#":
            while i<len(data) and data[i] not in (10,13): i+=1
            continue
        j=i
        while j<len(data) and chr(data[j]) not in " \t\r\n": j+=1
        tokens.append(data[i:j]); i=j
    magic=tokens[0].decode(); w=int(tokens[1]); h=int(tokens[2]); maxval=int(tokens[3]); i+=1
    if magic=="P6": pixels=data[i:i+w*h*3]
    elif magic=="P3":
        vals=[int(x) for x in data[i:].split()[:w*h*3]]; pixels=bytes(vals)
    else: raise ValueError("only P6/P3 PPM supported")
    if maxval!=255 and maxval>0:
        pixels=bytes(min(255,v*255//maxval) for v in pixels)
    return w,h,pixels

def write_ppm(w,h,pixels):
    return f"P6\n{w} {h}\n255\n".encode()+bytes(pixels)

def frame_mean(w,h,p):
    n=max(1,w*h); return tuple(round(sum(p[i::3][:n])/n,2) for i in range(3))

def frame_diff(p1,p2):
    n=min(len(p1),len(p2))
    if n==0: return 0.0
    return round(sum(abs(p1[i]-p2[i]) for i in range(n))/n,3)

def palette(w,h,p,top=5):
    counts={}
    step=max(1,(w*h)//5000)
    for i in range(0,w*h,step):
        rgb=tuple((p[i*3+j]//32)*32+16 for j in range(3))
        counts[rgb]=counts.get(rgb,0)+1
    ranked=sorted(counts.items(),key=lambda x:-x[1])[:top]
    return [{"hex":"#%02x%02x%02x"%rgb,"rgb":list(rgb),"share":round(c/sum(counts.values()),3)} for rgb,c in ranked]

def dhash(w,h,p):
    # 9x8 grayscale gradient hash -> 64 bit hex
    gray=[]
    for y in range(8):
        row=[]
        for x in range(9):
            sx=min(w-1,x*w//9); sy=min(h-1,y*h//8); idx=(sy*w+sx)*3
            row.append((p[idx]+p[idx+1]+p[idx+2])/3)
        gray.append(row)
    bits=0
    for y in range(8):
        for x in range(8):
            bits=(bits<<1)|(1 if gray[y][x]>gray[y][x+1] else 0)
    return f"{bits:016x}"

def hamming_hex(a,b):
    return bin(int(a,16)^int(b,16)).count("1")

def analyze_frames(frames,fps=25.0,threshold=18.0):
    """frames: list of (w,h,pixels)"""
    diffs=[]; hashes=[]; scenes=[]; start=0
    for i,(w,h,p) in enumerate(frames):
        hashes.append(dhash(w,h,p))
        if i>0:
            d=frame_diff(frames[i-1][2],p); diffs.append(d)
            if d>=threshold:
                scenes.append(_scene(frames,start,i-1,fps)); start=i
    if frames: scenes.append(_scene(frames,start,len(frames)-1,fps))
    motion=round(sum(diffs)/len(diffs),3) if diffs else 0.0
    return {"frame_count":len(frames),"fps":fps,"diffs":diffs,"hashes":hashes,"scenes":scenes,
      "scene_cuts":[s["start_frame"] for s in scenes[1:]],"motion_intensity":motion,
      "motion_label":"high" if motion>25 else ("medium" if motion>8 else "low")}

def _scene(frames,a,b,fps):
    w,h,p=frames[a]
    return {"start_frame":a,"end_frame":b,"start_seconds":round(a/fps,3),"end_seconds":round((b+1)/fps,3),
      "duration_seconds":round((b-a+1)/fps,3),"palette":palette(w,h,p),"mean_rgb":list(frame_mean(w,h,p)),"hash":dhash(w,h,p)}

def scene_cuts_from_csv(text,threshold=18.0):
    rows=list(csv.DictReader(io.StringIO(text))); cuts=[]; diffs=[]
    for r in rows:
        d=float(r.get("diff") or r.get("frame_diff") or 0); diffs.append(d)
        if d>=threshold: cuts.append(int(float(r.get("frame",len(diffs)))))
    return {"cuts":cuts,"diffs":diffs,"threshold":threshold}

# ---------- GOP / keyframes ----------
def gop_analysis(keyframes,total_frames,fps=25.0):
    kf=sorted(k for k in keyframes if 1<=k<=total_frames) or [1]
    gaps=[kf[i+1]-kf[i] for i in range(len(kf)-1)]+[total_frames-kf[-1]+1]
    return {"keyframes":kf,"gop_sizes":gaps,"avg_gop":round(sum(gaps)/len(gaps),2),
      "max_gop":max(gaps),"keyframe_interval_seconds":round((sum(gaps)/len(gaps))/fps,3) if fps else None,
      "seek_friendly": max(gaps)<=fps*2}

def frame_index(total_frames,fps,keyframe_every=None):
    kf=set(range(1,total_frames+1,keyframe_every)) if keyframe_every else {1}
    return [{"frame":i,"time_seconds":round((i-1)/fps,3) if fps else None,"type":"I" if i in kf else "P/B"} for i in range(1,total_frames+1)]

# ---------- audio WAV ----------
def loudness_curve(wav_bytes,windows=20):
    with wave.open(io.BytesIO(wav_bytes)) as wf:
        n=wf.getnframes(); ch=wf.getnchannels(); sw=wf.getsampwidth(); rate=wf.getframerate()
        raw=wf.readframes(n)
    if sw!=2: raise ValueError("only 16-bit WAV")
    samples=struct.unpack("<%dh"%(len(raw)//2),raw)
    mono=[samples[i] for i in range(0,len(samples),ch)] if ch>1 else list(samples)
    if not mono: return {"duration_seconds":0,"curve_db":[],"peak_db":None}
    per=max(1,len(mono)//windows); curve=[]
    for i in range(0,len(mono),per):
        seg=mono[i:i+per]; rms=math.sqrt(sum(s*s for s in seg)/len(seg))
        curve.append(round(20*math.log10(rms/32768),2) if rms else -96.0)
    peak=max(abs(s) for s in mono)
    return {"duration_seconds":round(len(mono)/rate,3),"sample_rate":rate,"channels":ch,
      "curve_db":curve,"peak_db":round(20*math.log10(peak/32768),2) if peak else -96.0,
      "mean_db":round(sum(curve)/len(curve),2)}

# ---------- timeline reconstruction ----------
def reconstruct_timeline(scenes,fps=25.0):
    events=[]
    for i,s in enumerate(scenes):
        trans="cut"
        if i>0:
            prev=scenes[i-1]
            # short scene between long ones hints transition/flash
            if s["duration_seconds"]<0.4: trans="flash/transition-guess"
        speed="normal"
        if s["duration_seconds"]>=8: speed="slow/long-take-guess"
        elif s["duration_seconds"]<=0.8: speed="fast-cut-guess"
        events.append({"scene":i+1,"start_seconds":s["start_seconds"],"end_seconds":s["end_seconds"],
          "transition_in":trans,"speed_hint":speed,"palette":s.get("palette",[])[:3]})
    total=scenes[-1]["end_seconds"] if scenes else 0
    return {"total_seconds":total,"scene_count":len(scenes),"avg_scene_seconds":round(total/len(scenes),2) if scenes else 0,
      "pace":"fast" if scenes and total/len(scenes)<2 else ("medium" if scenes and total/len(scenes)<5 else "slow"),
      "events":events}

def compare_videos(hashes_a,hashes_b):
    n=min(len(hashes_a),len(hashes_b))
    if n==0: return {"similarity":0,"compared":0,"verdict":"no frames"}
    dists=[hamming_hex(hashes_a[i],hashes_b[i]) for i in range(n)]
    sim=round(1-(sum(dists)/len(dists))/64,4)
    return {"similarity":sim,"compared":n,"mean_hamming":round(sum(dists)/len(dists),2),
      "verdict":"near-duplicate" if sim>0.92 else ("similar" if sim>0.75 else "different")}

def fingerprint(data:bytes):
    return {"sha256":hashlib.sha256(data).hexdigest(),"size":len(data)}

def metadata_tags(info):
    tags={}
    if info.get("brands"): tags["brand"]=info["brands"].get("major_brand")
    for t in info.get("tracks",[]):
        tags.setdefault(t["kind"]+"_codec",t.get("codec"))
        if t.get("width"): tags["resolution"]=f"{int(t['width'])}x{int(t['height'])}"
        if t.get("fps") and t.get("kind")=="video": tags["fps"]=t["fps"]
    if info.get("duration_seconds"): tags["duration_seconds"]=info["duration_seconds"]
    return tags

def subtitle_tracks(info):
    return [t for t in info.get("tracks",[]) if t.get("kind")=="subtitle"]

def audio_tracks(info):
    return [t for t in info.get("tracks",[]) if t.get("kind")=="audio"]

def ffmpeg_commands(path="input.mp4"):
    q=f'"{path}"'
    return {"probe":f"ffprobe -v error -show_format -show_streams {q}",
      "extract_frames_1fps":f"ffmpeg -i {q} -vf fps=1 frame_%04d.png",
      "extract_keyframes":f"ffmpeg -i {q} -vf \"select='eq(pict_type,I)'\" -vsync vfr key_%04d.png",
      "extract_audio_wav":f"ffmpeg -i {q} -vn -ac 1 -ar 16000 audio.wav",
      "scene_thumbnails":f"ffmpeg -i {q} -vf \"select='gt(scene,0.4)'\" -vsync vfr scene_%04d.png",
      "note":"Run these yourself on videos you own or are licensed to analyze. No DRM bypass."}

def estimate_bitrate(size_bytes,duration):
    return round(size_bytes*8/duration/1000,1) if duration else None

def resolution_label(w,h):
    if not w or not h: return "unknown"
    for name,hh in [("8K",4320),("4K UHD",2160),("1440p",1440),("1080p Full HD",1080),("720p HD",720),("480p SD",480),("360p",360)]:
        if h>=hh*0.9: return name
    return f"{int(w)}x{int(h)}"

def aspect_ratio(w,h):
    if not w or not h: return None
    g=math.gcd(int(w),int(h)); return f"{int(w)//g}:{int(h)//g}"

# ---------- report ----------
def build_report(info,frames_info=None,name="video"):
    rep={"name":name,"container":info.get("container"),"duration_seconds":info.get("duration_seconds"),
      "tags":metadata_tags(info),"tracks":info.get("tracks",[]),
      "audio_tracks":audio_tracks(info),"subtitle_tracks":subtitle_tracks(info),
      "ffmpeg":ffmpeg_commands(name)}
    v=[t for t in info.get("tracks",[]) if t.get("kind")=="video"]
    if v:
        rep["resolution"]=resolution_label(v[0].get("width"),v[0].get("height"))
        rep["aspect_ratio"]=aspect_ratio(v[0].get("width"),v[0].get("height"))
        if v[0].get("samples"):
            rep["gop"]=gop_analysis(v[0].get("keyframes") or [1],v[0]["samples"],v[0].get("fps") or 25)
    if frames_info:
        rep["frames"]=frames_info
        rep["timeline"]=reconstruct_timeline(frames_info["scenes"],frames_info.get("fps",25))
    return rep

def report_html(report):
    e=html.escape
    tracks="".join(f"<tr><td>{e(str(t.get('kind')))}</td><td>{e(str(t.get('codec')))}</td><td>{e(str(t.get('width')))}×{e(str(t.get('height')))}</td><td>{e(str(t.get('fps')))}</td><td>{e(str(t.get('bitrate_kbps')))}</td></tr>" for t in report.get("tracks",[]))
    scenes=""
    if report.get("timeline"):
        scenes="".join(f"<tr><td>{ev['scene']}</td><td>{ev['start_seconds']}–{ev['end_seconds']}s</td><td>{e(ev['transition_in'])}</td><td>{e(ev['speed_hint'])}</td><td>"+" ".join(f"<span style='background:{p['hex']};padding:2px 10px;border-radius:4px'></span>" for p in ev["palette"])+"</td></tr>" for ev in report["timeline"]["events"])
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NorthVideo RE — {e(str(report.get('name')))}</title>
<style>body{{font-family:system-ui;background:#0A1F44;color:#fff;margin:0;padding:24px}}h1{{color:#C9A227}}
.card{{background:#10295c;border:1px solid #C9A22755;border-radius:14px;padding:18px;margin:14px 0;overflow-x:auto}}
table{{border-collapse:collapse;width:100%}}td,th{{padding:8px;border-bottom:1px solid #ffffff22;text-align:left}}
code{{color:#ffd970;word-break:break-all}}@media(max-width:640px){{body{{padding:12px}}}}</style></head><body>
<h1>🎬 NorthVideo RE</h1><p>{e(str(report.get('name')))} · {e(str(report.get('container')))} · {e(str(report.get('duration_seconds')))}s · {e(str(report.get('resolution','')))} · {e(str(report.get('aspect_ratio','')))}</p>
<div class="card"><h2>Tracks / ট্র্যাক</h2><table><tr><th>Kind</th><th>Codec</th><th>Size</th><th>FPS</th><th>kbps</th></tr>{tracks}</table></div>
<div class="card"><h2>Timeline / টাইমলাইন</h2><table><tr><th>Scene</th><th>Time</th><th>Transition</th><th>Speed</th><th>Palette</th></tr>{scenes}</table></div>
<div class="card"><h2>ffmpeg (run yourself)</h2>{''.join(f"<p><b>{e(k)}</b><br><code>{e(v)}</code></p>" for k,v in report.get('ffmpeg',{}).items())}</div>
<p>Own/licensed videos only. No DRM bypass. — Abu Samet Ibna Haque</p></body></html>"""

def demo_video_bytes():
    """Build a tiny synthetic MP4 (ftyp+moov) for demo/tests."""
    def box(t,payload): return struct.pack(">I",8+len(payload))+t+payload
    ftyp=box(b"ftyp",b"isom"+struct.pack(">I",512)+b"isomiso2avc1mp41")
    mvhd=box(b"mvhd",bytes([0,0,0,0])+struct.pack(">IIII",0,0,1000,10000)+b"\x00"*80)
    tkhd_payload=bytes([0,0,0,7])+struct.pack(">II",0,0)+struct.pack(">I",1)+struct.pack(">I",0)+struct.pack(">I",10000)+b"\x00"*52+struct.pack(">II",1920<<16,1080<<16)
    tkhd=box(b"tkhd",tkhd_payload)
    mdhd=box(b"mdhd",bytes([0,0,0,0])+struct.pack(">IIII",0,0,25000,250000)+b"\x00"*4)
    hdlr=box(b"hdlr",bytes(4)+struct.pack(">I",0)+b"vide"+bytes(12)+b"VideoHandler\x00")
    stts=box(b"stts",bytes(4)+struct.pack(">III",1,250,1000))
    stsz=box(b"stsz",bytes(4)+struct.pack(">II",0,250)+b"".join(struct.pack(">I",5000) for _ in range(250)))
    stss=box(b"stss",bytes(4)+struct.pack(">I",3)+struct.pack(">III",1,101,201))
    stsd=box(b"stsd",bytes(4)+struct.pack(">I",1)+struct.pack(">I",86)+b"avc1"+bytes(78))
    stbl=box(b"stbl",stsd+stts+stsz+stss)
    minf=box(b"minf",stbl); mdia=box(b"mdia",mdhd+hdlr+minf); trak=box(b"trak",tkhd+mdia)
    # audio track
    tkhd2=box(b"tkhd",bytes([0,0,0,7])+struct.pack(">II",0,0)+struct.pack(">I",2)+struct.pack(">I",0)+struct.pack(">I",10000)+b"\x00"*52+struct.pack(">II",0,0))
    mdhd2=box(b"mdhd",bytes([0,0,0,0])+struct.pack(">IIII",0,0,44100,441000)+b"\x00"*4)
    hdlr2=box(b"hdlr",bytes(4)+struct.pack(">I",0)+b"soun"+bytes(12)+b"SoundHandler\x00")
    stsd2=box(b"stsd",bytes(4)+struct.pack(">I",1)+struct.pack(">I",36)+b"mp4a"+bytes(28))
    stts2=box(b"stts",bytes(4)+struct.pack(">III",1,431,1024))
    stsz2=box(b"stsz",bytes(4)+struct.pack(">II",0,431)+b"".join(struct.pack(">I",400) for _ in range(431)))
    trak2=box(b"trak",tkhd2+box(b"mdia",mdhd2+hdlr2+box(b"minf",box(b"stbl",stsd2+stts2+stsz2))))
    moov=box(b"moov",mvhd+trak+trak2)
    return ftyp+moov

def demo_frames():
    frames=[]
    for scene,color in enumerate([(200,40,40),(40,200,80),(30,60,220)]):
        for i in range(10):
            w,h=32,24; px=bytearray()
            for y in range(h):
                for x in range(w):
                    px+=bytes([min(255,color[0]+x),min(255,color[1]+y),color[2]])
            frames.append((w,h,bytes(px)))
    return frames
