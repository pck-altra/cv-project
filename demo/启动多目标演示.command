#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
url=http://127.0.0.1:18643
if curl -fsS --max-time 2 "$url/health" 2>/dev/null | grep -q '"studio": true'; then
    if [[ "${NO_BROWSER:-0}" != 1 ]]; then open "$url"; fi
    exit 0
fi
if ! command -v llama-server >/dev/null; then
    echo "需要先安装 llama.cpp，请执行 brew install llama.cpp"
    exit 1
fi
mkdir -p .runtime
if [[ ! -x .runtime/vision/bin/python ]] || ! .runtime/vision/bin/python -c "import cv2, onnxruntime, scipy" 2>/dev/null; then
    if ! command -v uv >/dev/null; then
        echo "请执行 brew install uv 后重新启动"
        exit 1
    fi
    uv venv --python 3.13 --allow-existing .runtime/vision
    uv pip install --python .runtime/vision/bin/python -r requirements.txt
fi
fetch_model() {
    local file=".runtime/$1" remote="$2" hash="$3"
    if [[ -f "$file" ]] && echo "$hash  $file" | shasum -a 256 --check --status; then
        return
    fi
    echo "正在下载 $1"
    curl -fL --retry 5 --retry-all-errors -C - "$remote" -o "$file.part"
    if ! echo "$hash  $file.part" | shasum -a 256 --check --status; then
        mv "$file.part" "$file.incomplete"
        echo "下载内容未通过校验，请重新启动。"
        exit 1
    fi
    mv "$file.part" "$file"
}
qwen=https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF/resolve/main
fetch_model Qwen3VL-2B-Instruct-Q4_K_M.gguf "$qwen/Qwen3VL-2B-Instruct-Q4_K_M.gguf" 089d75c52f4b7ffc56ba998ffc50aae89fcafc755f9e7208aacca281dca6c2ae
fetch_model mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf "$qwen/mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf" f9a68fabba69c3b81e153367b2c7521030b0fa8bb0de400c9599c8e6725f9c82
fetch_model yolov10n.onnx https://huggingface.co/onnx-community/yolov10n/resolve/main/onnx/model.onnx a77dd863933f184a19e84361c64b788228a7c7dacc2c78939239a96ad3efca3b
exec .runtime/vision/bin/python -B server.py
