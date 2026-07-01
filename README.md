# Auto Reels Video Editor

> 中文用户 / Chinese readers: [点这里查看中文版说明 README.zh-CN.md](./README.zh-CN.md)
>
> 如果你只是想快速上手，请先看中文版文档，里面有安装、运行命令和常见参数说明。

One-command local video workflow for creating Reels/TikTok-style talking-head videos.

It can:

- cut silent gaps from a raw video
- convert the result to vertical `9:16`
- transcribe speech with local Whisper
- generate timed `.srt` subtitles
- add a white rounded title card at the top
- burn large English captions and optional Chinese captions into the video
- export a ready-to-post `.mp4`

This project is intentionally small. It is a workflow wrapper around proven tools instead of a full video editor UI.

## How It Works

```text
Input MP4
  -> ffprobe reads duration, frame rate, audio/video metadata
  -> ffmpeg detects silence and cuts the video
  -> ffmpeg exports 16 kHz mono WAV audio
  -> whisper-cpp transcribes the WAV into English SRT
  -> Pillow renders title/caption overlays as transparent PNGs
  -> ffmpeg overlays PNGs on the video by timestamp
  -> Output MP4
```

Tool roles:

- `ffmpeg`: edits, scales, encodes, and overlays video/audio
- `ffprobe`: inspects video metadata
- `whisper-cpp`: local speech-to-text
- `Pillow`: renders styled text into transparent PNG overlays
- `SRT`: subtitle timing format
- `Python`: coordinates the full workflow

## Requirements

macOS with Homebrew:

```bash
brew install ffmpeg whisper-cpp
```

Python dependency:

```bash
python3 -m pip install Pillow
```

Whisper model:

```bash
mkdir -p models
curl -L https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin \
  -o models/ggml-base.bin
```

The model is not committed to GitHub because it is large.

## Quick Start

English captions only:

```bash
python3 scripts/auto_reels.py /path/to/video.mp4 \
  --title "Relationship Advice: Don't Share Weakness"
```

Bilingual captions:

```bash
python3 scripts/auto_reels.py /path/to/video.mp4 \
  --title "Relationship Advice: Don't Share Weakness" \
  --zh-srt /path/to/chinese.srt
```

Output:

```text
outputs/<video-name>_reels.mp4
outputs/<video-name>_subtitles.srt
outputs/<video-name>_subtitles.txt
```

## Common Options

```bash
python3 scripts/auto_reels.py input.mp4 \
  --title "Your Title" \
  --background blur \
  --noise-db -35 \
  --silence-duration 0.45
```

Useful options:

- `--title`: top card text
- `--zh-srt`: optional Chinese subtitles matched to the English SRT timing
- `--background blur`: blurred full-screen background with fitted foreground
- `--background fit`: black padded vertical fit
- `--noise-db`: silence threshold; lower means stricter silence detection
- `--silence-duration`: minimum silent duration to cut
- `--verbose`: print full tool logs for debugging

## Current Limits

- It removes silent gaps, not semantic filler words.
- Chinese translation is not automatic yet; pass a Chinese `.srt` with `--zh-srt`.
- Background replacement is currently layout-based, not person segmentation.
- Whisper accuracy depends on audio quality and model size.

## Roadmap

- automatic Chinese translation
- semantic filler-word removal
- title generation from transcript
- face-aware caption placement
- real person cutout / background replacement

## Repository Layout

```text
scripts/auto_reels.py      # one-command workflow
scripts/auto_edit.py       # silence cutting and vertical video rendering
scripts/burn_srt_png.py    # title/caption overlay renderer
models/                    # local Whisper models, ignored by git
outputs/                   # generated videos, ignored by git
work/                      # temporary files, ignored by git
```
