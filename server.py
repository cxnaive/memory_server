"""
Memory Server - HTTP API + File Watcher

提供 REST API 供 agent 查询记忆，同时后台监控文件变化自动同步。
"""
import os
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Header, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent, FileModifiedEvent, FileDeletedEvent

from .manager import MemoryManager


class SearchResponse(BaseModel):
    """搜索结果响应"""
    results: list[dict]
    count: int
    query: str
    chat_id: str


class SyncResponse(BaseModel):
    """同步响应"""
    status: str
    stats: dict


class StatsResponse(BaseModel):
    """统计响应"""
    total_chunks: int
    chat_id: Optional[str] = None


class ChatInfo(BaseModel):
    """聊天信息"""
    chat_id: str
    file_count: int
    path: str


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
    watched_chats: int
    uptime: float


class KnowledgeSearchResponse(BaseModel):
    """知识库搜索响应"""
    results: list[dict]
    count: int
    query: str
    domain: Optional[str] = None


class SearchAllResponse(BaseModel):
    """综合搜索响应"""
    memory_results: list[dict]
    memory_count: int
    knowledge_results: list[dict]
    knowledge_count: int
    total_count: int
    query: str
    chat_id: str


class KnowledgeInfo(BaseModel):
    """知识信息"""
    id: str
    title: str
    domain: str
    knowledge_type: str
    tags: list[str]
    created_at: str


class MemoryEventHandler(FileSystemEventHandler):
    """会话记忆文件变化事件处理器"""

    def __init__(self, server: "MemoryServer"):
        self.server = server
        self._debounce: dict[str, float] = {}
        self._debounce_delay = 1.0  # 防抖延迟（秒）

    def _should_process(self, path: str) -> bool:
        """检查是否应该处理该文件"""
        # 只处理 YYYY-MM-DD.md 格式的文件
        from pathlib import Path
        file_path = Path(path)
        if not file_path.name.endswith('.md'):
            return False

        import re
        if not re.match(r'\d{4}-\d{2}-\d{2}', file_path.name):
            return False

        # 防抖：避免短时间内重复处理
        now = time.time()
        if path in self._debounce:
            if now - self._debounce[path] < self._debounce_delay:
                return False

        self._debounce[path] = now
        return True

    def _get_chat_id(self, path: str) -> Optional[str]:
        """从文件路径提取 chat_id"""
        file_path = Path(path)
        parent = file_path.parent.name

        # 检查是否是受监控的聊天目录
        if parent in self.server.watched_chats:
            return parent
        return None

    def on_created(self, event):
        if event.is_directory:
            return
        if not self._should_process(event.src_path):
            return

        chat_id = self._get_chat_id(event.src_path)
        if chat_id:
            print(f"[Watcher] 检测到新文件: {Path(event.src_path).name}", flush=True)
            self.server.sync_chat_async(chat_id)

    def on_modified(self, event):
        if event.is_directory:
            return
        if not self._should_process(event.src_path):
            return

        chat_id = self._get_chat_id(event.src_path)
        if chat_id:
            print(f"[Watcher] 检测到文件修改: {Path(event.src_path).name}", flush=True)
            self.server.sync_chat_async(chat_id)

    def on_deleted(self, event):
        if event.is_directory:
            return

        # 删除事件不能检查文件内容，直接检查路径格式
        file_path = Path(event.src_path)
        if not file_path.name.endswith('.md'):
            return

        import re
        if not re.match(r'\d{4}-\d{2}-\d{2}', file_path.name):
            return

        chat_id = self._get_chat_id(event.src_path)
        if chat_id:
            print(f"[Watcher] 检测到文件删除: {Path(event.src_path).name}")
            self.server.sync_chat_async(chat_id)


