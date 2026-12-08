#!/data/data/com.termux/files/usr/bin/bash

MODEL="$HOME/storage/shared/AI/models/Qwen3-1.7B-Q4_K_M.gguf"

if [ ! -f "$MODEL" ]; then
    echo "❌ Model tidak ditemukan:"
    echo "$MODEL"
    exit 1
fi

cd "$HOME/ai-agent" || exit 1

exec python "$HOME/ai-agent/agent.py"
