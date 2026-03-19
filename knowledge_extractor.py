"""
Knowledge Extractor - Extract knowledge from session content.

Uses LLM or rule-based extraction to identify:
- Important facts about users
- Relationships between entities
- General knowledge worth remembering
- Lessons learned
"""
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
import json

from .models import LongTermMemory, Knowledge


@dataclass
class ExtractedMemory:
    """A memory extracted from conversation."""
    category: str
    entity_type: str
    entity_id: str
    entity_name: str
    key: str
    value: str
    confidence: float = 1.0


@dataclass
class ExtractedKnowledge:
    """Knowledge extracted from conversation."""
    knowledge_type: str
    domain: str
    title: str
    content: str
    tags: list[str]


class KnowledgeExtractor:
    """
    Extract structured memories and knowledge from unstructured text.

    Can use:
    1. Rule-based extraction (patterns)
    2. LLM-based extraction (more flexible)
    """

    # Patterns for extracting user info
    USER_PATTERNS = [
        # QQ number with name
        (r"\*\*([^*]+)\*\*.*?QQ\s*(\d+)", "user", "qq_number"),
        # Nickname patterns
        (r"称呼[：:]\s*([^/\n]+)", "user", "nickname"),
        # Game preferences
        (r"玩\s*([^，。,\n]+)", "user", "game"),
        (r"游戏[：:]\s*([^，。,\n]+)", "user", "game"),
        # Location
        (r"所在[地地区]*[：:]\s*([^，。,\n]+)", "user", "location"),
        # Skills
        (r"技能[：:]\s*([^，。,\n]+)", "user", "skill"),
        (r"擅长[：:]\s*([^，。,\n]+)", "user", "skill"),
    ]

    # Patterns for relationships
    RELATION_PATTERNS = [
        (r"([^的]+)的(\d+分身|分身)", "relation"),
        (r"([^是跟给和与]+)(是|跟|和|与)([^。]+)", "relation"),
    ]

    def __init__(self, llm_client: Optional[object] = None):
        """
        Initialize extractor.

        Args:
            llm_client: Optional LLM client for advanced extraction.
                       Should have a `chat` or `generate` method.
        """
        self.llm_client = llm_client

    def extract_from_session(
        self,
        content: str,
        group_id: str,
        session_date: str
    ) -> tuple[list[ExtractedMemory], list[ExtractedKnowledge]]:
        """
        Extract memories and knowledge from a session markdown.

        Returns:
            Tuple of (memories, knowledge)
        """
        memories = []
        knowledge = []

        # Rule-based extraction
        memories.extend(self._extract_user_info(content, group_id, session_date))
        memories.extend(self._extract_relations(content, group_id, session_date))
        knowledge.extend(self._extract_general_knowledge(content, session_date))

        # LLM-based extraction (if client available)
        if self.llm_client:
            llm_memories, llm_knowledge = self._extract_with_llm(
                content, group_id, session_date
            )
            memories.extend(llm_memories)
            knowledge.extend(llm_knowledge)

        return memories, knowledge

    def _extract_user_info(
        self,
        content: str,
        group_id: str,
        session_date: str
    ) -> list[ExtractedMemory]:
        """Extract user information using patterns."""
        memories = []

        for pattern, entity_type, key in self.USER_PATTERNS:
            matches = re.findall(pattern, content)
            for match in matches:
                if isinstance(match, tuple):
                    name, value = match[0], match[1] if len(match) > 1 else ""
                    if key == "qq_number":
                        name, value = match[0], match[1]  # name, qq
                    else:
                        name, value = match[0], match[0]  # Use first group as both
                else:
                    name, value = match, match

                if name and value:
                    memories.append(ExtractedMemory(
                        category="user_info",
                        entity_type=entity_type,
                        entity_id=value if key == "qq_number" else "",
                        entity_name=name.strip(),
                        key=key,
                        value=value.strip() if key != "qq_number" else name.strip(),
                        confidence=0.8
                    ))

        return memories

    def _extract_relations(
        self,
        content: str,
        group_id: str,
        session_date: str
    ) -> list[ExtractedMemory]:
        """Extract relationship information."""
        memories = []

        # Look for explicit relationship statements
        relation_patterns = [
            (r"夜楠[（(]QQ\s*(\d+)[)）]是([^的]+)的分身", "is_alt_account"),
            (r"([^是]+)是([^的]+)的(\d+分身)", "is_alt_account"),
        ]

        for pattern, relation_type in relation_patterns:
            matches = re.findall(pattern, content)
            for match in matches:
                # Create bidirectional relation memories
                if len(match) >= 2:
                    memories.append(ExtractedMemory(
                        category="relationship",
                        entity_type="user",
                        entity_id=match[0] if match[0].isdigit() else "",
                        entity_name=match[1] if len(match) > 1 else match[0],
                        key=relation_type,
                        value=match[0] if not match[0].isdigit() else match[-1],
                        confidence=0.9
                    ))

        return memories

    def _extract_general_knowledge(
        self,
        content: str,
        session_date: str
    ) -> list[ExtractedKnowledge]:
        """Extract general knowledge from content."""
        knowledge = []

        # Look for "lessons learned" or "important" sections
        lesson_patterns = [
            (r"##+\s*[教教训记]*训\n(.+?)(?=##|$)", "lesson"),
            (r"##+\s*重要.*\n(.+?)(?=##|$)", "fact"),
        ]

        for pattern, k_type in lesson_patterns:
            matches = re.findall(pattern, content, re.DOTALL)
            for match in matches:
                text = match.strip()
                if text and len(text) > 20:
                    # Extract title from first line
                    lines = text.split("\n")
                    title = lines[0].strip("#* ")[:50]

                    knowledge.append(ExtractedKnowledge(
                        knowledge_type=k_type,
                        domain="general",
                        title=title,
                        content=text[:500],
                        tags=["session", "lesson"]
                    ))

        return knowledge

    def _extract_with_llm(
        self,
        content: str,
        group_id: str,
        session_date: str
    ) -> tuple[list[ExtractedMemory], list[ExtractedKnowledge]]:
        """Use LLM for more sophisticated extraction."""
        if not self.llm_client:
            return [], []

        prompt = f"""Analyze the following chat session summary and extract:

1. Important facts about users (nicknames, preferences, relationships)
2. General knowledge worth remembering

Format your response as JSON:
{{
  "memories": [
    {{
      "category": "user_info|relationship|preference|event",
      "entity_type": "user|group|game|topic",
      "entity_id": "QQ number or identifier",
      "entity_name": "Display name",
      "key": "what this is about",
      "value": "the actual information",
      "confidence": 0.0-1.0
    }}
  ],
  "knowledge": [
    {{
      "knowledge_type": "fact|concept|lesson",
      "domain": "game|academic|general",
      "title": "Brief title",
      "content": "The knowledge content",
      "tags": ["tag1", "tag2"]
    }}
  ]
}}

Session content:
{content[:3000]}
"""

        try:
            # Call LLM (assuming it has a chat method)
            if hasattr(self.llm_client, 'chat'):
                response = self.llm_client.chat(prompt)
            elif hasattr(self.llm_client, 'generate'):
                response = self.llm_client.generate(prompt)
            else:
                return [], []

            # Parse JSON response
            # Find JSON in response
            json_match = re.search(r'\{[\s\S]*\}', response)
            if json_match:
                data = json.loads(json_match.group())

                memories = [
                    ExtractedMemory(**m) for m in data.get("memories", [])
                ]
                knowledge = [
                    ExtractedKnowledge(**k) for k in data.get("knowledge", [])
                ]

                return memories, knowledge

        except Exception as e:
            print(f"LLM extraction failed: {e}")

        return [], []

    def to_long_term_memory(
        self,
        extracted: ExtractedMemory,
        chat_id: str,
        session_date: str
    ) -> LongTermMemory:
        """Convert extracted memory to LongTermMemory object."""
        return LongTermMemory(
            chat_id=chat_id,
            category=extracted.category,
            entity_type=extracted.entity_type,
            entity_id=extracted.entity_id,
            entity_name=extracted.entity_name,
            key=extracted.key,
            value=extracted.value,
            source_session=session_date,
            confidence=extracted.confidence,
        )

    def to_knowledge(
        self,
        extracted: ExtractedKnowledge,
        group_id: str,
        session_date: str
    ) -> Knowledge:
        """Convert extracted knowledge to Knowledge object."""
        return Knowledge(
            knowledge_type=extracted.knowledge_type,
            domain=extracted.domain,
            title=extracted.title,
            content=extracted.content,
            tags=extracted.tags,
            source_groups=[group_id],
            source_session=session_date,
        )
