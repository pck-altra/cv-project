#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
url=http://127.0.0.1:18642/
if curl -fsS "${url}app.js" 2>/dev/null | grep -q 'trackDemo'; then
    open "$url"
    exit 0
fi
if ! command -v llama-server >/dev/null; then
    echo "请先在终端执行 brew install llama.cpp"
    exit 1
fi
mkdir -p .runtime
for prefix in '' mmproj-; do
    file=".runtime/${prefix}SmolVLM.gguf"
    if [[ ! -s "$file" ]]; then
        curl -fL --retry 2 "https://huggingface.co/ggml-org/SmolVLM-500M-Instruct-GGUF/resolve/main/${prefix}SmolVLM-500M-Instruct-Q8_0.gguf" -o "$file.part"
        mv "$file.part" "$file"
    fi
done
if [[ "${NO_BROWSER:-0}" != 1 ]]; then
    (for attempt in {1..60}; do
        if curl -fsS "${url}health" >/dev/null 2>&1; then
            open "$url"
            exit
        fi
        sleep 1
    done) &
fi
echo "打开 $url ，按 Ctrl+C 结束演示"
exec llama-server --offline --host 127.0.0.1 --port 18642 --path web -m .runtime/SmolVLM.gguf --mmproj .runtime/mmproj-SmolVLM.gguf -c 2048 -np 1
