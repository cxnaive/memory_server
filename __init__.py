# Memory Manager Plugin with LanceDB
"""
Memory management system using LanceDB for semantic search.

Pipeline: 读取 → 切分 → 向量化 → 存储

Usage:
    from memory_manager import MemoryManager

    manager = MemoryManager(db_path="./lancedb", memory_path="./memory")

    # Sync chat memories (增量同步)
    stats = manager.sync_chat("group:1070573670")

    # Search memories
    results = manager.search("group:1070573670", "谁是邪恶的")
    for chunk, score in results:
        print(f"[{chunk.source_date}] {chunk.section_title}: {chunk.content[:100]}")

HTTP Server:
    python -m memory_manager.run_server

    # API Endpoints:
    #   GET  /health              - 健康检查
    #   GET  /search              - 语义搜索
    #   GET  /chats               - 列出所有聊天
    #   GET  /stats               - 统计信息
    #   POST /sync                - 手动同步
"""

from .manager import MemoryManager
from .models import MemoryChunk, LongTermMemory, Knowledge
from .chunker import MarkdownChunker
from .embeddings import EmbeddingService

__all__ = [
    "MemoryManager",
    "MemoryChunk",
    "LongTermMemory",
    "Knowledge",
    "MarkdownChunker",
    "EmbeddingService",
]
