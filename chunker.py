"""
Markdown chunker - 使用 LangChain 的 MarkdownHeaderTextSplitter。
"""
import re
from dataclasses import dataclass
from typing import Optional

from langchain_text_splitters import MarkdownHeaderTextSplitter


@dataclass
class ChunkResult:
    """Chunking result."""
    chunks: list[str]
    metadatas: list[dict]
    source_file: str


class MarkdownChunker:
    """
    使用 LangChain MarkdownHeaderTextSplitter 按 markdown 标题分割。
    """

    def __init__(self):
        # 定义切分层级
        self.headers_to_split_on = [
            ("#", "h1"),
            ("##", "h2"),
            ("###", "h3"),
        ]
        self.splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=self.headers_to_split_on,
            strip_headers=False,  # 保留标题
        )

    def chunk(self, content: str, metadata: dict) -> ChunkResult:
        """
        Split markdown by headers.

        Args:
            content: Raw markdown text
            metadata: Base metadata (chat_id, source_file, etc.)

        Returns:
            ChunkResult with chunks and metadata
        """
        # 使用 LangChain 切分
        documents = self.splitter.split_text(content)

        chunks = []
        metadatas = []

        for i, doc in enumerate(documents):
            chunk_content = doc.page_content.strip()
            if not chunk_content:
                continue

            # 从 LangChain 的 metadata 提取标题信息
            header_meta = doc.metadata
            section_title = ""
            if "h2" in header_meta:
                section_title = header_meta["h2"]
            elif "h1" in header_meta:
                section_title = header_meta["h1"]

            # 合并元数据
            chunk_meta = {
                **metadata,
                **header_meta,
                "section_title": section_title,
                "chunk_index": i,
            }

            chunks.append(chunk_content)
            metadatas.append(chunk_meta)

        return ChunkResult(
            chunks=chunks,
            metadatas=metadatas,
            source_file=metadata.get("source_file", ""),
        )


def extract_qq_numbers(text: str) -> list[str]:
    """Extract QQ numbers from text."""
    patterns = [
        r'QQ\s*[：:]*\s*(\d{5,11})',
        r'QQ[（(](\d{5,11})[)）]',
    ]
    qq_numbers = set()
    for pattern in patterns:
        matches = re.findall(pattern, text)
        qq_numbers.update(matches)
    return list(qq_numbers)


def extract_tags(text: str) -> list[str]:
    """Extract tags from text."""
    tags = []
    # Emojis
    emoji_pattern = re.compile(r'[🎮🔥📺💙✨🎨🎵💻🌐]')
    tags.extend(emoji_pattern.findall(text))
    # Game names
    games = re.findall(r'(原神|MC|Minecraft|CS:?GO|无畏契约|戴森球计划|火影忍者|三角洲)', text)
    tags.extend(games)
    return list(set(tags))
