#!/bin/bash
# 建立兩個環境並下載模型（約 4.5 GB）。需要 Apple 晶片的 Mac 與 uv。
set -euo pipefail; cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "請先安裝 uv：https://docs.astral.sh/uv/"; exit 1; }
[ -d .venv-mlx ] || uv venv -p 3.12 .venv-mlx
[ -d .venv ] || uv venv -p 3.12 .venv
uv pip install -p .venv-mlx/bin/python -r requirements-mlx.txt   # 語音生成與服務
uv pip install -p .venv/bin/python -r requirements-asr.txt       # 念對檢查（Whisper）
[ "${SKIP_MODEL:-}" = 1 ] || [ -f model_base/model.safetensors ] || .venv-mlx/bin/hf download Qwen/Qwen3-TTS-12Hz-1.7B-Base --revision fd4b254389122332181a7c3db7f27e918eec64e3 --local-dir model_base
.venv-mlx/bin/python -m pytest -q tests
echo "完成。啟動：.venv-mlx/bin/python gateway.py，再開 http://127.0.0.1:8770"
