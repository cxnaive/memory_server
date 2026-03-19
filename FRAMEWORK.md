# Memory Manager 框架文档

## 架构概览

```
┌─────────────────────────────────────────────────────────────────┐
│                      Memory Manager                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐       │
│  │  Markdown    │    │   Docling    │    │   Embedding  │       │
│  │   Chunker    │    │   Chunker    │    │   Service    │       │
│  └──────┬───────┘    └──────┬───────┘    └──────┬───────┘       │
│         │                   │                   │                │
│         └───────────────────┼───────────────────┘                │
│                             ▼                                    │
│                    ┌──────────────┐                              │
│                    │  LanceDB     │                              │
│                    │  (向量存储)   │                              │
│                    └──────┬───────┘                              │
│                           │                                      │
│                           ▼                                      │
│                    ┌──────────────┐                              │
│                    │  Reranker    │◄── Local (ONNX) / API       │
│                    │  (精排)       │                              │
│                    └──────────────┘                              │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

## 数据模型

### 三张表 (按隔离级别分类)

| 表名 | 类 | 隔离级别 | 用途 |
|------|-----|---------|------|
| `memory_chunks` | MemoryChunk | chat_id | 会话记忆切分 |
| `long_term_memory` | LongTermMemory | chat_id | 长期记忆 |
| `knowledge_base` | Knowledge | 全局共享 | 知识库 |

### 字段说明

```python
# MemoryChunk - 会话记忆
{
    "id": "uuid",
    "chat_id": "group:123456",      # 群聊/私聊 ID
    "source_type": "session",       # session | memory
    "source_date": "2024-03-15",
    "source_file": "2024-03-15.md",
    "content": "...",               # 切分后的文本
    "section_title": "话题标题",
    "parent_heading": "父级标题",
    "mentioned_users": ["12345"],   # 提到的 QQ 号
    "tags": ["重要", "待办"],
    "embedding": [0.1, 0.2, ...],   # 向量
}

# LongTermMemory - 长期记忆
{
    "id": "uuid",
    "chat_id": "group:123456",
    "category": "user_info",        # user_info | preference | relationship
    "entity_type": "user",
    "entity_id": "12345",
    "entity_name": "用户昵称",
    "key": "喜欢什么",
    "value": "草莓牛奶",
    "confidence": 0.9,
    "access_count": 0,
    "embedding": [...],
}

# Knowledge - 知识库
{
    "id": "uuid",
    "title": "阿罗娜",
    "content": "什亭之匣的系统管理员...",
    "domain": "game",               # game | academic | anime | general
    "knowledge_type": "fact",       # fact | guide | reference
    "tags": ["角色", "蔚蓝档案"],
    "embedding": [...],
}
```

## RAG 流程

```
┌─────────────────────────────────────────────────────────────────┐
│                        RAG Pipeline                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  1. Query                                                        │
│     │                                                            │
│     ▼                                                            │
│  2. Embedding (Query → Vector)                                   │
│     │                                                            │
│     ▼                                                            │
│  3. Vector Search (LanceDB)                                      │
│     │  - memory_chunks (按 chat_id 过滤)                         │
│     │  - long_term_memory (按 chat_id 过滤)                      │
│     │  - knowledge_base (全局)                                   │
│     │                                                            │
│     ▼                                                            │
│  4. Rerank (精排)                                                │
│     │  - Local: ONNX INT8 模型                                   │
│     │  - API: 远程 Rerank 服务                                   │
│     │                                                            │
│     ▼                                                            │
│  5. Filter by Score (阈值过滤)                                   │
│     │  - 推荐阈值: 0.3-0.4                                       │
│     │                                                            │
│     ▼                                                            │
│  6. Return Results                                               │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 代码示例

```python
from plugins.memory_manager import MemoryManager

# 初始化
manager = MemoryManager(
    db_path="./lancedb",
    memory_path="./memory",
)

# 启用 Reranker
manager.enable_reranker()

# 搜索
results = manager.search(
    query="阿罗娜是谁？",
    chat_id="group:123456",
    limit=10,
    rerank=True,
    rerank_threshold=0.3,
    vector_threshold=1.5,
)

# 结果
for chunk, score in results:
    print(f"[{score:.4f}] {chunk.content[:50]}...")
```

## 环境变量配置

### 完整配置 (.env)

```bash
# ==================== Embedding 配置 ====================
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=Qwen/Qwen3-Embedding-8B
EMBEDDING_API_KEY=sk-xxx
EMBEDDING_BASE_URL=https://api.cxmiao.online/v1
EMBEDDING_DIMENSION=4096

# ==================== Memory Server ====================
MEMORY_API_KEY=your-secret-key

# ==================== Rerank 配置 ====================
# 模式选择: local (本地) | api (远程)
RERANK_PROVIDER=local

# === Local 模式配置 ===
RERANK_MODEL=/path/to/local/model

# === API 模式配置 ===
# RERANK_PROVIDER=api
# RERANK_API_KEY=sk-xxx
# RERANK_BASE_URL=https://api.cxmiao.online/v1
# RERANK_MODEL=Qwen/Qwen3-Reranker-8B
```

