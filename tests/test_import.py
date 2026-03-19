#!/usr/bin/env python3
"""
测试完整的同步流程：memory 目录 -> LanceDB
"""
import os
import sys
import tempfile
import shutil
from pathlib import Path

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(PLUGIN_DIR))

from dotenv import load_dotenv
load_dotenv('/home/bot/.openclaw/workspace-arona/.env')

from memory_manager.manager import MemoryManager
from memory_manager.embeddings import EmbeddingService


def test_sync():
    print('=' * 60)
    print('测试 Memory Manager 同步流程')
    print('=' * 60)
    print()

    # 使用临时目录
    test_dir = tempfile.mkdtemp(prefix="memory_test_")
    db_dir = tempfile.mkdtemp(prefix="lancedb_test_")
    
    try:
        # 创建测试聊天目录
        chat_id = 'group:test123'
        chat_dir = Path(test_dir) / chat_id
        chat_dir.mkdir(parents=True)
        
        # 创建测试文件
        (chat_dir / '2026-03-10.md').write_text("""# 2026-03-10 测试记忆
## 今日概况
今天测试同步功能
## 重要事件
- 讨论了人工智能和机器学习
""")
        (chat_dir / '2026-03-11.md').write_text("""# 2026-03-11 测试记忆
## 今日概况
继续测试
## 弗洛里迪
- 弗洛里迪的信息伦理学
""")

        # 1. 初始化 Manager
        print('=== 1. 初始化 MemoryManager ===')
        manager = MemoryManager(db_path=db_dir, memory_path=test_dir)
        print(f'数据库路径: {manager.db_path}')
        print(f'记忆路径: {manager.memory_path}')
        print(f'向量维度: {manager.embedding_dim}')
        print(f'表: {manager.db.table_names()}')
        print()

        # 2. 查看可用的 chat 目录
        print('=== 2. 可用的聊天目录 ===')
        for d in sorted(Path(test_dir).iterdir()):
            if d.is_dir() and not d.name.startswith('.'):
                files = list(d.glob('????-??-??.md'))
                print(f'  {d.name}: {len(files)} 个会话文件')
        print()

        # 3. 同步聊天
        print(f'=== 3. 同步聊天 {chat_id} ===')
        stats = manager.sync_chat(chat_id)
        print(f'\n结果: {stats}')
        print()

        # 4. 查看数据库统计
        print('=== 4. 数据库统计 ===')
        table = manager.db.open_table(manager.TABLE_CHUNKS)
        df = table.to_pandas()
        print(f'总 chunks: {len(df)}')

        if len(df) > 0:
            print('\n按 chat_id 分布:')
            for cid, count in df.groupby('chat_id').size().items():
                print(f'  {cid}: {count} chunks')

            print('\n按 source_type 分布:')
            for source_type, count in df.groupby('source_type').size().items():
                print(f'  {source_type}: {count} chunks')
        print()

        # 5. 测试搜索
        print('=== 5. 测试语义搜索 ===')
        queries = [
            '人工智能',
            '弗洛里迪',
        ]

        for query in queries:
            print(f'\n查询: "{query}"')
            results = manager.search(chat_id, query, limit=3)
            for i, (chunk, score) in enumerate(results):
                print(f'  [{i+1}] score={score:.4f}')
                print(f'      日期: {chunk.source_date}')
                print(f'      标题: {chunk.section_title}')
                print(f'      内容: {chunk.content[:80]}...')

        print()
        print('=' * 60)
        print('测试完成!')
        print('=' * 60)
    
    finally:
        # 清理临时目录
        shutil.rmtree(test_dir, ignore_errors=True)
        shutil.rmtree(db_dir, ignore_errors=True)


if __name__ == '__main__':
    test_sync()
