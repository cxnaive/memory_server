"""
Memory Manager - Core class for managing memories with LanceDB.

Pipeline: 读取 → 清洗 → 切分 → 向量化 → 存储

架构:
- MemoryChunk: 按 chat_id 隔离（群聊/私聊）
- LongTermMemory: 按 chat_id 隔离
- Knowledge: 全局共享
"""
import re
from datetime import datetime
from pathlib import Path
from typing import Optional
import uuid
import threading

import lancedb
from lancedb.pydantic import LanceModel, Vector

from .models import MemoryChunk, LongTermMemory, Knowledge, format_timestamp
from .embeddings import EmbeddingService
from .chunker import MarkdownChunker, extract_qq_numbers, extract_tags
from .docling_chunker import DoclingChunker
from .reranker import AronaReranker


class MemoryManager:
    """
    Memory management system using LanceDB.

    Pipeline: 读取 → 清洗 → 切分 → 向量化 → 存储

    Tables:
    - memory_chunks: 会话记忆切分，按 chat_id 隔离
    - long_term_memory: 长期记忆，按 chat_id 隔离
    - knowledge_base: 全局知识库
    """

    TABLE_CHUNKS = "memory_chunks"
    TABLE_LONG_TERM = "long_term_memory"
    TABLE_KNOWLEDGE = "knowledge_base"

    def __init__(
        self,
        db_path: str = "./lancedb",
        memory_path: str = "./memory",
        embedding_provider: Optional[str] = None,
        embedding_model: Optional[str] = None,
        embedding_api_key: Optional[str] = None,
        embedding_base_url: Optional[str] = None,
    ):
        self.db_path = Path(db_path)
        self.memory_path = Path(memory_path)

        # Initialize embedding service
        self.embedding_service = EmbeddingService(
            provider=embedding_provider,
            model=embedding_model,
            api_key=embedding_api_key,
            base_url=embedding_base_url,
        )
        self.embedding_dim = self.embedding_service.dimension

        # Initialize chunker
        self.chunker = MarkdownChunker()

        # Initialize Docling chunker for knowledge base
        # 使用 Qwen tokenizer 更适合中文内容
        self.docling_chunker = DoclingChunker(
            tokenizer_model="Qwen/Qwen2.5-7B",
            max_tokens=1024
        )

        # Connect to LanceDB
        self.db = lancedb.connect(str(self.db_path))

        # Thread lock for sync operations (知识库和会话记忆共用)
        self._sync_lock = threading.Lock()

        # Reranker (懒加载，CPU 模式)
        self._reranker: Optional[AronaReranker] = None
        self._reranker_enabled = False

        # Create tables
        self._init_tables()

    def _init_tables(self):
        """Initialize LanceDB tables with dynamic schemas."""
        if self.TABLE_CHUNKS not in self.db.table_names():
            schema = self._create_chunk_schema()
            self.db.create_table(self.TABLE_CHUNKS, schema=schema)

        if self.TABLE_LONG_TERM not in self.db.table_names():
            schema = self._create_ltm_schema()
            self.db.create_table(self.TABLE_LONG_TERM, schema=schema)

        if self.TABLE_KNOWLEDGE not in self.db.table_names():
            schema = self._create_knowledge_schema()
            self.db.create_table(self.TABLE_KNOWLEDGE, schema=schema)

    def _create_chunk_schema(self):
        """Create chunk table schema."""
        dim = self.embedding_dim
        class Schema(LanceModel):
            id: str
            chat_id: str
            source_type: str
            source_file: str
            source_date: str
            content: str
            section_title: str
            parent_heading: str
            chunk_index: int
            mentioned_users: list[str]
            tags: list[str]
            embedding: Vector(dim)
            created_at: str
        return Schema

    def _create_ltm_schema(self):
        """Create long-term memory table schema."""
        dim = self.embedding_dim
        class Schema(LanceModel):
            id: str
            chat_id: str
            category: str
            entity_type: str
            entity_id: str
            entity_name: str
            key: str
            value: str
            source_session: str
            confidence: float
            embedding: Vector(dim)
            created_at: str
            updated_at: str
            last_accessed: str
            access_count: int
        return Schema

    def _create_knowledge_schema(self):
        """Create knowledge table schema."""
        dim = self.embedding_dim
        class Schema(LanceModel):
            id: str
            knowledge_type: str
            domain: str
            title: str
            content: str
            tags: list[str]
            source_chats: list[str]
            source_session: str
            embedding: Vector(dim)
            usefulness_score: float
            created_at: str
            updated_at: str
        return Schema

    # ==================== Import Pipeline ====================

    def import_file(
        self,
        file_path: str,
        chat_id: str,
        source_type: str = "session",
        source_date: Optional[str] = None,
    ) -> int:
        """
        Import a single file: 读取 → 切分 → 向量化 → 存储

        Args:
            file_path: 文件路径
            chat_id: 聊天ID（群号或私聊ID，如 "group:1070573670" 或 "private:12345678"）
            source_type: "session" | "memory"
            source_date: 日期 (YYYY-MM-DD)

        Returns:
            存储的 chunk 数量
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        print(f"  [会话记忆][{chat_id}] 正在处理: {path.name}", flush=True)

        # 1. 读取
        content = path.read_text(encoding="utf-8")

        # 2. 提取日期
        if not source_date:
            match = re.match(r"(\d{4}-\d{2}-\d{2})", path.stem)
            source_date = match.group(1) if match else ""

        # 3. 准备元数据
        metadata = {
            "chat_id": chat_id,
            "source_type": source_type,
            "source_date": source_date,
        }

        # 4. 使用 Docling 智能分块
        result = self.docling_chunker.chunk_text(content, metadata, file_extension=".md")
        if not result.chunks:
            return 0

        print(f"  [会话记忆][{chat_id}] 分块完成: {len(result.chunks)} 个块", flush=True)

        # 5. 向量化 (批量)
        embeddings = self.embedding_service.embed_batch(result.chunks)

        # 6. 存储
        chunks_to_store = []
        for i, (chunk_text, meta, embedding) in enumerate(
            zip(result.chunks, result.metadatas, embeddings)
        ):
            mentioned_users = extract_qq_numbers(chunk_text)
            tags = extract_tags(chunk_text)

            chunk_data = {
                "id": f"{chat_id}_{source_date}_{i}_{uuid.uuid4().hex[:8]}",
                "chat_id": chat_id,
                "source_type": source_type,
                "source_file": str(path),
                "source_date": source_date,
                "content": chunk_text,
                "section_title": meta.get("section_title", ""),
                "parent_heading": meta.get("section_title", "").split(" > ")[-1] if meta.get("section_title") else "",
                "chunk_index": i,
                "mentioned_users": mentioned_users,
                "tags": tags,
                "embedding": embedding,
                "created_at": format_timestamp(),
            }
            chunks_to_store.append(chunk_data)

        table = self.db.open_table(self.TABLE_CHUNKS)
        table.add(chunks_to_store)

        return len(chunks_to_store)

    # ==================== Search Operations ====================

    def enable_reranker(self, model_name: Optional[str] = None) -> bool:
        """
        启用 Reranker。
        
        Args:
            model_name: 模型名称，默认使用轻量级模型
        
        Returns:
            是否成功启用
        """
        try:
            if self._reranker is None:
                self._reranker = AronaReranker(
                    model_dir=model_name,
                )
                print(f"[MemoryManager] Reranker 已启用 (provider={self._reranker.provider})", flush=True)
            self._reranker_enabled = True
            return True
        except Exception as e:
            print(f"[MemoryManager] Reranker 启用失败: {e}", flush=True)
            return False

    def disable_reranker(self):
        """禁用 Reranker"""
        self._reranker_enabled = False

    @property
    def reranker(self) -> Optional[AronaReranker]:
        """获取 Reranker 实例"""
        return self._reranker

    def _do_rerank(
        self,
        query: str,
        items: list[tuple],
        content_extractor,
        limit: int,
        rerank: bool,
        rerank_threshold: float = 0.3,
    ) -> tuple[list[tuple], float] | None:
        """
        执行 Rerank 并应用阈值过滤。
        
        Returns:
            (reranked_items, rerank_time_ms) 或 None (如果不需要 rerank)
        """
        if not rerank or not self._reranker_enabled or not self._reranker or len(items) <= limit:
            return None
        
        import time
        t0 = time.time()
        
        documents = [content_extractor(item) for item in items]
        ranked_indices = self._reranker.rerank(query, documents, top_k=limit)
        
        reranked = []
        for idx, rerank_score in ranked_indices:
            if rerank_score < rerank_threshold:
                continue
            original_item, original_score = items[idx]
            reranked.append((original_item, float(rerank_score)))
        
        rerank_time = (time.time() - t0) * 1000
        return reranked, rerank_time

    def search(
        self,
        chat_id: str,
        query: str,
        source_type: Optional[str] = None,
        limit: int = 10,
        rerank: bool = False,
        rerank_fetch_factor: int = 3,
        vector_threshold: Optional[float] = 1.5,
        rerank_threshold: float = 0.3,
    ) -> list[tuple[MemoryChunk, float]]:
        """
        语义搜索。

        Args:
            chat_id: 聊天ID
            query: 搜索查询
            source_type: 可选过滤 ("session", "memory")
            limit: 最大结果数
            rerank: 是否使用 Reranker 精排
            rerank_fetch_factor: 召回倍数 (fetch_limit = limit * factor)
            vector_threshold: 向量距离阈值，保留 score <= threshold (默认 1.5，rerank 时忽略)
            rerank_threshold: 重排序分数阈值，保留 score >= threshold (推荐 0.3)

        Returns:
            (chunk, score) 元组列表
        """
        import time
        
        t0 = time.time()
        query_embedding = self.embedding_service.embed(query)
        t1 = time.time()
        embed_time = (t1 - t0) * 1000
        
        table = self.db.open_table(self.TABLE_CHUNKS)

        # 决定召回数量
        fetch_limit = limit * rerank_fetch_factor if rerank and self._reranker_enabled else limit

        # 构建搜索
        search = table.search(query_embedding)

        if source_type:
            search = search.where(f"chat_id = '{chat_id}' AND source_type = '{source_type}'")
        else:
            search = search.where(f"chat_id = '{chat_id}'")

        results = search.limit(fetch_limit).to_pandas()
        t2 = time.time()
        db_time = (t2 - t1) * 1000

        if results.empty:
            print(f"[Search] embedding={embed_time:.1f}ms, db={db_time:.1f}ms, total={(t2-t0)*1000:.1f}ms, results=0", flush=True)
            return []

        # 构建 chunk 列表
        chunks = []
        for _, row in results.iterrows():
            chunk = MemoryChunk(
                id=row["id"],
                chat_id=row["chat_id"],
                source_type=row["source_type"],
                source_file=row["source_file"],
                source_date=row["source_date"],
                content=row["content"],
                section_title=row.get("section_title", ""),
                parent_heading=row.get("parent_heading", ""),
                chunk_index=row.get("chunk_index", 0),
                mentioned_users=row.get("mentioned_users", []),
                tags=row.get("tags", []),
            )
            vector_score = row.get("_distance", 0.0)
            chunks.append((chunk, vector_score))

        # Rerank 精排 (启用时忽略 vector_threshold)
        rerank_result = self._do_rerank(
            query, chunks, lambda x: x[0].content, limit, rerank, rerank_threshold
        )
        if rerank_result is not None:
            reranked_chunks, rerank_time = rerank_result
            total_time = (time.time() - t0) * 1000
            print(f"[Search] embedding={embed_time:.1f}ms, db={db_time:.1f}ms, rerank={rerank_time:.1f}ms, total={total_time:.1f}ms, results={len(reranked_chunks)}", flush=True)
            return reranked_chunks

        # 无 rerank，直接返回
        rerank_time = 0.0
        filtered_chunks = chunks
        if vector_threshold is not None:
            filtered_chunks = [(c, s) for c, s in chunks if s <= vector_threshold]
        
        total_time = (time.time() - t0) * 1000
        print(f"[Search] embedding={embed_time:.1f}ms, db={db_time:.1f}ms, rerank={rerank_time:.1f}ms, total={total_time:.1f}ms, results={len(filtered_chunks[:limit])}", flush=True)
        return filtered_chunks[:limit]

    def search_sessions(
        self,
        chat_id: str,
        query: str,
        limit: int = 10,
        rerank: bool = False,
        rerank_threshold: float = 0.3,
        vector_threshold: float = 1.5,
    ) -> list[tuple[MemoryChunk, float]]:
        """只搜索每日会话记忆。"""
        return self.search(chat_id, query, source_type="session", limit=limit, rerank=rerank, rerank_threshold=rerank_threshold, vector_threshold=vector_threshold)

    def search_memory(
        self,
        chat_id: str,
        query: str,
        limit: int = 10,
        rerank: bool = False,
        rerank_threshold: float = 0.3,
        vector_threshold: float = 1.5,
    ) -> list[tuple[MemoryChunk, float]]:
        """只搜索长期记忆文件。"""
        return self.search(chat_id, query, source_type="memory", limit=limit, rerank=rerank, rerank_threshold=rerank_threshold, vector_threshold=vector_threshold)

    def search_all(
        self,
        chat_id: str,
        query: str,
        limit: int = 10,
        rerank: bool = False,
        rerank_threshold: float = 0.3,
        vector_threshold: float = 1.5,
        fetch_factor: int = 2,
    ) -> list[tuple]:
        """
        搜索所有数据源，合并排序后返回 top K。
        
        Args:
            chat_id: 聊天ID
            query: 搜索查询
            limit: 最终返回的最大结果数
            rerank: 是否使用 Reranker 精排
            rerank_threshold: 重排序分数阈值
            vector_threshold: 向量距离阈值
            fetch_factor: 各来源召回倍数
            
        Returns:
            合并后的 (item, score, source) 元组列表，按分数降序排列
        """
        fetch_limit = limit * fetch_factor
        
        # 从各来源获取候选结果
        session_results = self.search_sessions(chat_id, query, limit=fetch_limit, rerank=False, vector_threshold=vector_threshold)
        memory_results = self.search_memory(chat_id, query, limit=fetch_limit, rerank=False, vector_threshold=vector_threshold)
        knowledge_results = self.search_knowledge(query, limit=fetch_limit, rerank=False, vector_threshold=vector_threshold)
        
        # 合并所有结果，标记来源
        all_items = []
        for chunk, score in session_results:
            all_items.append((chunk, score, "session"))
        for chunk, score in memory_results:
            all_items.append((chunk, score, "memory"))
        for k, score in knowledge_results:
            all_items.append((k, score, "knowledge"))
        
        if not all_items:
            return []
        
        # Rerank 或按分数排序
        if rerank and self._reranker_enabled and self._reranker:
            documents = [item.content for item, _, _ in all_items]
            ranked = self._reranker.rerank(query, documents, top_k=limit)
            result = []
            for idx, rerank_score in ranked:
                if rerank_score < rerank_threshold:
                    continue
                item, _, source = all_items[idx]
                result.append((item, float(rerank_score), source))
            return result
        else:
            # 按 vector score 升序排列（越小越相似）
            all_items.sort(key=lambda x: x[1])
            return [(item, score, source) for item, score, source in all_items[:limit]]

    # ==================== Long-term Memory Operations ====================

    def add_long_term_memory(self, memory: LongTermMemory) -> None:
        """添加长期记忆。"""
        if memory.embedding is None:
            text = memory.get_embedding_text()
            memory.embedding = self.embedding_service.embed(text)

        table = self.db.open_table(self.TABLE_LONG_TERM)
        table.add([memory.to_dict()])

    def get_user_memories(
        self,
        chat_id: str,
        user_id: str,
    ) -> list[LongTermMemory]:
        """获取某个用户的所有长期记忆。"""
        table = self.db.open_table(self.TABLE_LONG_TERM)
        results = (
            table.search()
            .where(f"chat_id = '{chat_id}' AND entity_id = '{user_id}'")
            .limit(100)
            .to_pandas()
        )
        return [LongTermMemory.from_dict(row.to_dict()) for _, row in results.iterrows()]

    # ==================== Knowledge Operations ====================

    def add_knowledge(self, knowledge: Knowledge) -> None:
        """添加全局知识。"""
        if knowledge.embedding is None:
            text = knowledge.get_embedding_text()
            knowledge.embedding = self.embedding_service.embed(text)

        table = self.db.open_table(self.TABLE_KNOWLEDGE)
        table.add([knowledge.to_dict()])

    def search_knowledge(
        self,
        query: str,
        domain: Optional[str] = None,
        limit: int = 5,
        rerank: bool = False,
        rerank_fetch_factor: int = 3,
        vector_threshold: Optional[float] = 1.5,
        rerank_threshold: float = 0.3,
    ) -> list[tuple[Knowledge, float]]:
        """搜索全局知识库。
        
        Args:
            query: 搜索查询
            domain: 领域过滤
            limit: 最大结果数
            rerank: 是否使用 Reranker 精排
            rerank_fetch_factor: 召回倍数
            vector_threshold: 向量距离阈值，保留 score <= threshold (默认 1.5，rerank 时忽略)
            rerank_threshold: 重排序分数阈值，保留 score >= threshold (推荐 0.3)
        """
        import time
        
        t0 = time.time()
        query_embedding = self.embedding_service.embed(query)
        t1 = time.time()
        embed_time = (t1 - t0) * 1000
        
        table = self.db.open_table(self.TABLE_KNOWLEDGE)

        fetch_limit = limit * rerank_fetch_factor if rerank and self._reranker_enabled else limit

        if domain:
            results = (
                table.search(query_embedding)
                .where(f"domain = '{domain}'")
                .limit(fetch_limit)
                .to_pandas()
            )
        else:
            results = table.search(query_embedding).limit(fetch_limit).to_pandas()

        t2 = time.time()
        db_time = (t2 - t1) * 1000

        if results.empty:
            print(f"[KnowledgeSearch] embedding={embed_time:.1f}ms, db={db_time:.1f}ms, total={(t2-t0)*1000:.1f}ms, results=0", flush=True)
            return []

        knowledge_list = []
        for _, row in results.iterrows():
            k = Knowledge.from_dict(row.to_dict())
            vector_score = row.get("_distance", 0.0)
            knowledge_list.append((k, vector_score))

        # Rerank 精排 (启用时忽略 vector_threshold)
        rerank_result = self._do_rerank(
            query, knowledge_list, lambda x: x[0].content, limit, rerank, rerank_threshold
        )
        if rerank_result is not None:
            reranked, rerank_time = rerank_result
            total_time = (time.time() - t0) * 1000
            print(f"[KnowledgeSearch] embedding={embed_time:.1f}ms, db={db_time:.1f}ms, rerank={rerank_time:.1f}ms, total={total_time:.1f}ms, results={len(reranked)}", flush=True)
            return reranked

        # 无 rerank
        rerank_time = 0.0
        filtered_list = knowledge_list
        if vector_threshold is not None:
            filtered_list = [(k, s) for k, s in knowledge_list if s <= vector_threshold]
        
        total_time = (time.time() - t0) * 1000
        print(f"[KnowledgeSearch] embedding={embed_time:.1f}ms, db={db_time:.1f}ms, rerank={rerank_time:.1f}ms, total={total_time:.1f}ms, results={len(filtered_list[:limit])}", flush=True)
        return filtered_list[:limit]

    def sync_knowledge(self, knowledge_path: Optional[str] = None) -> dict:
        """同步全局知识库文件（增量更新）。

        Args:
            knowledge_path: 知识库目录路径，默认为 memory_path 同级的 knowledge 目录

        Returns:
            同步统计
        """
        import yaml

        # 获取锁
        with self._sync_lock:
            if not knowledge_path:
                knowledge_path = self.memory_path.parent / "knowledge"
            else:
                knowledge_path = Path(knowledge_path)

            if not knowledge_path.exists():
                return {"error": f"Knowledge directory not found: {knowledge_path}"}

            stats = {
                "added": 0,
                "updated": 0,
                "deleted": 0,
                "unchanged": 0,
                "errors": [],
            }

            # 1. 加载已记录的文件状态
            file_states = self._load_knowledge_states()

            # 2. 获取当前文件系统中的所有文件（递归）
            current_files = {}
            for md_file in knowledge_path.rglob("*.md"):
                if md_file.name.startswith('.'):
                    continue
                file_path = str(md_file)
                mtime = md_file.stat().st_mtime
                current_files[file_path] = mtime

            # 3. 处理被删除的文件
            for file_path in set(file_states.keys()) - set(current_files.keys()):
                try:
                    rel_path = Path(file_path).relative_to(knowledge_path)
                    deleted = self._delete_knowledge_by_path(str(rel_path))
                    if deleted:
                        stats["deleted"] += 1
                        print(f"  [删除知识] {rel_path}")
                except Exception as e:
                    stats["errors"].append(f"删除 {Path(file_path).name}: {str(e)}")

            # 4. 处理当前文件
            for file_path, mtime in current_files.items():
                rel_path = Path(file_path).relative_to(knowledge_path)
                rel_path_str = str(rel_path)
                old_mtime = file_states.get(file_path)

                if old_mtime is None:
                    # 新文件
                    try:
                        self._import_knowledge_file(file_path, knowledge_path)
                        stats["added"] += 1
                        print(f"  [新增知识] {rel_path}")
                    except Exception as e:
                        stats["errors"].append(f"{rel_path}: {str(e)}")

                elif mtime > old_mtime:
                    # 文件被修改
                    try:
                        self._delete_knowledge_by_path(rel_path_str)
                        self._import_knowledge_file(file_path, knowledge_path)
                        stats["updated"] += 1
                        print(f"  [更新知识] {rel_path}")
                    except Exception as e:
                        stats["errors"].append(f"{rel_path}: {str(e)}")

                else:
                    # 文件未变化
                    stats["unchanged"] += 1

            # 5. 保存最新的文件状态
            self._save_knowledge_states(current_files)

            return stats

    def _import_knowledge_file(self, file_path: str, knowledge_path: Path = None) -> None:
        """导入单个知识文件（使用 Docling 智能分块）。"""
        import yaml

        path = Path(file_path)

        # 计算相对路径用于 ID 和 title
        if knowledge_path:
            rel_path = path.relative_to(knowledge_path)
            path_id = str(rel_path.with_suffix(''))  # 不含扩展名的相对路径
            display_name = str(rel_path)
        else:
            rel_path = path
            path_id = path.stem
            display_name = path.name

        print(f"  [知识库] 正在处理: {display_name}", flush=True)
        content = path.read_text(encoding="utf-8")

        # 解析 frontmatter
        metadata = {
            "knowledge_type": "fact",
            "domain": "general",
            "tags": [],
        }

        # 检查是否有 frontmatter
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                try:
                    fm = yaml.safe_load(parts[1])
                    if fm:
                        metadata.update(fm)
                    content = parts[2].strip()
                except:
                    pass

        # 使用 DoclingChunker 进行智能分块
        chunk_result = self.docling_chunker.chunk_text(
            content,
            metadata={"source_file": str(path)},
            file_extension=".md"
        )
        total_chunks = len(chunk_result.chunks)
        print(f"  [知识库] 分块完成: {total_chunks} 个块", flush=True)

        if not chunk_result.chunks:
            # 如果分块失败，回退到整文件导入
            knowledge = Knowledge(
                id=f"kb_{path_id}_{uuid.uuid4().hex[:8]}",
                knowledge_type=metadata.get("knowledge_type", "fact"),
                domain=metadata.get("domain", "general"),
                title=metadata.get("title", display_name),
                content=content,
                tags=metadata.get("tags", []),
                source_chats=[],
                source_session="",
                usefulness_score=0.0,
            )
            self.add_knowledge(knowledge)
            return

        # 创建所有 Knowledge 对象（不含 embedding）
        knowledge_list = []
        for i, (chunk_text, chunk_meta) in enumerate(
            zip(chunk_result.chunks, chunk_result.metadatas)
        ):
            section_title = chunk_meta.get("section_title", "")
            if section_title:
                title = f"{display_name} - {section_title}"
            else:
                title = f"{display_name} (part {i+1})"

            knowledge = Knowledge(
                id=f"kb_{path_id}_{i}_{uuid.uuid4().hex[:8]}",
                knowledge_type=metadata.get("knowledge_type", "fact"),
                domain=metadata.get("domain", "general"),
                title=title,
                content=chunk_text,
                tags=metadata.get("tags", []),
                source_chats=[],
                source_session="",
                usefulness_score=0.0,
            )
            knowledge_list.append(knowledge)

        # 分批处理 embedding（每批20个，超时5分钟，失败重试）
        BATCH_SIZE = 20
        BATCH_TIMEOUT = 300  # 5分钟
        MAX_RETRIES = 3

        def process_batch(batch, batch_num, total_batches):
            """处理一批 knowledge 的 embedding 和存储"""
            texts = [k.get_embedding_text() for k in batch]

            for retry in range(MAX_RETRIES):
                try:
                    print(f"  [知识库] 批次 {batch_num}/{total_batches}: 正在嵌入 {len(batch)} 个块...", flush=True)
                    embeddings = self.embedding_service.embed_batch(texts, timeout=BATCH_TIMEOUT)

                    # 添加到数据库
                    table = self.db.open_table(self.TABLE_KNOWLEDGE)
                    records = []
                    for k, emb in zip(batch, embeddings):
                        k.embedding = emb
                        records.append(k.to_dict())
                    table.add(records)

                    print(f"  [知识库] 批次 {batch_num}/{total_batches}: 完成", flush=True)
                    return True

                except Exception as e:
                    if retry < MAX_RETRIES - 1:
                        print(f"  [知识库] 批次 {batch_num}/{total_batches}: 失败 ({e})，重试 {retry + 2}/{MAX_RETRIES}...", flush=True)
                    else:
                        print(f"  [知识库] 批次 {batch_num}/{total_batches}: 失败 ({e})，已达到最大重试次数", flush=True)
                        raise

            return False

        # 分批处理
        total_batches = (len(knowledge_list) + BATCH_SIZE - 1) // BATCH_SIZE
        for i in range(0, len(knowledge_list), BATCH_SIZE):
            batch = knowledge_list[i:i + BATCH_SIZE]
            batch_num = (i // BATCH_SIZE) + 1
            process_batch(batch, batch_num, total_batches)

    def _delete_knowledge_by_path(self, rel_path: str) -> bool:
        """根据相对路径删除知识（用于嵌套目录支持）。

        Args:
            rel_path: 相对于知识库目录的路径（可能含扩展名）

        Returns:
            是否删除了条目
        """
        table = self.db.open_table(self.TABLE_KNOWLEDGE)

        try:
            # 去掉扩展名，与 ID 生成时保持一致
            path = Path(rel_path)
            path_id = str(path.with_suffix(''))

            df = table.search().to_pandas()
            # 使用 ID 前缀匹配（ID 格式: kb_{path_id}_{i}_{uuid}）
            id_prefix = f"kb_{path_id}"
            matching_ids = df[df['id'].str.startswith(id_prefix, na=False)]['id'].tolist()

            if matching_ids:
                for kid in matching_ids:
                    table.delete(f"id = '{kid}'")
                return True
        except Exception as e:
            print(f"  [删除知识错误] {rel_path}: {e}", flush=True)

        return False

    def _get_knowledge_state_file(self) -> Path:
        """获取知识库状态文件路径。"""
        return self.db_path / ".sync_states/knowledge.json"

    def _load_knowledge_states(self) -> dict:
        """加载知识库文件状态记录。"""
        import json

        state_file = self._get_knowledge_state_file()
        if state_file.exists():
            try:
                return json.loads(state_file.read_text())
            except:
                return {}
        return {}

    def _save_knowledge_states(self, states: dict) -> None:
        """保存知识库文件状态记录。"""
        import json

        state_file = self._get_knowledge_state_file()
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(json.dumps(states, indent=2))

    # ==================== Utils ====================

    def get_stats(self, chat_id: Optional[str] = None) -> dict:
        """获取统计信息。"""
        table = self.db.open_table(self.TABLE_CHUNKS)

        if chat_id:
            df = table.search().where(f"chat_id = '{chat_id}'").to_pandas()
        else:
            df = table.to_pandas()

        return {
            "total_chunks": len(df),
            "chat_id": chat_id,
        }

    def clear_chat(self, chat_id: str) -> int:
        """
        清除某个聊天的所有记忆。

        Args:
            chat_id: 聊天ID

        Returns:
            删除的 chunk 数量
        """
        table = self.db.open_table(self.TABLE_CHUNKS)

        # 获取删除前的数量
        df = table.search().where(f"chat_id = '{chat_id}'").to_pandas()
        count = len(df)

        if count > 0:
            # LanceDB 的删除方式
            table.delete(f"chat_id = '{chat_id}'")

        return count

    def clear_all(self) -> dict:
        """
        清空整个数据库。

        Returns:
            删除统计
        """
        stats = {}

        for table_name in self.db.table_names():
            table = self.db.open_table(table_name)
            count = len(table.to_pandas())
            if count > 0:
                table.delete("true")  # 删除所有
            stats[table_name] = count

        return stats

    @classmethod
    def delete_database(cls, db_path: str) -> bool:
        """
        完全删除数据库目录。

        Args:
            db_path: 数据库路径

        Returns:
            是否成功
        """
        import shutil
        from pathlib import Path

        path = Path(db_path)
        if path.exists():
            shutil.rmtree(path)
            return True
        return False

    # ==================== Sync Operations ====================

    def sync_chat(self, chat_id: str) -> dict:
        """
        同步某个聊天的记忆文件（增量更新）。

        检测文件变化：
        1. 新增的文件 → 导入
        2. 修改的文件 → 删除旧数据，重新导入
        3. 删除的文件 → 删除对应数据

        Returns:
            同步统计
        """
        # 获取锁
        with self._sync_lock:
            # 目录格式处理
            if chat_id.startswith("group:") or chat_id.startswith("qq:user:"):
                dir_name = chat_id
            elif chat_id.startswith("private:"):
                user_id = chat_id.replace("private:", "")
                dir_name = f"qq:user:{user_id}"
            else:
                dir_name = f"group:{chat_id}"

            chat_path = self.memory_path / dir_name
            if not chat_path.exists():
                return {"error": f"Directory not found: {chat_path}"}

            stats = {
                "added": 0,
                "updated": 0,
                "deleted": 0,
                "unchanged": 0,
                "errors": [],
            }

            # 1. 加载已记录的文件状态
            file_states = self._load_file_states(chat_id)

            # 2. 获取当前文件系统中的所有文件
            current_files = {}
            for md_file in sorted(chat_path.glob("????-??-??.md")):
                file_path = str(md_file)
                mtime = md_file.stat().st_mtime
                current_files[file_path] = mtime

            # 3. 处理被删除的文件
            for file_path in set(file_states.keys()) - set(current_files.keys()):
                try:
                    deleted = self._delete_file_chunks(chat_id, file_path)
                    stats["deleted"] += 1
                    print(f"  [删除] {Path(file_path).name}: {deleted} chunks")
                except Exception as e:
                    stats["errors"].append(f"删除 {Path(file_path).name}: {str(e)}")

            # 4. 处理当前文件
            for file_path, mtime in current_files.items():
                file_name = Path(file_path).name
                old_mtime = file_states.get(file_path)

                if old_mtime is None:
                    # 新文件
                    try:
                        chunks = self.import_file(file_path, chat_id, source_type="session")
                        stats["added"] += 1
                        print(f"  [新增] {file_name}: {chunks} chunks")
                    except Exception as e:
                        stats["errors"].append(f"{file_name}: {str(e)}")

                elif mtime > old_mtime:
                    # 文件被修改
                    try:
                        deleted = self._delete_file_chunks(chat_id, file_path)
                        chunks = self.import_file(file_path, chat_id, source_type="session")
                        stats["updated"] += 1
                        print(f"  [更新] {file_name}: 删除 {deleted}, 新增 {chunks} chunks")
                    except Exception as e:
                        stats["errors"].append(f"{file_name}: {str(e)}")

                else:
                    # 文件未变化
                    stats["unchanged"] += 1

            # 5. 保存最新的文件状态
            self._save_file_states(chat_id, current_files)

            return stats

    def _get_state_file(self, chat_id: str) -> Path:
        """获取状态文件路径。"""
        return self.db_path / f".sync_states/{chat_id.replace(':', '_')}.json"

    def _load_file_states(self, chat_id: str) -> dict:
        """加载文件状态记录。"""
        import json

        state_file = self._get_state_file(chat_id)
        if state_file.exists():
            try:
                return json.loads(state_file.read_text())
            except:
                return {}
        return {}

    def _save_file_states(self, chat_id: str, states: dict) -> None:
        """保存文件状态记录。"""
        import json

        state_file = self._get_state_file(chat_id)
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(json.dumps(states, indent=2))

    def _delete_file_chunks(self, chat_id: str, source_file: str) -> int:
        """删除某个文件的所有 chunks。"""
        table = self.db.open_table(self.TABLE_CHUNKS)

        try:
            df = table.search().where(f"chat_id = '{chat_id}' AND source_file = '{source_file}'").to_pandas()
            count = len(df)
        except:
            count = 0

        if count > 0:
            table.delete(f"chat_id = '{chat_id}' AND source_file = '{source_file}'")

        return count
