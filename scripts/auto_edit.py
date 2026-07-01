#!/usr/bin/env python3
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(cmd, capture=False):
    if capture:
        return subprocess.run(cmd, check=True, text=True, capture_output=True)
    subprocess.run(cmd, check=True)


def require_tool(name):
    path = shutil.which(name)
    if not path:
        for candidate in (
            Path("/opt/homebrew/bin") / name,
            Path("/usr/local/bin") / name,
        ):
            if candidate.exists():
                return str(candidate)
    if not path:
        raise SystemExit(
            f"Missing required tool: {name}\n"
            "Install ffmpeg first, for example: brew install ffmpeg"
        )
    return path


def probe_media(path):
    result = run(
        [
            require_tool("ffprobe"),
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture=True,
    )
    data = json.loads(result.stdout)
    duration = float(data["format"]["duration"])
    video = next(s for s in data["streams"] if s.get("codec_type") == "video")
    fps_num, fps_den = video.get("avg_frame_rate", "0/1").split("/")
    fps = float(fps_num) / float(fps_den) if float(fps_den) else 0.0
    if fps <= 0:
        fps_num, fps_den = video.get("r_frame_rate", "30/1").split("/")
        fps = float(fps_num) / float(fps_den) if float(fps_den) else 30.0
    has_audio = any(s.get("codec_type") == "audio" for s in data["streams"])
    return {
        "duration": duration,
        "width": int(video["width"]),
        "height": int(video["height"]),
        "fps": fps,
        "has_audio": has_audio,
    }


def detect_silences(input_path, noise_db, silence_duration):
    proc = subprocess.run(
        [
            require_tool("ffmpeg"),
            "-hide_banner",
            "-i",
            str(input_path),
            "-af",
            f"silencedetect=n={noise_db}dB:d={silence_duration}",
            "-f",
            "null",
            "-",
        ],
        text=True,
        capture_output=True,
    )
    text = proc.stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", text)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", text)]
    return list(zip(starts, ends))


def speech_segments(duration, silences, pad, min_segment, min_gap):
    cursor = 0.0
    segments = []
    for start, end in silences:
        if start > cursor:
            segments.append((max(0.0, cursor - pad), min(duration, start + pad)))
        cursor = max(cursor, end)
    if cursor < duration:
        segments.append((max(0.0, cursor - pad), duration))

    cleaned = []
    for start, end in segments:
        if end - start >= min_segment:
            cleaned.append((start, end))
    if not cleaned:
        return [(0.0, duration)]

    merged = [cleaned[0]]
    for start, end in cleaned[1:]:
        prev_start, prev_end = merged[-1]
        if start - prev_end <= min_gap:
            merged[-1] = (prev_start, end)
        else:
            merged.append((start, end))
    return merged


def ffmpeg_between_expr(segments):
    return "+".join(f"between(t\\,{s:.3f}\\,{e:.3f})" for s, e in segments)


def ass_color(hex_color):
    value = hex_color.strip().lstrip("#")
    if len(value) != 6:
        raise ValueError("Subtitle color must be a 6-digit hex value, like #FFFFFF")
    rr, gg, bb = value[0:2], value[2:4], value[4:6]
    return f"&H00{bb}{gg}{rr}"


def srt_timestamp(seconds):
    ms = int(round(seconds * 1000))
    h = ms // 3_600_000
    ms %= 3_600_000
    m = ms // 60_000
    ms %= 60_000
    s = ms // 1000
    ms %= 1000
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def split_text(text, max_chars):
    words = re.split(r"(\s+)", text.strip())
    chunks = []
    current = ""
    for token in words:
        if not token:
            continue
        if len(current) + len(token) > max_chars and current.strip():
            chunks.append(current.strip())
            current = token
        else:
            current += token
    if current.strip():
        chunks.append(current.strip())
    return chunks or []


def make_srt_from_transcript(transcript_path, output_path, total_duration):
    text = Path(transcript_path).read_text(encoding="utf-8").strip()
    chunks = split_text(text, 22)
    if not chunks:
        return None

    per = total_duration / len(chunks)
    lines = []
    for index, chunk in enumerate(chunks, start=1):
        start = (index - 1) * per
        end = min(total_duration, index * per)
        lines.append(str(index))
        lines.append(f"{srt_timestamp(start)} --> {srt_timestamp(end)}")
        lines.append(chunk)
        lines.append("")
    Path(output_path).write_text("\n".join(lines), encoding="utf-8")
    return output_path


