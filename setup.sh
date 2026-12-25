#!/bin/bash
# 建立兩個環境並下載模型（約 7 GB，另有聽寫模型約 1.6 GB 會在第一次使用時下載）。需要 Apple 晶片的 Mac 與 uv。
set -euo pipefail; cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "請先安裝 uv：https://docs.astral.sh/uv/"; exit 1; }
[ -d .venv-mlx ] || uv venv -p 3.12 .venv-mlx
[ -d .venv ] || uv venv -p 3.12 .venv
uv pip install -p .venv-mlx/bin/python -r requirements-mlx.txt   # 語音生成與服務
uv pip install -p .venv/bin/python -r requirements-asr.txt       # 念對檢查（Whisper）
[ "${SKIP_MODEL:-}" = 1 ] || [ -f model_base/model.safetensors ] || .venv-mlx/bin/hf download Qwen/Qwen3-TTS-12Hz-1.7B-Base --revision fd4b254389122332181a7c3db7f27e918eec64e3 --local-dir model_base
if [ "${SKIP_MODEL:-}" != 1 ]; then      # 第二版：人聲偵測、語氣、對話模型
  .venv-mlx/bin/hf download mlx-community/silero-vad --revision 7bc17f22 --local-dir models/silero-vad
  .venv-mlx/bin/hf download mlx-community/smart-turn-v3 --revision 74af1538 --local-dir models/smart-turn
  .venv-mlx/bin/hf download mlx-community/Qwen3-4B-4bit --revision 4dcb3d10 --local-dir models/qwen3-4b
fi
.venv-mlx/bin/python -m pytest -q tests
echo "完成。啟動：.venv-mlx/bin/python gateway.py，再開 http://127.0.0.1:8770；要用麥克風對話就改跑 talk.py，開 http://127.0.0.1:8771"
