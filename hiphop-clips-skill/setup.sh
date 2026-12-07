#!/bin/sh
set -e
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
CALLER="$(pwd)"
cd "$(dirname "$0")"
SKILL_DIR="$(pwd)"
command -v brew >/dev/null && brew install -q ffmpeg yt-dlp whisper-cpp uv
[ -d .venv311 ] || uv venv -q --python 3.11 .venv311
uv pip install -q --python .venv311/bin/python pillow mediapipe opencv-python-headless chatterbox-tts "setuptools<81"
mkdir -p "$HOME/.cache/whisper" "$HOME/.cache/mediapipe"
[ -f "$HOME/.cache/whisper/ggml-small.en.bin" ] || curl -L -o "$HOME/.cache/whisper/ggml-small.en.bin" \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.en.bin
[ -f "$HOME/.cache/mediapipe/face_landmarker.task" ] || curl -L -o "$HOME/.cache/mediapipe/face_landmarker.task" \
  https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
[ -f "$HOME/.cache/mediapipe/face_detection_yunet_2023mar.onnx" ] || curl -L -o "$HOME/.cache/mediapipe/face_detection_yunet_2023mar.onnx" \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
(cd "$CALLER" && "$SKILL_DIR/.venv311/bin/python" "$SKILL_DIR/scripts/hiffi.py" init)
mkdir -p "$HOME/.claude/skills"
[ -e "$HOME/.claude/skills/hiphop-clips" ] || ln -s "$PWD" "$HOME/.claude/skills/hiphop-clips"
echo "hiphop-clips ready"
