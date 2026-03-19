"""
AronaRerank - 支持 Local ONNX 和 API 两种模式的重排序服务

模式:
- local: 使用本地 ONNX INT8 量化模型
- api: 使用远程 Rerank API (OpenAI 兼容协议)
"""
import os
import httpx
from typing import Optional


class LocalReranker:
    """
    基于 ONNX Runtime 的本地 Rerank 服务。
    """
    
    def __init__(
        self,
        model_dir: Optional[str] = None,
        max_length: int = 8192,
        num_threads: int = 4,
    ):
        self.model_dir = model_dir or os.getenv(
            "RERANK_MODEL",
            "./models/bge-reranker-v2-m3"
        )
        self.max_length = max_length
        self.num_threads = num_threads
        
        self._tokenizer = None
        self._session = None
        self._initialized = False
    
    def _load_model(self):
        if self._session is not None:
            return
        
        try:
            import onnxruntime as ort
            from transformers import AutoTokenizer
        except ImportError as e:
            raise ImportError(
                f"Missing dependency: {e}. "
                "Run: pip install onnxruntime transformers"
            )
        
        print(f"[Reranker:Local] 加载模型: {self.model_dir}", flush=True)
        
        self._tokenizer = AutoTokenizer.from_pretrained(self.model_dir)
        
        sess_options = ort.SessionOptions()
        sess_options.intra_op_num_threads = self.num_threads
        sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        
        import numpy as np
        model_path = os.path.join(self.model_dir, "model.onnx")
        self._session = ort.InferenceSession(
            model_path,
            sess_options,
            providers=['CPUExecutionProvider']
        )
        
        self._initialized = True
        print(f"[Reranker:Local] 模型加载完成 (max_length={self.max_length})", flush=True)
    
    def rerank(
        self,
        query: str,
        documents: list[str],
        top_k: Optional[int] = None,
    ) -> list[tuple[int, float]]:
        self._load_model()
        
        if not documents:
            return []
        
        if not query or not query.strip():
            return [(i, 0.0) for i in range(len(documents))]
        
        import numpy as np
        
        pairs = [[query, doc] for doc in documents]
        
        inputs = self._tokenizer(
            pairs,
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="np"
        )
        
        ort_inputs = {k: v for k, v in inputs.items()}
        logits = self._session.run(None, ort_inputs)[0]
        
        scores = 1 / (1 + np.exp(-logits.flatten()))
        
        ranked = sorted(
            enumerate(scores),
            key=lambda x: x[1],
            reverse=True,
        )
        
        if top_k is not None:
            ranked = ranked[:top_k]
        
        return ranked
    
    def is_initialized(self) -> bool:
        return self._initialized


class ApiReranker:
    """
    基于远程 API 的 Rerank 服务。
    
    支持 OpenAI 兼容的 Rerank API (如 Jina, Cohere, 硅基流动等)。
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ):
        self.api_key = api_key or os.getenv("RERANK_API_KEY", "")
        self.base_url = base_url or os.getenv(
            "RERANK_BASE_URL",
            "https://api.cxmiao.online/v1"
        )
        self.model = model or os.getenv(
            "RERANK_MODEL",
            "BAAI/bge-reranker-v2-m3"
        )
        
        self._client = None
        self._initialized = False
    
    def _init_client(self):
        if self._client is not None:
            return
        
        print(f"[Reranker:API] 配置: {self.base_url} (model={self.model})", flush=True)
        self._client = httpx.Client(timeout=30.0)
        self._initialized = True
    
    def rerank(
        self,
        query: str,
        documents: list[str],
        top_k: Optional[int] = None,
    ) -> list[tuple[int, float]]:
        self._init_client()
        
        if not documents:
            return []
        
        if not query or not query.strip():
            return [(i, 0.0) for i in range(len(documents))]
        
        url = f"{self.base_url.rstrip('/')}/rerank"
        
        payload = {
            "model": self.model,
            "query": query,
            "documents": documents,
            "top_n": top_k or len(documents),
        }
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        try:
            response = self._client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            
            results = data.get("results", [])
            ranked = [(r["index"], r["relevance_score"]) for r in results]
            
            return ranked
        except httpx.HTTPStatusError as e:
            print(f"[Reranker:API] HTTP 错误: {e.response.status_code} - {e.response.text}", flush=True)
            return [(i, 0.0) for i in range(len(documents))]
        except Exception as e:
            print(f"[Reranker:API] 请求失败: {e}", flush=True)
            return [(i, 0.0) for i in range(len(documents))]
    
    def is_initialized(self) -> bool:
        return self._initialized


class AronaReranker:
    """
    统一的 Reranker 接口，根据配置选择 Local 或 API 模式。
    
    环境变量:
    - RERANK_PROVIDER: "local" 或 "api"，默认 "local"
    - RERANK_MODEL: 本地模型路径 或 API 模型名
    - RERANK_API_KEY: API 密钥 (仅 api 模式)
    - RERANK_BASE_URL: API 地址 (仅 api 模式)
    """
    
    def __init__(
        self,
        provider: Optional[str] = None,
        model_dir: Optional[str] = None,
        max_length: int = 8192,
        num_threads: int = 4,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ):
        self.provider = provider or os.getenv("RERANK_PROVIDER", "local").lower()
        
        if self.provider == "api":
            self._backend = ApiReranker(
                api_key=api_key,
                base_url=base_url,
                model=model or model_dir,
            )
        else:
            self._backend = LocalReranker(
                model_dir=model_dir or model,
                max_length=max_length,
                num_threads=num_threads,
            )
        
        print(f"[Reranker] 模式: {self.provider}", flush=True)
    
    def rerank(
        self,
        query: str,
        documents: list[str],
        top_k: Optional[int] = None,
    ) -> list[tuple[int, float]]:
        return self._backend.rerank(query, documents, top_k=top_k)
    
    def rerank_with_metadata(
        self,
        query: str,
        items: list[dict],
        content_key: str = "content",
        top_k: Optional[int] = None,
    ) -> list[dict]:
        if not items:
            return []
        
        documents = [item.get(content_key, "") for item in items]
        ranked = self.rerank(query, documents, top_k=top_k)
        
        result = []
        for idx, score in ranked:
            item = items[idx].copy()
            item["rerank_score"] = float(score)
            result.append(item)
        
        return result
    
    def is_initialized(self) -> bool:
        return self._backend.is_initialized()


class RerankerService:
    """
    全局 Reranker 服务单例。
    """
    
    _instance: Optional["RerankerService"] = None
    
    def __init__(self, **kwargs):
        self.reranker = AronaReranker(**kwargs)
    
    @classmethod
    def get_instance(cls, **kwargs) -> "RerankerService":
        if cls._instance is None:
            cls._instance = cls(**kwargs)
        return cls._instance
    
    @classmethod
    def reset(cls):
        cls._instance = None
    
    def rerank(
        self,
        query: str,
        documents: list[str],
        top_k: Optional[int] = None,
    ) -> list[tuple[int, float]]:
        return self.reranker.rerank(query, documents, top_k=top_k)
    
    def rerank_with_metadata(
        self,
        query: str,
        items: list[dict],
        content_key: str = "content",
        top_k: Optional[int] = None,
    ) -> list[dict]:
        return self.reranker.rerank_with_metadata(
            query, items, content_key=content_key, top_k=top_k
        )


def get_reranker() -> RerankerService:
    return RerankerService.get_instance()
