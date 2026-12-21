<p align="center"><img src="assets/banner.svg" alt="NorthVideo RE" width="100%"></p>

<h1 align="center">🎬 NorthVideo RE</h1>
<p align="center"><b>Advanced video reverse engineering toolkit — understand how any video you own was made.</b></p>
<p align="center">
<img src="https://img.shields.io/badge/License-MIT-C9A227" alt="MIT">
<img src="https://img.shields.io/badge/CI-GitHub_Actions-0A1F44" alt="CI">
<img src="https://img.shields.io/badge/Version-0.1.0-C9A227" alt="v0.1.0">
<img src="https://img.shields.io/badge/Python-3.11+-0A1F44" alt="Python">
<img src="https://img.shields.io/badge/PRs-Welcome-C9A227" alt="PRs">
</p>

> ⚖️ **Legitimate use only:** analyze videos you own or are licensed to analyze. No DRM/copy-protection bypass, no downloading protected content.

## Why This Exists / কেন
Editors, creators and F-commerce sellers in Bangladesh constantly ask: *ei video-ta kivabe banano?* What codec, fps, GOP, scene pace, color palette, loudness? NorthVideo RE answers offline, dependency-free — no upload, no API key.

## Key Features
- 📦 **Container parsing:** MP4/MOV full box tree (ftyp/moov/mvhd/tkhd/mdhd/hdlr/stts/stsz/stss/stsd), WebM/EBML sniff, AVI RIFF chunks
- 🎞️ **Track analysis:** codec, resolution, fps, duration, bitrate estimation, audio + subtitle track lists
- 🔑 **Keyframe/GOP analysis:** GOP sizes, seek-friendliness, frame index simulation
- ✂️ **Scene-cut detection:** frame-diff on PPM sequences or CSV, edit timeline reconstruction (cuts, transition/speed guesses, pace)
- 🎨 **Color palette per scene**, mean RGB, motion intensity
- 🔊 **Loudness curve** from WAV (RMS dB windows, peak)
- 🖐️ **Perceptual fingerprint:** dHash per frame, duplicate/similar video compare
- 📊 **Reports:** navy/gold HTML dashboard + JSON, Bangla+English labels
- 🛠️ **ffmpeg command generator** — probe/frames/keyframes/audio/scene commands you run yourself

## Architecture
<p align="center"><img src="assets/architecture.svg" alt="Architecture" width="100%"></p>

## Quick Start
```bash
git clone https://github.com/abusamet/northvideo-re
cd northvideo-re
PYTHONPATH=src python3 -m northvideo_re demo
PYTHONPATH=src python3 -m northvideo_re analyze your-video.mp4 --html report.html
PYTHONPATH=src python3 -m northvideo_re ffmpeg your-video.mp4
PYTHONPATH=src python3 -m unittest discover -s tests
```
Not on PyPI — install from git: `pip install git+https://github.com/abusamet/northvideo-re`

## Agentic Prompts & Automation
See [`prompts/system_agent.md`](prompts/system_agent.md) and [`prompts/automation_workflow.md`](prompts/automation_workflow.md).

## Honest Limitations
- Metadata/structure analysis, not a decoder: no actual video decoding; frame analysis works on PPM frames you extract (ffmpeg commands provided).
- Bitrate/fps/transition/speed are estimates/guesses from metadata and frame diffs.
- WebM/AVI support is sniff/chunk level; MP4/MOV is deepest.
- No DRM bypass, no protected-content downloading — by design.

## Roadmap
- Matroska track parsing, MP4 sample table timing maps, loudness LUFS approximation, scene palette export for editors.

## Contributing
PRs welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## License
MIT — Copyright (c) 2026 Abu Samet Ibna Haque
