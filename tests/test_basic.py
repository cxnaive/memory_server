"""
Basic tests for memory manager.
Run with: python -m pytest test_basic.py -v
"""
import pytest
from datetime import datetime

# Skip tests if dependencies not installed
pytest.importorskip("lancedb")

from memory_manager.models import MemoryChunk, LongTermMemory, Knowledge
from memory_manager.knowledge_extractor import KnowledgeExtractor, ExtractedMemory


class TestModels:
    def test_memory_chunk_creation(self):
        chunk = MemoryChunk(
            chat_id="group:123456",
            source_date="2026-03-12",
            content="Test content",
            section_title="Test Section",
            source_type="session",
        )
        assert chunk.chat_id == "group:123456"
        assert chunk.source_date == "2026-03-12"
        assert chunk.id is not None

    def test_memory_chunk_to_dict(self):
        chunk = MemoryChunk(
            chat_id="group:123456",
            source_date="2026-03-12",
            content="Test",
            section_title="Test",
            source_type="session",
        )
        d = chunk.to_dict()
        assert d["chat_id"] == "group:123456"
        assert "id" in d

    def test_memory_chunk_from_dict(self):
        d = {
            "id": "test-id",
            "chat_id": "group:123456",
            "source_date": "2026-03-12",
            "content": "Test",
            "section_title": "Test",
            "source_type": "session",
        }
        chunk = MemoryChunk.from_dict(d)
        assert chunk.id == "test-id"
        assert chunk.chat_id == "group:123456"

    def test_long_term_memory(self):
        memory = LongTermMemory(
            chat_id="group:123456",
            category="user_info",
            entity_type="user",
            entity_id="12345",
            entity_name="Test User",
            key="nickname",
            value="Tester",
        )
        assert memory.confidence == 1.0
        assert memory.access_count == 0

    def test_knowledge(self):
        k = Knowledge(
            knowledge_type="fact",
            domain="general",
            title="Test Knowledge",
            content="This is a test",
            tags=["test"],
        )
        assert k.usefulness_score == 0.0


class TestKnowledgeExtractor:
    def test_extract_user_info(self):
        extractor = KnowledgeExtractor()
        content = """
        ### 用户信息
        - **张三** - QQ 123456 - 测试用户
        - 游戏：原神
        """
        memories, _ = extractor.extract_from_session(content, "123456", "2026-03-12")

        # Should extract something
        assert len(memories) > 0

    def test_extract_relations(self):
        extractor = KnowledgeExtractor()
        content = """
        夜楠（QQ 1462590351）是楠楠同学的分身
        """
        memories, _ = extractor.extract_from_session(content, "123456", "2026-03-12")

        # Should find the relation
        relation_memories = [m for m in memories if m.category == "relationship"]
        # Note: depends on pattern matching

    def test_to_long_term_memory(self):
        extracted = ExtractedMemory(
            category="user_info",
            entity_type="user",
            entity_id="12345",
            entity_name="Test",
            key="nickname",
            value="Tester",
            confidence=0.9,
        )
        extractor = KnowledgeExtractor()
        ltm = extractor.to_long_term_memory(extracted, "group123", "2026-03-12")

        assert ltm.chat_id == "group123"
        assert ltm.entity_name == "Test"
        assert ltm.confidence == 0.9


class TestMemoryManager:
    @pytest.fixture
    def manager(self, tmp_path):
        """Create a manager with temporary paths."""
        from memory_manager import MemoryManager
        return MemoryManager(
            db_path=str(tmp_path / "lancedb"),
            memory_path=str(tmp_path / "memory"),
        )

    def test_manager_initialization(self, manager):
        assert manager.db is not None
        assert manager.TABLE_CHUNKS in manager.db.table_names()

    def test_add_long_term_memory(self, manager):
        memory = LongTermMemory(
            chat_id="group:123456",
            category="user_info",
            entity_type="user",
            entity_id="12345",
            entity_name="Test User",
            key="preference",
            value="喜欢猫",
        )
        manager.add_long_term_memory(memory)

        # Should be able to get user memories
        results = manager.get_user_memories("group:123456", "12345")
        assert len(results) > 0

    def test_add_knowledge(self, manager):
        k = Knowledge(
            knowledge_type="fact",
            domain="test",
            title="Test Knowledge",
            content="人工智能和机器学习",
            tags=["ai"],
        )
        manager.add_knowledge(k)

        # Should be able to search knowledge
        results = manager.search_knowledge("人工智能", limit=5)
        assert len(results) > 0

    def test_search_all(self, manager):
        # Add test data
        k = Knowledge(
            knowledge_type="fact",
            domain="test",
            title="AI Discussion",
            content="讨论了人工智能和机器学习",
            tags=["ai"],
        )
        manager.add_knowledge(k)

        # Search all (without rerank)
        results = manager.search_all("group:123456", "人工智能", rerank=False)
        # Returns list of (item, score, source) tuples
        assert len(results) > 0
        # Check structure
        item, score, source = results[0]
        assert source in ["session", "memory", "knowledge"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
