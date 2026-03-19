"""
Docling Chunker - 使用 Docling 的 HybridChunker 进行智能分块。

相比 LangChain 的 MarkdownHeaderTextSplitter，HybridChunker 提供：
- 语义感知分块（不只是按标题切分）
- Token 窗口控制（保证每个 chunk 不超过指定 token 数）
- 更好的上下文保留
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from docling.document_converter import DocumentConverter
from docling.chunking import HybridChunker
from transformers import AutoTokenizer


@dataclass
class ChunkResult:
    """Chunking result."""
    chunks: list[str]
    metadatas: list[dict]
    source_file: str


class DoclingChunker:
    """
    使用 Docling HybridChunker 进行智能分块。

    适用于知识库等需要语义分块的场景。
    """

    def __init__(
        self,
        tokenizer_model: str = "Qwen/Qwen2.5-7B",
        max_tokens: int = 1024,
        merge_peers: bool = True,
    ):
        """
        Initialize DoclingChunker.

        Args:
            tokenizer_model: Tokenizer 模型名称，用于计数 token
                            默认 Qwen/Qwen2.5-7B（中文推荐）
                            轻量模型可选: gpt2
            max_tokens: 每个 chunk 的最大 token 数
            merge_peers: 是否合并相似的相邻块
        """
        self.tokenizer_model = tokenizer_model
        self.max_tokens = max_tokens
        self.merge_peers = merge_peers

        # 延迟加载 tokenizer（首次使用时加载）
        self._tokenizer = None
        self._chunker = None
        self._converter = None

    @property
    def tokenizer(self):
        """Lazy load tokenizer."""
        if self._tokenizer is None:
            # 尝试加载指定的 tokenizer
            try:
                self._tokenizer = AutoTokenizer.from_pretrained(
                    self.tokenizer_model,
                    trust_remote_code=True
                )
            except Exception as e:
                # 回退到 gpt2
                print(f"Warning: Failed to load {self.tokenizer_model}: {e}")
                print("Falling back to gpt2 tokenizer")
                self._tokenizer = AutoTokenizer.from_pretrained("gpt2")
        return self._tokenizer

    @property
    def chunker(self):
        """Lazy load HybridChunker."""
        if self._chunker is None:
            self._chunker = HybridChunker(
                tokenizer=self.tokenizer,
                max_tokens=self.max_tokens,
                merge_peers=self.merge_peers
            )
        return self._chunker

    @property
    def converter(self):
        """Lazy load DocumentConverter."""
        if self._converter is None:
            self._converter = DocumentConverter()
        return self._converter

    def chunk_file(
        self,
        file_path: str,
        metadata: Optional[dict] = None
    ) -> ChunkResult:
        """
        Chunk a file using Docling.

        Args:
            file_path: 文件路径（支持 md, pdf, docx 等）
            metadata: 基础元数据

        Returns:
            ChunkResult with chunks and metadata
        """
        if metadata is None:
            metadata = {}

        path = Path(file_path)

        # 使用 Docling 转换文档
        result = self.converter.convert(file_path)

        # 使用 HybridChunker 分块
        chunks = self.chunker.chunk(result.document)

        chunk_texts = []
        metadatas = []

        for i, chunk in enumerate(chunks):
            # 序列化 chunk 为文本
            text_content = self.chunker.serialize(chunk)

            if not text_content.strip():
                continue

            # 只提取有用的元数据字段
            final_meta = {
                **metadata,
                "chunk_index": i,
                "source_file": str(path),
            }

            # 提取标题层级（如果有）
            if chunk.meta.headings:
                final_meta["section_title"] = " > ".join(chunk.meta.headings)

            # 提取源文件名（如果与 path 不同）
            if chunk.meta.origin and chunk.meta.origin.filename:
                final_meta["origin_filename"] = chunk.meta.origin.filename

            chunk_texts.append(text_content)
            metadatas.append(final_meta)

        return ChunkResult(
            chunks=chunk_texts,
            metadatas=metadatas,
            source_file=str(path),
        )

    def chunk_text(
        self,
        content: str,
        metadata: Optional[dict] = None,
        file_extension: str = ".md"
    ) -> ChunkResult:
        """
        Chunk raw text content by first writing to temp file.

        Note: Docling 需要文件路径，所以这里写入临时文件。
        如果性能是关键，考虑直接使用 chunk_file()。

        Args:
            content: 原始文本内容
            metadata: 基础元数据
            file_extension: 文件扩展名

        Returns:
            ChunkResult with chunks and metadata
        """
        import tempfile

        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix=file_extension,
            encoding='utf-8',
            delete=False
        ) as f:
            f.write(content)
            temp_path = f.name

        try:
            return self.chunk_file(temp_path, metadata)
        finally:
            # 清理临时文件
            Path(temp_path).unlink(missing_ok=True)


# 简单测试
if __name__ == "__main__":
    chunker = DoclingChunker(max_tokens=1024)

    # 测试文件
    test_file = "/home/bot/.openclaw/workspace-arona/knowledge/blue_archive_characters_main.md"

    if Path(test_file).exists():
        result = chunker.chunk_file(test_file, {"domain": "game"})

        print(f"Total chunks: {len(result.chunks)}")
        print()

        for i, (chunk, meta) in enumerate(zip(result.chunks[:5], result.metadatas[:5])):
            print(f"--- Chunk {i+1} ---")
            print(f"Title: {meta.get('section_title', '(无)')}")
            print(f"Length: {len(chunk)} chars")
            print(f"Preview: {chunk[:150]}...")
            print()
