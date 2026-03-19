#!/usr/bin/env python3
"""
测试 Embedding 和 Chunker 模块。
"""
import os
import sys

# 设置路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir('/home/bot/.openclaw/workspace-arona')

# 加载环境变量
from dotenv import load_dotenv
load_dotenv('/home/bot/.openclaw/workspace-arona/.env')

from embeddings import EmbeddingService
from chunker import MarkdownChunker


def test_config():
    """测试配置加载"""
    print('=== 1. 配置测试 ===')
    print(f'EMBEDDING_PROVIDER: {os.getenv("EMBEDDING_PROVIDER")}')
    print(f'EMBEDDING_MODEL: {os.getenv("EMBEDDING_MODEL")}')
    print(f'EMBEDDING_BASE_URL: {os.getenv("EMBEDDING_BASE_URL")}')
    print(f'EMBEDDING_DIMENSION: {os.getenv("EMBEDDING_DIMENSION")}')
    print()


def test_embedding_service():
    """测试 EmbeddingService"""
    print('=== 2. EmbeddingService 测试 ===')
    service = EmbeddingService()

    print(f'Provider: {service.provider}')
    print(f'Model: {service.model}')
    print(f'Base URL: {service.base_url}')
    print(f'Dimension: {service.dimension}')
    print()

    # 检查 API Key
    if service.provider == 'openai':
        print(f'API Key: {service.api_key[:15]}... ({len(service.api_key)} chars)')
    print()

    # 单个文本
    text = '北风哥哥是第一邪恶，Spring是Yummy教教主'
    print(f'测试文本: {text}')
    embedding = service.embed(text)
    print(f'向量长度: {len(embedding)}')
    print(f'向量前5个: {embedding[:5]}')
    print()

    # 批量
    texts = ['今天天气很好', '玩游戏原神', 'Spring喜欢弹钢琴']
    print(f'批量测试: {texts}')
    embeddings = service.embed_batch(texts)
    print(f'批量数量: {len(embeddings)}')
    for i, emb in enumerate(embeddings):
        print(f'  [{i}] 长度={len(emb)}, 范围=[{min(emb):.4f}, {max(emb):.4f}]')
    print()


def test_chunker():
    """测试 MarkdownChunker"""
    print('=== 3. MarkdownChunker 测试 ===')

    # 测试内容
    content = """# 2026-03-12 群聊记忆

## 今日概况
凌晨深度学术讨论，围绕弗洛里迪展开～

## 凌晨时段重要事件

### Luciano Floridi 深度学术讨论
**Spring同学发起，老师深入追问:**

1. 弗洛里迪是信息哲学创始人
2. 牛津大学信息哲学与伦理学教授

## 在线成员
- 老师（哈基X）
- Spring（小春）
- 北风哥哥
"""

    chunker = MarkdownChunker()
    metadata = {
        'chat_id': 'group:1070573670',
        'source_file': '2026-03-12.md',
        'source_date': '2026-03-12',
    }

    result = chunker.chunk(content, metadata)
    print(f'Chunk 数量: {len(result.chunks)}')
    print()

    for i, (chunk, meta) in enumerate(zip(result.chunks, result.metadatas)):
        print(f'--- Chunk {i+1} ---')
        print(f'标题: {meta.get("section_title", "(无)")}')
        print(f'内容 ({len(chunk)} 字符):')
        print(chunk[:200] + ('...' if len(chunk) > 200 else ''))
        print()


def test_real_file():
    """测试真实文件"""
    print('=== 4. 真实文件测试 ===')

    file_path = '/home/bot/.openclaw/workspace-arona/memory/group:1070573670/2026-03-12.md'

    if not os.path.exists(file_path):
        print(f'文件不存在: {file_path}')
        return

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    print(f'文件: {file_path}')
    print(f'内容长度: {len(content)} 字符')

    # 切分
    chunker = MarkdownChunker()
    metadata = {
        'chat_id': 'group:1070573670',
        'source_file': file_path,
        'source_date': '2026-03-12',
    }
    result = chunker.chunk(content, metadata)

    print(f'Chunk 数量: {len(result.chunks)}')
    print()

    # 显示 chunks
    for i, (chunk, meta) in enumerate(zip(result.chunks, result.metadatas)):
        title = meta.get('section_title', '(无标题)')
        print(f'[{i+1}] {title} ({len(chunk)} 字符)')

    print()

    # 向量化
    print('向量化测试...')
    service = EmbeddingService()
    embeddings = service.embed_batch(result.chunks[:3])  # 只测试前3个
    print(f'成功向量化 {len(embeddings)} 个 chunks')
    print(f'向量维度: {len(embeddings[0])}')
    print()


def main():
    print('=' * 60)
    print('Memory Manager 测试')
    print('=' * 60)
    print()

    test_config()
    test_embedding_service()
    test_chunker()
    test_real_file()

    print('=' * 60)
    print('测试完成!')
    print('=' * 60)


if __name__ == '__main__':
    main()
