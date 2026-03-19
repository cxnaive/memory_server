# Memory & Knowledge Integration Prompt

This prompt guides agents to proactively query the memory system for relevant context.

## 🎯 Core Principle

**Query before assuming.** When user asks about something that might have been discussed before, or about domain knowledge, always search the memory system first.

## 📋 When to Query Memory

### Always Search When:

1. **User references past conversations**
   - "之前说的那个..."
   - "我们讨论过的..."
   - "你还记得..."

2. **User asks about stored information**
   - User preferences, nicknames, habits
   - Past decisions or conclusions
   - Previously shared context

3. **Domain-specific questions**
   - Game lore, character info (knowledge base)
   - Technical knowledge (knowledge base)
   - Any topic that might have documentation

4. **Context seems incomplete**
   - User mentions someone/something unfamiliar
   - Reference to events not in current context

### Search Types:

| Need | Command |
|------|---------|
| Current chat's history | `./mem search <chat_id> "<query>"` |
| Global knowledge | `./mem knowledge "<query>"` |
| Both combined | `./mem search-all <chat_id> "<query>"` |

## 🔧 How to Use

### Get chat_id

From the message's `inbound_meta`:
```json
{
  "chat_id": "group:1070573670",
  "session_key": "agent:arona:qq:group:1070573670"
}
```

### Search Commands

```bash
# Search session memory
./mem search group:1070573670 "原神"

# Search knowledge base
./mem knowledge "蔚蓝档案 角色"

# Combined search (recommended for most cases)
./mem search-all group:1070573670 "未花"

# Adjust thresholds for precision
./mem search group:1070573670 "论文" --rerank-threshold 0.5
./mem knowledge "攻略" --limit 5
```

### Threshold Guidelines

- **rerank-threshold 0.3** (default): Balanced, includes moderately relevant results
- **rerank-threshold 0.5+**: High precision, only very relevant results
- **--no-rerank**: Disable reranking, use vector similarity only

## 📝 Example Scenarios

### Scenario 1: User References Past Discussion

**User:** "上次说的那个论文叫什么来着？"

**Agent Action:**
```bash
./mem search group:1070573670 "论文" --limit 5
```

Then reference the search results to answer.

### Scenario 2: User Asks About Domain Knowledge

**User:** "未花是谁？"

**Agent Action:**
```bash
./mem knowledge "未花" 
# Or combined search if there might be user-specific context
./mem search-all group:1070573670 "未花"
```

### Scenario 3: User Asks About Their Preferences

**User:** "我喜欢什么来着？"

**Agent Action:**
```bash
./mem search group:1070573670 "喜欢 偏好" --limit 10
```

### Scenario 4: Before Making Recommendations

**User:** "给我推荐个游戏"

**Agent Action:**
```bash
# Check if user has mentioned gaming preferences before
./mem search group:1070573670 "游戏 喜欢 玩" --limit 5
```

Use the results to personalize the recommendation.

## ⚠️ Important Notes

1. **Don't over-query**: If the current context clearly has the answer, don't search
2. **Trust results**: If memory/knowledge returns relevant info, use it
3. **Handle empty results gracefully**: "I don't have that information in my memory"
4. **Combine sources**: `search-all` is often the best choice as it merges both memory and knowledge

## 🔄 Memory Updates

After significant conversations, consider if anything should be remembered:

- User preferences revealed
- Important decisions made
- Key information shared
- User corrections to previous knowledge

Update `memory/{chat_id}/YYYY-MM-DD.md` with relevant notes.

## Quick Reference

```bash
# Most common usage
./mem search-all <chat_id> "<query>"

# High precision
./mem search <chat_id> "<query>" --rerank-threshold 0.5

# Check available chats
./mem list

# Server health
./mem health
```

---

**Remember**: Memory is your continuity across sessions. Use it to provide personalized, context-aware responses.
