#!/bin/sh
# 容器入口：RAG 索引为空时先构建，再以单进程启动后端。
# 必须单进程：APScheduler 在 lifespan 里启动，多进程会重复扫描告警、重复建单。
set -e

CHROMA_DIR=/app/chroma_data

if [ ! -d "$CHROMA_DIR" ] || [ -z "$(ls -A "$CHROMA_DIR" 2>/dev/null)" ]; then
    echo "[entrypoint] RAG 索引为空，开始构建..."
    if ! python -m app.rag.build_index --reset; then
        # 索引可选：构建失败不阻塞服务启动，/health 与日志会暴露 RAG 不可用
        echo "[entrypoint] 警告：RAG 索引构建失败，继续启动（问答将缺少知识库依据）"
    fi
fi

exec python -m app.main