class KnowledgeEventHandler(FileSystemEventHandler):
    """知识库文件变化事件处理器"""

    def __init__(self, server: "MemoryServer"):
        self.server = server
        self._debounce: dict[str, float] = {}
        self._debounce_delay = 2.0  # 防抖延迟（秒）
        self._sync_pending = False

    def _should_process(self, path: str) -> bool:
        """检查是否应该处理该文件"""
        from pathlib import Path
        file_path = Path(path)

        # 只处理 .md 文件，忽略隐藏文件
        if not file_path.name.endswith('.md'):
            return False
        if file_path.name.startswith('.'):
            return False

        # 防抖
        now = time.time()
        if path in self._debounce:
            if now - self._debounce[path] < self._debounce_delay:
                return False

        self._debounce[path] = now
        return True

    def on_created(self, event):
        if event.is_directory:
            return
        if not self._should_process(event.src_path):
            return
        print(f"[KnowledgeWatcher] 检测到新文件: {Path(event.src_path).name}", flush=True)
        self.server.sync_knowledge_async()

    def on_modified(self, event):
        if event.is_directory:
            return
        if not self._should_process(event.src_path):
            return
        print(f"[KnowledgeWatcher] 检测到文件修改: {Path(event.src_path).name}", flush=True)
        self.server.sync_knowledge_async()

    def on_deleted(self, event):
        if event.is_directory:
            return
        file_path = Path(event.src_path)
        if not file_path.name.endswith('.md') or file_path.name.startswith('.'):
            return
        print(f"[KnowledgeWatcher] 检测到文件删除: {Path(event.src_path).name}", flush=True)
        self.server.sync_knowledge_async()