### 配置说明

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `EMBEDDING_PROVIDER` | 嵌入服务提供商 | `openai` |
| `EMBEDDING_MODEL` | 嵌入模型名称 | - |
| `EMBEDDING_API_KEY` | 嵌入 API 密钥 | - |
| `EMBEDDING_BASE_URL` | 嵌入 API 地址 | - |
| `EMBEDDING_DIMENSION` | 向量维度 | `1536` |
| `MEMORY_API_KEY` | Memory Server API 密钥 | - |
| `RERANK_PROVIDER` | Rerank 模式 (`local`/`api`) | `local` |
| `RERANK_MODEL` | 本地模型路径 或 API 模型名 | - |
| `RERANK_API_KEY` | Rerank API 密钥 (仅 API 模式) | - |
| `RERANK_BASE_URL` | Rerank API 地址 (仅 API 模式) | - |

## Reranker 模式对比

| 特性 | Local (ONNX) | API |
|------|-------------|-----|
| 速度 | 慢 (CPU) | 快 |
| 依赖 | onnxruntime, transformers | httpx |
| 模型 | 本地 INT8 量化 | 远程服务 |
| 成本 | 免费 | API 费用 |
| 隐私 | 数据不出本机 | 数据发送到 API |
| 离线 | ✅ 支持 | ❌ 需要网络 |

### Local 模式

```bash
RERANK_PROVIDER=local
RERANK_MODEL=/home/bot/models/bge-reranker-v2-m3
```

模型目录结构：
```
models/bge-reranker-v2-m3/
├── model.onnx              # ONNX 模型文件
├── tokenizer.json          # Tokenizer
├── tokenizer_config.json
├── special_tokens_map.json
└── config.json
```

### API 模式

```bash
RERANK_PROVIDER=api
RERANK_API_KEY=sk-xxx
RERANK_BASE_URL=https://api.cxmiao.online/v1
RERANK_MODEL=Qwen/Qwen3-Reranker-8B
```

支持的 API 格式：
- Jina AI Rerank API
- Cohere Rerank API
- 硅基流动 Rerank API
- 其他 OpenAI 兼容的 Rerank API

## 文件结构

```
plugins/memory_manager/
├── __init__.py           # 包入口
├── manager.py            # 核心管理器
├── models.py             # 数据模型
├── embeddings.py         # 嵌入服务
├── reranker.py           # 重排序服务
├── chunker.py            # Markdown 切分器
├── docling_chunker.py    # Docling 切分器 (PDF/DOCX)
├── knowledge_extractor.py # 知识提取器
├── server.py             # FastAPI 服务
├── run_server.py         # 服务器入口
├── memory_cli.py         # HTTP CLI 客户端
├── cli.py                # 本地 CLI
├── deploy/               # 部署脚本和示例
│   ├── start_memory_server.sh
│   ├── stop_memory_server.sh
│   ├── memory-server.service
│   └── mem.md
├── tests/                # 测试
├── .env.example          # 环境变量示例
├── requirements.txt      # 依赖
├── README.md             # 使用文档
└── FRAMEWORK.md          # 本文档
```

## API 端点

Memory Server 提供以下端点：

| 端点 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/search` | GET | 搜索会话记忆 |
| `/search-all` | GET | 综合搜索（记忆+知识库） |
| `/chats` | GET | 列出所有聊天 |
| `/stats` | GET | 获取统计 |
| `/sync` | POST | 手动同步 |
| `/knowledge/search` | GET | 搜索知识库 |
| `/knowledge/list` | GET | 列出知识库 |
| `/knowledge/sync` | POST | 同步知识库 |

### 搜索示例

```bash
# 搜索会话记忆
curl "http://localhost:8765/search?chat_id=group:123456&query=阿罗娜&limit=10&rerank=true&rerank_threshold=0.3"

# 搜索知识库
curl "http://localhost:8765/knowledge/search?query=原神"

# 综合搜索
curl "http://localhost:8765/search-all?chat_id=group:123456&query=原神攻略"
```

## 阈值过滤建议

### 向量距离阈值 (vector_threshold)

向量距离越小越相似：

| 阈值 | 效果 |
|------|------|
| < 1.0 | 非常相关 |
| 1.0 - 1.5 | 较相关 |
| 1.5 | **默认值** |
| > 2.0 | 可能不相关 |

### Rerank 分数阈值 (rerank_threshold)

Rerank 分数越大越相关（经过 sigmoid 归一化到 0-1）：

| 阈值 | 效果 |
|------|------|
| 0.2-0.3 | 宽松，召回率高，可能有噪声 |
| **0.3** | **默认值，推荐** |
| 0.5+ | 严格，高精度但可能漏掉相关内容 |

```python
# 过滤示例
filtered = [r for r in results if score >= 0.3]
```
