"""
Embedding service - 支持 OpenAI 兼容 API 和本地模型。
"""
import os
from typing import Optional

# Load environment variables
from dotenv import load_dotenv
load_dotenv()


class EmbeddingService:
    """
    统一的 Embedding 接口。

    支持:
    - OpenAI API (官方)
    - OpenAI 兼容 API (自定义 base_url，如 vLLM, Ollama, DeepSeek 等)
    - 本地模型 (sentence-transformers)
    """

    def __init__(
        self,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        dimension: Optional[int] = None,
    ):
        """
        初始化 Embedding 服务。

        优先级：参数 > 环境变量 > 默认值

        Args:
            provider: "openai" | "local"，默认从 EMBEDDING_PROVIDER 或 "local"
            model: 模型名称
            api_key: API Key (仅 openai)
            base_url: API 地址 (仅 openai，支持自定义)
            dimension: 向量维度
        """
        # Provider
        self.provider = provider or os.getenv("EMBEDDING_PROVIDER", "local")

        # Model
        if self.provider == "openai":
            self.model = model or os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
        else:
            self.model = model or os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")

        # API config (for openai)
        self.api_key = api_key or os.getenv("EMBEDDING_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url or os.getenv("EMBEDDING_BASE_URL") or os.getenv("OPENAI_BASE_URL")

        # Dimension
        self._dimension = dimension or int(os.getenv("EMBEDDING_DIMENSION", "0")) or None

        # Lazy load
        self._client = None
        self._model_instance = None

    @property
    def dimension(self) -> int:
        """Return embedding dimension."""
        if self._dimension:
            return self._dimension

        # Auto-detect from model name
        dims = {
            # OpenAI
            "text-embedding-3-small": 1536,
            "text-embedding-3-large": 3072,
            "text-embedding-ada-002": 1536,
            # Local models
            "BAAI/bge-small-zh-v1.5": 384,
            "BAAI/bge-base-zh-v1.5": 768,
            "BAAI/bge-large-zh-v1.5": 1024,
            "BAAI/bge-m3": 1024,
            "sentence-transformers/all-MiniLM-L6-v2": 384,
        }
        return dims.get(self.model, 768)

    # ==================== OpenAI / Compatible API ====================

    @property
    def client(self):
        """Lazy load OpenAI client with timeout support."""
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError:
                raise ImportError("openai not installed. Run: pip install openai")

            kwargs = {
                "api_key": self.api_key,
                "timeout": 300.0,  # 5分钟超时
            }
            if self.base_url:
                kwargs["base_url"] = self.base_url

            self._client = OpenAI(**kwargs)
        return self._client

    def _embed_openai(self, text: str) -> list[float]:
        """Embed using OpenAI API."""
        if not text or not text.strip():
            return [0.0] * self.dimension

        response = self.client.embeddings.create(
            input=text,
            model=self.model,
        )
        embedding = response.data[0].embedding
        # Auto-update dimension on first call
        if not self._dimension:
            self._dimension = len(embedding)
        return embedding

    def _embed_batch_openai(self, texts: list[str]) -> list[list[float]]:
        """Batch embed using OpenAI API."""
        if not texts:
            return []

        valid_texts = [t if t and t.strip() else " " for t in texts]
        response = self.client.embeddings.create(
            input=valid_texts,
            model=self.model,
        )
        embeddings = [d.embedding for d in response.data]
        # Auto-update dimension on first call
        if not self._dimension and embeddings:
            self._dimension = len(embeddings[0])
        return embeddings

    # ==================== Local Model ====================

    @property
    def model_instance(self):
        """Lazy load local model."""
        if self._model_instance is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError:
                raise ImportError(
                    "sentence-transformers not installed. "
                    "Run: pip install sentence-transformers"
                )
            self._model_instance = SentenceTransformer(self.model)
        return self._model_instance

    def _embed_local(self, text: str) -> list[float]:
        """Embed using local model."""
        if not text or not text.strip():
            return [0.0] * self.dimension

        embedding = self.model_instance.encode(text, normalize_embeddings=True)
        return embedding.tolist()

    def _embed_batch_local(self, texts: list[str]) -> list[list[float]]:
        """Batch embed using local model."""
        if not texts:
            return []

        valid_texts = [t if t and t.strip() else " " for t in texts]
        embeddings = self.model_instance.encode(valid_texts, normalize_embeddings=True)
        return embeddings.tolist()

    # ==================== Unified Interface ====================

    def embed(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        if self.provider == "openai":
            return self._embed_openai(text)
        return self._embed_local(text)

    def embed_batch(self, texts: list[str], timeout: int = 300) -> list[list[float]]:
        """Generate embeddings for multiple texts.

        Args:
            texts: List of texts to embed
            timeout: Timeout in seconds (default 5 minutes, client-level)

        Returns:
            List of embeddings
        """
        if self.provider == "openai":
            return self._embed_batch_openai(texts)
        return self._embed_batch_local(texts)


# Convenience aliases
OpenAIEmbeddingService = EmbeddingService
LocalEmbeddingService = EmbeddingService
