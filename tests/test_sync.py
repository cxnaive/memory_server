#!/usr/bin/env python3
"""
测试同步功能。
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

from memory_manager import MemoryManager


def test_sync():
    print('=' * 60)
    print('测试 sync_chat 同步功能')
    print('=' * 60)
    print()

    # 使用临时目录
    test_dir = tempfile.mkdtemp(prefix="memory_test_")
    db_dir = tempfile.mkdtemp(prefix="lancedb_test_")
    
    try:
        # 创建测试聊天目录
        chat_id = 'group:test_sync'
        chat_dir = Path(test_dir) / chat_id
        chat_dir.mkdir(parents=True)
        
        # 创建测试文件
        (chat_dir / '2026-03-10.md').write_text("""# 2026-03-10 测试
## 今日概况
测试同步功能
## 重要事件
- 事件 A 发生了
""")
        
        manager = MemoryManager(db_path=db_dir, memory_path=test_dir)

        # 第一次同步（全部导入）
        print('=== 第一次同步 ===')
        stats = manager.sync_chat(chat_id)
        print(f'\n结果: {stats}')
        assert stats['added'] == 1, f"应该新增 1 个文件，实际: {stats['added']}"
        print()

        # 查看状态
        print('=== 查看状态 ===')
        states = manager._load_file_states(chat_id)
        print(f'已记录 {len(states)} 个文件状态')
        for path, mtime in list(states.items())[:3]:
            print(f'  {Path(path).name}: {mtime}')
        print()

        # 第二次同步（应该全部 unchanged）
        print('=== 第二次同步（无变化）===')
        stats = manager.sync_chat(chat_id)
        print(f'\n结果: {stats}')
        assert stats['unchanged'] == 1, f"应该 1 个文件不变，实际: {stats['unchanged']}"
        print()

        # 测试搜索
        print('=== 测试搜索 ===')
        results = manager.search(chat_id, '事件', limit=3)
        for chunk, score in results:
            print(f'  [{chunk.source_date}] {chunk.section_title}: {score:.3f}')
        assert len(results) > 0, "应该能搜索到内容"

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
