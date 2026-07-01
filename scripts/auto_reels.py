#!/usr/bin/env python3
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
DEFAULT_MODEL = PROJECT_ROOT / "models" / "ggml-base.bin"
PYTHON_WITH_PIL = Path(
    "/Users/ciren/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
)


def require_tool(name):
    path = shutil.which(name)
    if path:
        return path
    for directory in ("/opt/homebrew/bin", "/usr/local/bin"):
        candidate = Path(directory) / name
        if candidate.exists():
            return str(candidate)
    raise SystemExit(f"Missing required tool: {name}")


def run(cmd, verbose=False):
    print("+ " + " ".join(str(part) for part in cmd[:4]) + (" ..." if len(cmd) > 4 else ""))
    if verbose:
        subprocess.run(cmd, check=True)
        return
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode != 0:
        if proc.stdout:
            print(proc.stdout)
        if proc.stderr:
            print(proc.stderr, file=sys.stderr)
        raise subprocess.CalledProcessError(proc.returncode, cmd)


def safe_stem(path):
    return Path(path).stem.replace(" ", "_")


def ensure_model(path):
    if not path.exists():
        raise SystemExit(
            f"Missing Whisper model: {path}\n"
            "Download once with:\n"
            "mkdir -p models\n"
            "curl -L https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin "
            "-o models/ggml-base.bin"
        )


def extract_wav(input_video, wav_path):
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    run(
        [
            require_tool("ffmpeg"),
            "-y",
            "-i",
            input_video,
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(wav_path),
        ]
    )


def transcribe(wav_path, output_base, model_path, language):
    ensure_model(model_path)
    run(
        [
            require_tool("whisper-cli"),
            "--no-gpu",
            "-m",
            str(model_path),
            "-f",
            str(wav_path),
            "-l",
            language,
            "-ml",
            "38",
            "-sow",
            "-osrt",
            "-otxt",
            "-of",
            str(output_base),
        ]
    )
    return Path(f"{output_base}.srt")


def pick_python_for_pillow():
    if PYTHON_WITH_PIL.exists():
        return str(PYTHON_WITH_PIL)
    return sys.executable


def main():
    parser = argparse.ArgumentParser(
        description="One-command Reels style video pipeline: cut silence, transcribe, and burn title/subtitles."
    )
    parser.add_argument("input", help="Input video file")
    parser.add_argument("--title", default="", help="Top title card text")
    parser.add_argument("--zh-srt", help="Optional Chinese SRT for bilingual subtitles")
    parser.add_argument("--output-dir", default=str(PROJECT_ROOT / "outputs"))
    parser.add_argument("--model", default=str(DEFAULT_MODEL))
    parser.add_argument("--language", default="auto")
    parser.add_argument("--background", choices=["blur", "fit"], default="blur")
    parser.add_argument("--noise-db", type=float, default=-35)
    parser.add_argument("--silence-duration", type=float, default=0.45)
    parser.add_argument("--keep-edited", action="store_true")
    parser.add_argument("--verbose", action="store_true", help="Print full tool logs")
    args = parser.parse_args()

    input_path = Path(args.input).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir = PROJECT_ROOT / "work" / "auto_reels" / safe_stem(input_path)
    work_dir.mkdir(parents=True, exist_ok=True)

    stem = safe_stem(input_path)
    edited_video = work_dir / f"{stem}_edited.mp4"
    wav_path = work_dir / f"{stem}_edited.wav"
    subtitle_base = output_dir / f"{stem}_subtitles"
    final_video = output_dir / f"{stem}_reels.mp4"

    auto_edit_cmd = [
        sys.executable,
        str(SCRIPT_DIR / "auto_edit.py"),
        str(input_path),
        "-o",
        str(edited_video),
        "--background",
        args.background,
        "--noise-db",
        str(args.noise_db),
        "--silence-duration",
        str(args.silence_duration),
    ]
    run(auto_edit_cmd, args.verbose)
    extract_wav(str(edited_video), wav_path)
    en_srt = transcribe(wav_path, subtitle_base, Path(args.model).expanduser(), args.language)

    burn_cmd = [
        pick_python_for_pillow(),
        str(SCRIPT_DIR / "burn_srt_png.py"),
        str(edited_video),
        str(en_srt),
        str(final_video),
        "--title",
        args.title,
        "--workdir",
        str(work_dir / "overlays"),
    ]
    if args.zh_srt:
        burn_cmd.extend(["--zh-srt", str(Path(args.zh_srt).expanduser().resolve())])
    run(burn_cmd)

    if args.keep_edited:
        keep_path = output_dir / f"{stem}_edited.mp4"
        run(
            [require_tool("ffmpeg"), "-y", "-i", str(edited_video), "-c", "copy", str(keep_path)],
            args.verbose,
        )

    result = {
        "input": str(input_path),
        "output": str(final_video),
        "english_srt": str(en_srt),
        "zh_srt": str(Path(args.zh_srt).expanduser().resolve()) if args.zh_srt else None,
        "title": args.title,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
