#!/usr/bin/env python3
"""
测试 sync_chat 的完整功能：新增/修改/删除文件
"""
import os
import sys
import tempfile
import shutil
from pathlib import Path
from datetime import datetime

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(PLUGIN_DIR))

from dotenv import load_dotenv
load_dotenv('/home/bot/.openclaw/workspace-arona/.env')

from memory_manager import MemoryManager


def test_sync_operations():
    """测试同步的各种操作"""
    # 使用系统临时目录
    test_dir = tempfile.mkdtemp(prefix="memory_test_")
    db_dir = tempfile.mkdtemp(prefix="lancedb_test_")
    
    chat_id = 'group:test123'
    chat_dir = Path(test_dir) / chat_id
    chat_dir.mkdir(parents=True)

    manager = MemoryManager(db_path=db_dir, memory_path=test_dir)

    try:
        print('=' * 60)
        print('测试 sync_chat 完整流程')
        print('=' * 60)
        print()

        # ========== 测试 1: 新增文件 ==========
        print('=== 1. 新增文件 ===')

        # 创建两个文件
        (chat_dir / '2026-03-10.md').write_text("""# 2026-03-10 测试记忆
## 今日概况
今天测试新增功能
## 重要事件
- 事件 A 发生了
""")
        (chat_dir / '2026-03-11.md').write_text("""# 2026-03-11 测试记忆
## 今日概况
继续测试
""")

        stats = manager.sync_chat(chat_id)
        print(f'结果: {stats}')
        assert stats['added'] == 2, f"应该新增 2 个文件，实际: {stats['added']}"
        assert stats['unchanged'] == 0
        print('✅ 新增测试通过')
        print()

        # ========== 测试 2: 无变化 ==========
        print('=== 2. 无变化（再次同步）===')
        stats = manager.sync_chat(chat_id)
        print(f'结果: {stats}')
        assert stats['added'] == 0
        assert stats['updated'] == 0
        assert stats['unchanged'] == 2
        print('✅ 无变化测试通过')
        print()

        # ========== 测试 3: 修改文件 ==========
        print('=== 3. 修改文件 ===')

        # 修改一个文件
        (chat_dir / '2026-03-10.md').write_text("""# 2026-03-10 测试记忆（已修改）
## 今日概况
今天测试修改功能
## 重要事件
- 事件 A 发生了
- 事件 B 也发生了（新增内容）
""")

        stats = manager.sync_chat(chat_id)
        print(f'结果: {stats}')
        assert stats['updated'] == 1, f"应该更新 1 个文件，实际: {stats['updated']}"
        assert stats['unchanged'] == 1
        print('✅ 修改测试通过')
        print()

        # ========== 测试 4: 新增 + 修改 ==========
        print('=== 4. 同时新增和修改 ===')

        # 新增一个文件
        (chat_dir / '2026-03-12.md').write_text("""# 2026-03-12 测试记忆
## 今日概况
第三个文件
""")
        # 修改另一个文件
        (chat_dir / '2026-03-11.md').write_text("""# 2026-03-11 测试记忆（已修改）
## 今日概况
这个文件被修改了
## 新增内容
一些新内容
""")

        stats = manager.sync_chat(chat_id)
        print(f'结果: {stats}')
        assert stats['added'] == 1
        assert stats['updated'] == 1
        assert stats['unchanged'] == 1
        print('✅ 新增+修改测试通过')
        print()

        # ========== 测试 5: 删除文件 ==========
        print('=== 5. 删除文件 ===')

        # 删除一个文件
        (chat_dir / '2026-03-12.md').unlink()

        stats = manager.sync_chat(chat_id)
        print(f'结果: {stats}')
        assert stats['deleted'] == 1, f"应该删除 1 个文件，实际: {stats['deleted']}"
        print('✅ 删除测试通过')
        print()

        # ========== 测试 6: 搜索验证 ==========
        print('=== 6. 搜索验证 ===')

        # 搜索修改后的内容
        results = manager.search(chat_id, '事件 B', limit=3)
        print(f'搜索 "事件 B": 找到 {len(results)} 条结果')
        for chunk, score in results:
            print(f'  [{chunk.source_date}] {chunk.section_title}: {score:.3f}')
        assert len(results) > 0, "应该能搜索到修改后的内容"
        print('✅ 搜索测试通过')
        print()

        print()
        print('=' * 60)
        print('所有测试通过!')
        print('=' * 60)

    finally:
        # ========== 清理 ==========
        print('\n=== 清理测试数据 ===')
        shutil.rmtree(test_dir, ignore_errors=True)
        shutil.rmtree(db_dir, ignore_errors=True)
        print('✅ 清理完成')


if __name__ == '__main__':
    test_sync_operations()