class MemoryServer:
    """
    Memory Server - HTTP API + File Watcher

    功能：
    - 自动监控 memory 目录下所有聊天目录的文件变化
    - 提供 HTTP API 供 agent 查询
    - 支持 API Key 认证
    """

    def __init__(
        self,
        db_path: str = "./lancedb",
        memory_path: str = "./memory",
        knowledge_path: Optional[str] = None,
        api_key: Optional[str] = None,
        host: str = "0.0.0.0",
        port: int = 8765,
    ):
        self.db_path = db_path
        self.memory_path = Path(memory_path)
        self.knowledge_path = Path(knowledge_path) if knowledge_path else self.memory_path.parent / "knowledge"
        self.api_key = api_key or os.getenv("MEMORY_API_KEY", "")
        self.host = host
        self.port = port

        # Initialize MemoryManager
        self.manager = MemoryManager(db_path=db_path, memory_path=str(memory_path))

        # Enable reranker on startup
        self.manager.enable_reranker()

        # File watchers
        self.observer = Observer()
        self.event_handler = MemoryEventHandler(self)
        self.knowledge_event_handler = KnowledgeEventHandler(self)

        # Tracked chats
        self.watched_chats: set[str] = set()

        # Server state
        self._start_time = time.time()
        self._sync_queue: set[str] = set()
        self._sync_lock = threading.Lock()
        self._sync_thread: Optional[threading.Thread] = None
        self._running = False

        # Knowledge sync state
        self._knowledge_sync_pending = False
        self._knowledge_sync_lock = threading.Lock()

        # FastAPI app
        self.app = FastAPI(
            title="Memory Server",
            description="Memory management HTTP API with semantic search",
            version="1.0.0",
        )
        self._setup_routes()

    def _setup_routes(self):
        """设置 API 路由"""

        @self.app.get("/health", response_model=HealthResponse)
        async def health():
            """健康检查（无需认证）"""
            return HealthResponse(
                status="ok",
                watched_chats=len(self.watched_chats),
                uptime=time.time() - self._start_time,
            )

        @self.app.get("/search", response_model=SearchResponse)
        async def search(
            chat_id: str = Query(..., description="聊天ID"),
            query: str = Query(..., description="搜索查询"),
            limit: int = Query(10, ge=1, le=100, description="最大结果数"),
            rerank: bool = Query(True, description="是否使用 Reranker 精排"),
            rerank_threshold: float = Query(0.3, ge=0, le=1, description="Rerank 分数阈值（越大越相关）"),
            vector_threshold: float = Query(1.5, ge=0, le=5, description="向量距离阈值（越小越相似，rerank时忽略）"),
            x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
        ):
            """语义搜索记忆"""
            self._verify_api_key(x_api_key)

            results = self.manager.search(
                chat_id, query, limit=limit, 
                rerank=rerank, rerank_threshold=rerank_threshold, vector_threshold=vector_threshold
            )

            def _to_list(val):
                if val is None:
                    return []
                if hasattr(val, 'tolist'):
                    return val.tolist()
                return list(val)

            return SearchResponse(
                results=[
                    {
                        "content": chunk.content,
                        "source_date": chunk.source_date,
                        "section_title": chunk.section_title,
                        "parent_heading": chunk.parent_heading,
                        "score": float(score),
                        "mentioned_users": _to_list(chunk.mentioned_users),
                        "tags": _to_list(chunk.tags),
                    }
                    for chunk, score in results
                ],
                count=len(results),
                query=query,
                chat_id=chat_id,
            )

        @self.app.get("/search-all", response_model=SearchAllResponse)
        async def search_all(
            chat_id: str = Query(..., description="聊天ID"),
            query: str = Query(..., description="搜索查询"),
            limit: int = Query(10, ge=1, le=100, description="最终返回的最大结果数"),
            rerank: bool = Query(True, description="是否使用 Reranker 精排"),
            rerank_threshold: float = Query(0.3, ge=0, le=1, description="Rerank 分数阈值（越大越相关）"),
            vector_threshold: float = Query(1.5, ge=0, le=5, description="向量距离阈值（越小越相似，rerank时忽略）"),
            x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
        ):
            """同时搜索会话记忆和知识库，合并排序后返回 top K"""
            self._verify_api_key(x_api_key)

            def _to_list(val):
                if val is None:
                    return []
                if hasattr(val, 'tolist'):
                    return val.tolist()
                return list(val)

            # 使用 manager 的 search_all 方法，返回合并排序后的结果
            all_results = self.manager.search_all(
                chat_id, query, limit=limit,
                rerank=rerank, rerank_threshold=rerank_threshold, vector_threshold=vector_threshold
            )

            # 分离 memory 和 knowledge 结果
            memory_results = []
            knowledge_results = []
            for item, score, source in all_results:
                if source == "knowledge":
                    knowledge_results.append((item, score))
                else:
                    memory_results.append((item, score, source))

            return SearchAllResponse(
                memory_results=[
                    {
                        "content": chunk.content,
                        "source_date": chunk.source_date,
                        "section_title": chunk.section_title,
                        "parent_heading": chunk.parent_heading,
                        "score": float(score),
                        "mentioned_users": _to_list(chunk.mentioned_users),
                        "tags": _to_list(chunk.tags),
                        "source": source,
                    }
                    for chunk, score, source in memory_results
                ],
                memory_count=len(memory_results),
                knowledge_results=[
                    {
                        "id": k.id,
                        "title": k.title,
                        "content": k.content,
                        "domain": k.domain,
                        "knowledge_type": k.knowledge_type,
                        "tags": _to_list(k.tags),
                        "score": float(score),
                        "source": "knowledge",
                    }
                    for k, score in knowledge_results
                ],
                knowledge_count=len(knowledge_results),
                total_count=len(all_results),
                query=query,
                chat_id=chat_id,
            )

        @self.app.get("/chats")
        async def list_chats(x_api_key: Optional[str] = Header(None, alias="X-API-Key")):
            """列出所有监控的聊天"""
            self._verify_api_key(x_api_key)

            chats = []
            for chat_dir in self.memory_path.iterdir():
                if chat_dir.is_dir() and not chat_dir.name.startswith('.'):
                    file_count = len(list(chat_dir.glob('????-??-??.md')))
                    chats.append(ChatInfo(
                        chat_id=chat_dir.name,
                        file_count=file_count,
                        path=str(chat_dir),
                    ))

            return {"chats": [c.model_dump() for c in chats], "count": len(chats)}

        @self.app.get("/stats", response_model=StatsResponse)
        async def stats(
            chat_id: Optional[str] = Query(None, description="聊天ID（可选）"),
            x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
        ):
            """获取统计信息"""
            self._verify_api_key(x_api_key)

            result = self.manager.get_stats(chat_id)
            return StatsResponse(**result)

        @self.app.post("/sync", response_model=SyncResponse)
        async def sync(
            chat_id: Optional[str] = Query(None, description="聊天ID（不指定则同步所有）"),
            x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
        ):
            """手动触发同步"""
            self._verify_api_key(x_api_key)

            if chat_id:
                stats = self.manager.sync_chat(chat_id)
                return SyncResponse(status="synced", stats=stats)
            else:
                # 同步所有
                all_stats = {}
                for cid in self.watched_chats:
                    all_stats[cid] = self.manager.sync_chat(cid)
                return SyncResponse(status="synced_all", stats=all_stats)

        # ==================== Knowledge APIs ====================

        @self.app.get("/knowledge/search", response_model=KnowledgeSearchResponse)
        async def search_knowledge(
            query: str = Query(..., description="搜索查询"),
            domain: Optional[str] = Query(None, description="领域过滤"),
            limit: int = Query(10, ge=1, le=100, description="最大结果数"),
            rerank: bool = Query(True, description="是否使用 Reranker 精排"),
            rerank_threshold: float = Query(0.3, ge=0, le=1, description="Rerank 分数阈值（越大越相关）"),
            vector_threshold: float = Query(1.5, ge=0, le=5, description="向量距离阈值（越小越相似，rerank时忽略）"),
            x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
        ):
            """搜索全局知识库"""
            self._verify_api_key(x_api_key)

            results = self.manager.search_knowledge(
                query, domain=domain, limit=limit, 
                rerank=rerank, rerank_threshold=rerank_threshold, vector_threshold=vector_threshold
            )

            def _to_list(val):
                if val is None:
                    return []
                if hasattr(val, 'tolist'):
                    return val.tolist()
                return list(val) if val else []

            return KnowledgeSearchResponse(
                results=[
                    {
                        "id": k.id,
                        "title": k.title,
                        "content": k.content,
                        "domain": k.domain,
                        "knowledge_type": k.knowledge_type,
                        "tags": _to_list(k.tags),
                        "score": float(score),
                    }
                    for k, score in results
                ],
                count=len(results),
                query=query,
                domain=domain,
            )

        @self.app.get("/knowledge/list")
        async def list_knowledge(
            domain: Optional[str] = Query(None, description="领域过滤"),
            x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
        ):
            """列出知识库内容"""
            self._verify_api_key(x_api_key)

            def _to_list(val):
                if val is None:
                    return []
                if hasattr(val, 'tolist'):
                    return val.tolist()
                return list(val)

            try:
                table = self.manager.db.open_table(self.manager.TABLE_KNOWLEDGE)
                if domain:
                    df = table.search().where(f"domain = '{domain}'").to_pandas()
                else:
                    df = table.search().limit(1000).to_pandas()

                return {
                    "knowledge": [
                        {
                            "id": row["id"],
                            "title": row["title"],
                            "domain": row["domain"],
                            "knowledge_type": row["knowledge_type"],
                            "tags": _to_list(row.get("tags", [])),
                            "created_at": row.get("created_at", ""),
                        }
                        for _, row in df.iterrows()
                    ],
                    "count": len(df),
                }
            except Exception as e:
                return {"knowledge": [], "count": 0, "error": str(e)}

        @self.app.post("/knowledge/sync", response_model=SyncResponse)
        async def sync_knowledge(
            x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
        ):
            """手动触发知识库同步"""
            self._verify_api_key(x_api_key)

            stats = self.manager.sync_knowledge(str(self.knowledge_path))
            return SyncResponse(status="synced", stats=stats)

    def _verify_api_key(self, provided_key: Optional[str]):
        """验证 API Key"""
        if not self.api_key:
            return  # 未配置则不验证

        if provided_key != self.api_key:
            raise HTTPException(status_code=401, detail="Invalid API Key")

    def discover_chats(self):
        """发现所有聊天目录"""
        self.watched_chats.clear()

        if not self.memory_path.exists():
            print(f"[Server] Memory 目录不存在: {self.memory_path}")
            return

        for chat_dir in self.memory_path.iterdir():
            if chat_dir.is_dir() and not chat_dir.name.startswith('.'):
                self.watched_chats.add(chat_dir.name)

        print(f"[Server] 发现 {len(self.watched_chats)} 个聊天目录")
        for chat_id in sorted(self.watched_chats):
            file_count = len(list((self.memory_path / chat_id).glob('????-??-??.md')))
            print(f"  - {chat_id}: {file_count} 个文件")

    def start_watcher(self):
        """启动文件监控"""
        # 监控 memory 目录
        if self.memory_path.exists():
            self.observer.schedule(
                self.event_handler,
                str(self.memory_path),
                recursive=True,
            )
            print(f"[Server] Memory 监控已启动: {self.memory_path}")

        # 监控 knowledge 目录（递归监控嵌套目录）
        if self.knowledge_path.exists():
            self.observer.schedule(
                self.knowledge_event_handler,
                str(self.knowledge_path),
                recursive=True,
            )
            print(f"[Server] Knowledge 监控已启动: {self.knowledge_path} (递归)")

        if self.memory_path.exists() or self.knowledge_path.exists():
            self.observer.start()
        else:
            print("[Server] 没有可监控的目录")

    def stop_watcher(self):
        """停止文件监控"""
        if self.observer.is_alive():
            self.observer.stop()
            self.observer.join(timeout=5)
            print("[Server] 文件监控已停止")

    def sync_chat_async(self, chat_id: str):
        """异步同步聊天（加入队列）"""
        with self._sync_lock:
            self._sync_queue.add(chat_id)

    def sync_knowledge_async(self):
        """异步同步知识库"""
        with self._knowledge_sync_lock:
            self._knowledge_sync_pending = True

    def _sync_worker(self):
        """后台同步线程"""
        while self._running:
            time.sleep(2)  # 每 2 秒检查一次

            # 同步聊天
            with self._sync_lock:
                if self._sync_queue:
                    to_sync = list(self._sync_queue)
                    self._sync_queue.clear()
                else:
                    to_sync = []

            for chat_id in to_sync:
                try:
                    stats = self.manager.sync_chat(chat_id)
                    print(f"[Sync] {chat_id}: {stats}", flush=True)
                except Exception as e:
                    print(f"[Sync] {chat_id} 错误: {e}", flush=True)

            # 同步知识库
            with self._knowledge_sync_lock:
                if self._knowledge_sync_pending:
                    self._knowledge_sync_pending = False
                    try:
                        stats = self.manager.sync_knowledge(str(self.knowledge_path))
                        print(f"[Sync Knowledge]: {stats}", flush=True)
                    except Exception as e:
                        print(f"[Sync Knowledge] 错误: {e}", flush=True)

    def start_sync_thread(self):
        """启动同步线程"""
        self._running = True
        self._sync_thread = threading.Thread(target=self._sync_worker, daemon=True)
        self._sync_thread.start()
        print("[Server] 同步线程已启动")

    def stop_sync_thread(self):
        """停止同步线程"""
        self._running = False
        if self._sync_thread:
            self._sync_thread.join(timeout=5)
            print("[Server] 同步线程已停止")

    def initial_sync(self):
        """初始同步所有聊天和知识库"""
        print("[Server] 执行初始同步...")

        # 同步聊天
        for chat_id in self.watched_chats:
            try:
                stats = self.manager.sync_chat(chat_id)
                added = stats.get('added', 0)
                unchanged = stats.get('unchanged', 0)
                print(f"  {chat_id}: 新增 {added}, 未变 {unchanged}")
            except Exception as e:
                print(f"  {chat_id} 同步失败: {e}")

        # 同步知识库
        if self.knowledge_path.exists():
            print("[Server] 同步知识库...")
            try:
                stats = self.manager.sync_knowledge(str(self.knowledge_path))
                print(f"  知识库: {stats}")
            except Exception as e:
                print(f"  知识库同步失败: {e}")

        print("[Server] 初始同步完成")

    def run(self):
        """运行服务器"""
        import uvicorn

        # 1. 发现聊天目录
        self.discover_chats()

        # 2. 启动同步线程
        self.start_sync_thread()

        # 3. 启动文件监控
        self.start_watcher()

        print(f"\n[Server] HTTP 服务启动: http://{self.host}:{self.port}")
        print(f"[Server] API 文档: http://{self.host}:{self.port}/docs")
        print("[Server] 初始同步将在后台进行...")
        print()

        # 4. 初始同步（后台执行，不阻塞 API）
        import threading
        threading.Thread(target=self.initial_sync, daemon=True).start()

        # 5. 启动 HTTP 服务器
        try:
            uvicorn.run(
                self.app,
                host=self.host,
                port=self.port,
                log_level="info",
            )
        finally:
            self.stop_watcher()
            self.stop_sync_thread()
