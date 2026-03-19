"""
Data models for memory management.

架构：
- MemoryChunk: 会话记忆切分，按 chat_id 隔离
- LongTermMemory: 长期记忆，按 chat_id 隔离
- Knowledge: 全局知识库，跨 chat 共享
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
import uuid


def format_timestamp(dt: Optional[datetime] = None) -> str:
    """格式化时间戳为 ISO 格式（6位小数）"""
    if dt is None:
        dt = datetime.now()
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")


@dataclass
class MemoryChunk:
    """
    会话记忆的切分块。

    按 chat_id 隔离，存储每日会话的向量索引。
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    chat_id: str = ""  # 群号或私聊ID（支持 group:xxx 和 private:xxx）
    source_type: str = ""  # "session" | "memory"
    source_file: str = ""  # 原始文件路径
    source_date: str = ""  # YYYY-MM-DD

    # 内容
    content: str = ""  # 切分后的文本
    section_title: str = ""  # 章节标题
    parent_heading: str = ""  # 上级标题

    # 元数据
    chunk_index: int = 0
    mentioned_users: list[str] = field(default_factory=list)  # 提到的QQ号
    tags: list[str] = field(default_factory=list)

    # 向量
    embedding: Optional[list[float]] = None

    created_at: str = field(default_factory=format_timestamp)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "chat_id": self.chat_id,
            "source_type": self.source_type,
            "source_file": self.source_file,
            "source_date": self.source_date,
            "content": self.content,
            "section_title": self.section_title,
            "parent_heading": self.parent_heading,
            "chunk_index": self.chunk_index,
            "mentioned_users": self.mentioned_users,
            "tags": self.tags,
            "embedding": self.embedding,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MemoryChunk":
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            chat_id=data.get("chat_id", ""),
            source_type=data.get("source_type", ""),
            source_file=data.get("source_file", ""),
            source_date=data.get("source_date", ""),
            content=data.get("content", ""),
            section_title=data.get("section_title", ""),
            parent_heading=data.get("parent_heading", ""),
            chunk_index=data.get("chunk_index", 0),
            mentioned_users=data.get("mentioned_users", []),
            tags=data.get("tags", []),
            embedding=data.get("embedding"),
            created_at=data.get("created_at", format_timestamp()),
        )

    def get_embedding_text(self) -> str:
        """获取用于向量化的文本。"""
        parts = []
        if self.parent_heading:
            parts.append(f"[{self.parent_heading}]")
        if self.section_title:
            parts.append(f"{self.section_title}:")
        parts.append(self.content)
        return " ".join(parts)


@dataclass
class LongTermMemory:
    """
    长期记忆 - 结构化的实体信息。

    按 chat_id 隔离，存储：
    - 用户信息（昵称、偏好、习惯）
    - 关系信息（A是B的分身）
    - 重要事件

    这些是从会话中提取并沉淀的知识。
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    chat_id: str = ""  # 群号或私聊ID

    # 分类
    category: str = ""  # "user_info" | "relationship" | "preference" | "event"
    entity_type: str = ""  # "user" | "group" | "game" | "topic"
    entity_id: str = ""  # 实体ID（如QQ号）
    entity_name: str = ""  # 显示名称

    # 内容
    key: str = ""  # 键（如 "nickname", "hobby", "relation_to_X"）
    value: str = ""  # 值（如 "北风哥哥", "原神"）

    # 来源
    source_session: str = ""  # 来源会话日期
    confidence: float = 1.0  # 置信度

    # 向量
    embedding: Optional[list[float]] = None

    # 时间
    created_at: str = field(default_factory=format_timestamp)
    updated_at: str = field(default_factory=format_timestamp)
    last_accessed: str = field(default_factory=format_timestamp)
    access_count: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "chat_id": self.chat_id,
            "category": self.category,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "entity_name": self.entity_name,
            "key": self.key,
            "value": self.value,
            "source_session": self.source_session,
            "confidence": self.confidence,
            "embedding": self.embedding,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_accessed": self.last_accessed,
            "access_count": self.access_count,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LongTermMemory":
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            chat_id=data.get("chat_id", ""),
            category=data.get("category", ""),
            entity_type=data.get("entity_type", ""),
            entity_id=data.get("entity_id", ""),
            entity_name=data.get("entity_name", ""),
            key=data.get("key", ""),
            value=data.get("value", ""),
            source_session=data.get("source_session", ""),
            confidence=data.get("confidence", 1.0),
            embedding=data.get("embedding"),
            created_at=data.get("created_at", format_timestamp()),
            updated_at=data.get("updated_at", format_timestamp()),
            last_accessed=data.get("last_accessed", format_timestamp()),
            access_count=data.get("access_count", 0),
        )

    def get_embedding_text(self) -> str:
        return f"{self.entity_name} {self.key}: {self.value}"


@dataclass
class Knowledge:
    """
    全局知识库 - 跨 chat 共享的通用知识。

    存储：
    - 通用概念（什么是信息哲学）
    - 通用规则（老师不许夸奶龙）
    - 游戏知识（原神是米哈游的游戏）

    这些可以从任何 chat 中提取，并在所有 chat 中使用。
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    # 分类
    knowledge_type: str = ""  # "fact" | "concept" | "rule" | "lesson"
    domain: str = ""  # "game" | "academic" | "anime" | "general"

    # 内容
    title: str = ""
    content: str = ""
    tags: list[str] = field(default_factory=list)

    # 来源（可能来自多个 chat）
    source_chats: list[str] = field(default_factory=list)
    source_session: str = ""

    # 向量和评分
    embedding: Optional[list[float]] = None
    usefulness_score: float = 0.0  # 有用程度

    created_at: str = field(default_factory=format_timestamp)
    updated_at: str = field(default_factory=format_timestamp)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "knowledge_type": self.knowledge_type,
            "domain": self.domain,
            "title": self.title,
            "content": self.content,
            "tags": self.tags,
            "source_chats": self.source_chats,
            "source_session": self.source_session,
            "embedding": self.embedding,
            "usefulness_score": self.usefulness_score,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Knowledge":
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            knowledge_type=data.get("knowledge_type", ""),
            domain=data.get("domain", ""),
            title=data.get("title", ""),
            content=data.get("content", ""),
            tags=data.get("tags", []),
            source_chats=data.get("source_chats", []),
            source_session=data.get("source_session", ""),
            embedding=data.get("embedding"),
            usefulness_score=data.get("usefulness_score", 0.0),
            created_at=data.get("created_at", format_timestamp()),
            updated_at=data.get("updated_at", format_timestamp()),
        )

    def get_embedding_text(self) -> str:
        return f"{self.title}\n{self.content}"
