# Auto Reels 视频自动剪辑工具

这是一个本地运行的一键视频处理脚本，用来把口播视频做成 Reels / TikTok / 小红书风格的竖屏成片。

它可以：

- 自动剪掉静音停顿
- 输出 `9:16` 竖屏视频
- 用本地 Whisper 识别英文字幕
- 生成带时间戳的 `.srt` 字幕
- 在顶部添加白底圆角主题卡片
- 在底部添加英文大字幕和可选中文字幕
- 导出可以直接发布的 `.mp4`

这个项目不是完整剪辑软件，而是一个轻量工作流封装：把多个稳定工具串起来，减少手动操作。

## 技术原理

```text
输入 MP4
  -> ffprobe 读取时长、帧率、音视频信息
  -> ffmpeg 检测静音并剪掉停顿
  -> ffmpeg 提取 16 kHz 单声道 WAV 音频
  -> whisper-cpp 把音频转成英文 SRT 字幕
  -> Pillow 把标题和字幕画成透明 PNG 图层
  -> ffmpeg 按时间戳把 PNG 叠加到视频上
  -> 输出 MP4 成片
```

工具分工：

- `ffmpeg`：剪辑、缩放、编码、叠加画面和音频
- `ffprobe`：读取视频元信息
- `whisper-cpp`：本地语音识别
- `Pillow`：把标题和字幕渲染成透明图片
- `SRT`：字幕时间表格式
- `Python`：调度整个流程

## 安装依赖

macOS + Homebrew：

```bash
brew install ffmpeg whisper-cpp
```

Python 图片处理依赖：

```bash
python3 -m pip install Pillow
```

下载 Whisper 模型：

```bash
mkdir -p models
curl -L https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin \
  -o models/ggml-base.bin
```

模型文件较大，不建议提交到 GitHub。

## 快速使用

只生成英文字幕：

```bash
python3 scripts/auto_reels.py /path/to/video.mp4 \
  --title "Relationship Advice: Don't Share Weakness"
```

生成中英双语字幕：

```bash
python3 scripts/auto_reels.py /path/to/video.mp4 \
  --title "Relationship Advice: Don't Share Weakness" \
  --zh-srt /path/to/chinese.srt
```

输出文件：

```text
outputs/<视频名>_reels.mp4
outputs/<视频名>_subtitles.srt
outputs/<视频名>_subtitles.txt
```

## 常用参数

```bash
python3 scripts/auto_reels.py input.mp4 \
  --title "Your Title" \
  --background blur \
  --noise-db -35 \
  --silence-duration 0.45
```

参数说明：

- `--title`：顶部主题卡片文字
- `--zh-srt`：可选中文字幕文件，时间轴最好和英文字幕一致
- `--background blur`：模糊背景 + 居中前景
- `--background fit`：黑边适配竖屏
- `--noise-db`：静音阈值，越低越严格
- `--silence-duration`：多长的静音会被剪掉
- `--verbose`：输出完整调试日志

## 当前限制

- 当前剪掉的是静音停顿，不是语义废话。
- 中文翻译还不是自动生成，需要用 `--zh-srt` 传入。
- 背景替换目前是版式适配，不是人像抠图。
- Whisper 识别准确率取决于音频质量和模型大小。

## 后续方向

- 自动翻译中文字幕
- 根据语义删除口头禅和重复废话
- 根据转写内容自动生成标题
- 根据人脸位置自动调整字幕位置
- 真正的人像抠图和背景替换

## 项目结构

```text
scripts/auto_reels.py      # 一键工作流入口
scripts/auto_edit.py       # 剪静音、转竖屏
scripts/burn_srt_png.py    # 标题和字幕图层渲染
models/                    # 本地 Whisper 模型，git 忽略
outputs/                   # 导出视频，git 忽略
work/                      # 临时文件，git 忽略
```

