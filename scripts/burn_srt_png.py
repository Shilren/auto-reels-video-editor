#!/usr/bin/env python3
import argparse
import re
import shutil
import shlex
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def require_tool(name):
    path = shutil.which(name)
    if path:
        return path
    for directory in ("/opt/homebrew/bin", "/usr/local/bin"):
        candidate = Path(directory) / name
        if candidate.exists():
            return str(candidate)
    raise SystemExit(f"Missing required tool: {name}")


def parse_time(value):
    h, m, rest = value.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_srt(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\s*\n", text.strip())
    entries = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 3:
            continue
        time_line = lines[1]
        if "-->" not in time_line:
            continue
        start, end = [part.strip() for part in time_line.split("-->")]
        caption = " ".join(lines[2:])
        entries.append((parse_time(start), parse_time(end), caption))
    return entries


def wrap_text(draw, text, font, max_width):
    words = text.split()
    lines = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        width = draw.textbbox((0, 0), trial, font=font, stroke_width=4)[2]
        if width <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_centered_lines(draw, lines, font, y, width, stroke_width, fill, stroke_fill, gap):
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font, stroke_width=stroke_width)
        x = (width - (bbox[2] - bbox[0])) // 2
        draw.text(
            (x, y),
            line,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=stroke_fill,
        )
        y += (bbox[3] - bbox[1]) + gap
    return y


def render_title_card(draw, title, width, title_font):
    if not title:
        return
    lines = wrap_text(draw, title, title_font, int(width * 0.72))
    line_heights = [
        draw.textbbox((0, 0), line, font=title_font)[3]
        - draw.textbbox((0, 0), line, font=title_font)[1]
        for line in lines
    ]
    card_w = int(width * 0.76)
    card_h = sum(line_heights) + max(0, len(lines) - 1) * 10 + 44
    card_x = (width - card_w) // 2
    card_y = 245
    draw.rounded_rectangle(
        (card_x, card_y, card_x + card_w, card_y + card_h),
        radius=16,
        fill=(255, 255, 255, 245),
    )
    y = card_y + 22
    for line, line_h in zip(lines, line_heights):
        bbox = draw.textbbox((0, 0), line, font=title_font)
        x = (width - (bbox[2] - bbox[0])) // 2
        draw.text((x, y), line, font=title_font, fill=(0, 0, 0, 255))
        y += line_h + 10


def render_caption(
    text,
    zh_text,
    title,
    output,
    width,
    height,
    font_path,
    zh_font_path,
    font_size,
):
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(font_path, font_size)
    zh_font = ImageFont.truetype(zh_font_path, int(font_size * 0.62))
    title_font = ImageFont.truetype(font_path, 70)
    render_title_card(draw, title, width, title_font)

    en_lines = wrap_text(draw, text, font, int(width * 0.78))
    zh_lines = wrap_text(draw, zh_text, zh_font, int(width * 0.78)) if zh_text else []
    en_heights = [
        draw.textbbox((0, 0), line, font=font, stroke_width=5)[3]
        - draw.textbbox((0, 0), line, font=font, stroke_width=5)[1]
        for line in en_lines
    ]
    zh_heights = [
        draw.textbbox((0, 0), line, font=zh_font, stroke_width=3)[3]
        - draw.textbbox((0, 0), line, font=zh_font, stroke_width=3)[1]
        for line in zh_lines
    ]
    total_h = (
        sum(en_heights)
        + max(0, len(en_lines) - 1) * 10
        + (16 if zh_lines else 0)
        + sum(zh_heights)
        + max(0, len(zh_lines) - 1) * 8
    )
    y = int(height * 0.72) - total_h // 2
    y = render_centered_lines(
        draw,
        en_lines,
        font,
        y,
        width,
        5,
        (255, 255, 255, 255),
        (0, 0, 0, 210),
        10,
    )
    if zh_lines:
        y += 6
        render_centered_lines(
            draw,
            zh_lines,
            zh_font,
            y,
            width,
            3,
            (255, 232, 110, 255),
            (0, 0, 0, 210),
            8,
        )
    image.save(output)


def main():
    parser = argparse.ArgumentParser(description="Burn SRT subtitles using PNG overlays.")
    parser.add_argument("input")
    parser.add_argument("srt")
    parser.add_argument("output")
    parser.add_argument("--zh-srt")
    parser.add_argument("--title", default="")
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--font-size", type=int, default=58)
    parser.add_argument(
        "--font",
        default="/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    )
    parser.add_argument(
        "--zh-font",
        default="/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    )
    parser.add_argument("--workdir", default="work/caption_overlays")
    args = parser.parse_args()

    entries = parse_srt(args.srt)
    zh_entries = parse_srt(args.zh_srt) if args.zh_srt else []
    if not entries:
        raise SystemExit("No subtitle entries found.")

    overlay_dir = Path(args.workdir)
    overlay_dir.mkdir(parents=True, exist_ok=True)
    images = []
    for index, (_, _, caption) in enumerate(entries, start=1):
        path = overlay_dir / f"caption_{index:03}.png"
        zh_caption = zh_entries[index - 1][2] if index - 1 < len(zh_entries) else ""
        render_caption(
            caption,
            zh_caption,
            args.title,
            path,
            args.width,
            args.height,
            args.font,
            args.zh_font,
            args.font_size,
        )
        images.append(path)

    cmd = [require_tool("ffmpeg"), "-y", "-i", args.input]
    for image in images:
        cmd.extend(["-loop", "1", "-i", str(image)])

    chain = []
    current = "[0:v]"
    for index, (start, end, _) in enumerate(entries, start=1):
        out = f"[v{index}]"
        chain.append(
            f"{current}[{index}:v]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'{out}"
        )
        current = out
    filter_complex = ";".join(chain)

    cmd.extend(
        [
            "-filter_complex",
            filter_complex,
            "-map",
            current,
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "copy",
            "-shortest",
            "-movflags",
            "+faststart",
            args.output,
        ]
    )
    print(" ".join(shlex.quote(part) for part in cmd))
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