def copy_srt(input_path, output_path):
    text = Path(input_path).read_text(encoding="utf-8")
    Path(output_path).write_text(text, encoding="utf-8")
    return output_path


def build_filter(segments, has_audio, fps, mode, srt_path, subtitle_color):
    select_expr = ffmpeg_between_expr(segments)
    parts = [
        f"[0:v]select='{select_expr}',setpts=N/({fps:.6f}*TB)[vcut]",
    ]
    if mode == "blur":
        parts.extend(
            [
                "[vcut]split=2[vbgsrc][vfgsrc]",
                "[vbgsrc]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,boxblur=28:2[bg]",
                "[vfgsrc]scale=1080:1920:force_original_aspect_ratio=decrease[fg]",
                "[bg][fg]overlay=(W-w)/2:(H-h)/2[vbase]",
            ]
        )
    elif mode == "fit":
        parts.append(
            "[vcut]scale=1080:1920:force_original_aspect_ratio=decrease,"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=black[vbase]"
        )
    else:
        raise ValueError(f"Unknown mode: {mode}")

    if srt_path:
        srt = str(srt_path).replace("\\", "\\\\").replace(":", "\\:")
        style = (
            "FontName=Arial,"
            "FontSize=62,"
            f"PrimaryColour={ass_color(subtitle_color)},"
            "OutlineColour=&H80000000,"
            "BorderStyle=1,"
            "Outline=4,"
            "Shadow=1,"
            "Alignment=2,"
            "MarginV=210"
        )
        parts.append(f"[vbase]subtitles='{srt}':force_style='{style}'[vout]")
    else:
        parts.append("[vbase]copy[vout]")

    if has_audio:
        parts.append(f"[0:a]aselect='{select_expr}',asetpts=N/SR/TB[aout]")
    return ";".join(parts)


def render(input_path, output_path, args, srt_path=None):
    info = probe_media(input_path)
    if not info["has_audio"]:
        segments = [(0.0, info["duration"])]
    else:
        silences = detect_silences(input_path, args.noise_db, args.silence_duration)
        segments = speech_segments(
            info["duration"],
            silences,
            args.pad,
            args.min_segment,
            args.min_gap,
        )

    filter_complex = build_filter(
        segments,
        info["has_audio"],
        info["fps"],
        args.background,
        srt_path,
        args.subtitle_color,
    )
    cmd = [
        require_tool("ffmpeg"),
        "-y",
        "-i",
        str(input_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
    ]
    if info["has_audio"]:
        cmd.extend(["-map", "[aout]"])
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
        ]
    )
    if info["has_audio"]:
        cmd.extend(["-c:a", "aac", "-b:a", "160k"])
    cmd.extend(["-movflags", "+faststart", str(output_path)])
    run(cmd)
    return segments, info


def main():
    parser = argparse.ArgumentParser(
        description="Auto edit talking-head videos: remove silent gaps, format 9:16, and optionally burn subtitles."
    )
    parser.add_argument("input", help="Input video file")
    parser.add_argument("-o", "--output", default="outputs/edited_video.mp4")
    parser.add_argument("--background", choices=["blur", "fit"], default="blur")
    parser.add_argument("--srt", help="Existing .srt subtitle file to burn in")
    parser.add_argument("--transcript", help="Plain text transcript to turn into timed subtitles")
    parser.add_argument("--subtitle-color", default="#FFFFFF")
    parser.add_argument("--noise-db", type=float, default=-35)
    parser.add_argument("--silence-duration", type=float, default=0.45)
    parser.add_argument("--pad", type=float, default=0.08)
    parser.add_argument("--min-segment", type=float, default=0.25)
    parser.add_argument("--min-gap", type=float, default=0.18)
    args = parser.parse_args()

    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_srt = None
        if args.srt:
            tmp_srt = copy_srt(args.srt, Path(tmpdir) / "captions.srt")
        elif args.transcript:
            duration = probe_media(input_path)["duration"]
            tmp_srt = make_srt_from_transcript(
                args.transcript,
                Path(tmpdir) / "captions.srt",
                duration,
            )

        segments, info = render(input_path, output_path, args, tmp_srt)

    kept = sum(end - start for start, end in segments)
    removed = max(0.0, info["duration"] - kept)
    print(json.dumps(
        {
            "input": str(input_path),
            "output": str(output_path),
            "original_seconds": round(info["duration"], 2),
            "edited_seconds": round(kept, 2),
            "removed_seconds": round(removed, 2),
            "segments": [[round(s, 2), round(e, 2)] for s, e in segments],
        },
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
