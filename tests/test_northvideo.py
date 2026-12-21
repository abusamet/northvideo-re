import io, json, struct, sys, unittest, wave
sys.path.insert(0, "src")
from northvideo_re.core import *
from northvideo_re.cli import main

class TestMP4(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.data=demo_video_bytes(); cls.info=analyze_mp4(cls.data)
    def test_container(self): self.assertEqual(self.info["container"],"mp4/mov")
    def test_duration(self): self.assertEqual(self.info["duration_seconds"],10.0)
    def test_brand(self): self.assertEqual(self.info["brands"]["major_brand"],"isom")
    def test_tracks(self): self.assertEqual(len(self.info["tracks"]),2)
    def test_video_codec(self): self.assertEqual(self.info["tracks"][0]["codec"],"H.264/AVC")
    def test_audio_codec(self): self.assertEqual(self.info["tracks"][1]["codec"],"AAC")
    def test_resolution(self): self.assertEqual((self.info["tracks"][0]["width"],self.info["tracks"][0]["height"]),(1920,1080))
    def test_fps(self): self.assertEqual(self.info["tracks"][0]["fps"],25.0)
    def test_samples(self): self.assertEqual(self.info["tracks"][0]["samples"],250)
    def test_keyframes(self): self.assertEqual(self.info["tracks"][0]["keyframes"],[1,101,201])
    def test_bitrate(self): self.assertGreater(self.info["tracks"][0]["bitrate_kbps"],0)
    def test_faststart(self): self.assertTrue(self.info["has_faststart"])
    def test_box_tree(self): self.assertEqual(self.info["box_tree"][0]["type"],"ftyp")
    def test_find_moov(self): self.assertEqual(len(find_boxes(parse_boxes(self.data),"moov")),1)
    def test_sniff_mp4(self): self.assertEqual(sniff_container(self.data)["container"],"mp4/mov")
    def test_tags(self): self.assertEqual(metadata_tags(self.info)["resolution"],"1920x1080")
    def test_audio_tracks(self): self.assertEqual(len(audio_tracks(self.info)),1)
    def test_subtitle_none(self): self.assertEqual(subtitle_tracks(self.info),[])
    def test_garbage(self): self.assertEqual(sniff_container(b"hello world12345")["container"],"unknown")
    def test_truncated(self): self.assertIsInstance(analyze_mp4(self.data[:30]),dict)

class TestOtherContainers(unittest.TestCase):
    def test_webm(self):
        d=b"\x1a\x45\xdf\xa3"+b"\x00"*20+b"webm V_VP9 A_OPUS"
        r=sniff_webm(d); self.assertTrue(r["is_ebml"]); self.assertIn("V_VP9",r["codec_ids"])
    def test_not_ebml(self): self.assertFalse(sniff_webm(b"nope")["is_ebml"])
    def test_avi(self):
        chunk=b"avih"+struct.pack("<I",4)+b"1234"
        d=b"RIFF"+struct.pack("<I",4+len(chunk))+b"AVI "+chunk
        r=parse_avi(d); self.assertEqual(r["container"],"avi"); self.assertEqual(r["chunks"][0]["id"],"avih")
    def test_avi_bad(self): self.assertEqual(parse_avi(b"x")["chunks"],[])

class TestFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.frames=demo_frames(); cls.fi=analyze_frames(cls.frames)
    def test_count(self): self.assertEqual(self.fi["frame_count"],30)
    def test_cuts(self): self.assertEqual(self.fi["scene_cuts"],[10,20])
    def test_scenes(self): self.assertEqual(len(self.fi["scenes"]),3)
    def test_hash_len(self): self.assertEqual(len(self.fi["hashes"][0]),16)
    def test_palette(self): self.assertTrue(self.fi["scenes"][0]["palette"][0]["hex"].startswith("#"))
    def test_motion_label(self): self.assertIn(self.fi["motion_label"],["low","medium","high"])
    def test_ppm_roundtrip(self):
        w,h,p=self.frames[0]; w2,h2,p2=read_ppm(write_ppm(w,h,p)); self.assertEqual((w,h,p),(w2,h2,p2))
    def test_ppm_p3(self):
        w,h,p=read_ppm(b"P3\n2 1\n255\n255 0 0 0 255 0\n"); self.assertEqual((w,h),(2,1))
    def test_diff_same(self): self.assertEqual(frame_diff(self.frames[0][2],self.frames[0][2]),0)
    def test_diff_diff(self): self.assertGreater(frame_diff(self.frames[0][2],self.frames[15][2]),18)
    def test_dhash_same(self): self.assertEqual(dhash(*self.frames[0]),dhash(*self.frames[0]))
    def test_hamming(self): self.assertEqual(hamming_hex("0000000000000000","ffffffffffffffff"),64)
    def test_csv_cuts(self): self.assertEqual(scene_cuts_from_csv("frame,diff\n1,2\n2,50\n")["cuts"],[2])
    def test_timeline(self):
        t=reconstruct_timeline(self.fi["scenes"]); self.assertEqual(t["scene_count"],3); self.assertIn(t["pace"],["fast","medium","slow"])
    def test_compare_same(self): self.assertEqual(compare_videos(self.fi["hashes"],self.fi["hashes"])["verdict"],"near-duplicate")
    def test_compare_empty(self): self.assertEqual(compare_videos([],[])["compared"],0)
    def test_mean(self): self.assertEqual(len(frame_mean(*self.frames[0])),3)

class TestGOPAudioReport(unittest.TestCase):
    def test_gop(self):
        g=gop_analysis([1,101,201],250,25); self.assertEqual(g["gop_sizes"],[100,100,50]); self.assertFalse(g["seek_friendly"])
    def test_gop_seek(self): self.assertTrue(gop_analysis([1,26,51],75,25)["seek_friendly"])
    def test_frame_index(self):
        idx=frame_index(3,25,2); self.assertEqual(idx[0]["type"],"I"); self.assertEqual(idx[1]["time_seconds"],0.04)
    def test_loudness(self):
        buf=io.BytesIO()
        with wave.open(buf,"wb") as wf:
            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(8000)
            wf.writeframes(b"".join(struct.pack("<h",10000) for _ in range(8000)))
        r=loudness_curve(buf.getvalue()); self.assertEqual(r["duration_seconds"],1.0); self.assertLess(r["peak_db"],0)
    def test_ffmpeg(self):
        c=ffmpeg_commands("my video.mp4"); self.assertIn("ffprobe",c["probe"]); self.assertIn("DRM",c["note"])
    def test_bitrate_est(self): self.assertEqual(estimate_bitrate(125000,1),1000.0)
    def test_resolution_label(self): self.assertEqual(resolution_label(1920,1080),"1080p Full HD")
    def test_aspect(self): self.assertEqual(aspect_ratio(1920,1080),"16:9")
    def test_fingerprint(self): self.assertEqual(len(fingerprint(b"abc")["sha256"]),64)
    def test_report(self):
        rep=build_report(analyze_mp4(demo_video_bytes()),analyze_frames(demo_frames()),"demo.mp4")
        self.assertEqual(rep["resolution"],"1080p Full HD"); self.assertIn("gop",rep); self.assertIn("timeline",rep)
    def test_html(self):
        h=report_html(build_report(analyze_mp4(demo_video_bytes()),name="<x>.mp4"))
        self.assertIn("#0A1F44",h); self.assertNotIn("<x>",h)
    def test_cli_demo(self): self.assertEqual(main(["demo"]),0)
    def test_cli_ffmpeg(self): self.assertEqual(main(["ffmpeg","a.mp4"]),0)
    def test_codec_names(self): self.assertEqual(CODEC_NAMES["av01"],"AV1")


class TestExtra(unittest.TestCase):
    def test_mvhd_v1(self):
        import struct as st
        payload=bytes([1,0,0,0])+st.pack(">QQIQ",0,0,600,6000)
        self.assertEqual(decode_box("mvhd",payload)["duration_seconds"],10.0)
    def test_stsz_fixed(self):
        import struct as st
        self.assertEqual(decode_box("stsz",bytes(4)+st.pack(">II",100,10))["total_bytes"],1000)
    def test_hdlr(self):
        self.assertEqual(decode_box("hdlr",bytes(4)+struct.pack(">I",0)+b"text"+bytes(12)+b"Sub\x00")["handler_type"],"text")
    def test_unknown_box(self): self.assertEqual(decode_box("zzzz",b"1234"),{})
    def test_palette_top(self): self.assertLessEqual(len(palette(*demo_frames()[0],top=3)),3)
    def test_empty_frames(self): self.assertEqual(analyze_frames([])["scene_cuts"],[])
    def test_compare_different(self):
        self.assertEqual(compare_videos(["0000000000000000"],["ffffffffffffffff"])["verdict"],"different")
    def test_timeline_empty(self): self.assertEqual(reconstruct_timeline([])["scene_count"],0)
    def test_aspect_none(self): self.assertIsNone(aspect_ratio(0,0))
    def test_res_unknown(self): self.assertEqual(resolution_label(None,None),"unknown")
    def test_res_4k(self): self.assertEqual(resolution_label(3840,2160),"4K UHD")
    def test_bitrate_none(self): self.assertIsNone(estimate_bitrate(100,0))
    def test_gop_empty(self): self.assertEqual(gop_analysis([],10)["keyframes"],[1])
    def test_csv_threshold(self): self.assertEqual(scene_cuts_from_csv("frame,diff\n1,10\n",threshold=5)["cuts"],[1])
    def test_demo_frames_shape(self): self.assertEqual(demo_frames()[0][:2],(32,24))
    def test_sniff_webm(self):
        self.assertEqual(sniff_container(b"\x1a\x45\xdf\xa3webm")["container"],"webm")

if __name__=="__main__": unittest.main()
