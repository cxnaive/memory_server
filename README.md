# Memory Manager Plugin

基于 LanceDB 的记忆管理系统：**读取 → 切分 → 向量化 → 存储 → Rerank 精排**

## 功能特性

- **会话记忆管理**：按 chat_id 隔离，支持群聊/私聊
- **知识库管理**：全局共享的通用知识
- **语义搜索**：向量检索 + Rerank 重排序
- **实时同步**：文件变化自动同步到数据库

## 安装

```bash
pip install -r requirements.txt
```

## 目录结构

```
plugins/memory_manager/
├── __init__.py
├── manager.py            # 核心管理器
├── models.py             # 数据模型
├── embeddings.py         # 向量化服务
├── reranker.py           # Reranker
├── chunker.py            # Markdown 切分器
├── docling_chunker.py    # Docling 切分器
├── knowledge_extractor.py
├── server.py             # HTTP API 服务
├── run_server.py         # 服务器入口
├── memory_cli.py         # CLI 客户端
├── cli.py                # 本地 CLI
├── deploy/               # 部署脚本和示例
├── tests/
├── FRAMEWORK.md          # 架构文档
├── .env.example          # 环境变量示例
└── requirements.txt
```

## 部署

### 1. 配置环境变量

复制 `.env.example` 到项目根目录的 `.env`：

```bash
cp .env.example ../../.env
```

编辑 `.env`：

```bash
# Embedding 配置
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_API_KEY=your-api-key
EMBEDDING_BASE_URL=https://api.openai.com/v1

# Rerank 配置
RERANK_PROVIDER=local    # local 或 api

# Memory Server API Key（可选）
MEMORY_API_KEY=your-secret-key
```

### 2. 设置数据和知识目录

默认目录结构：

```
workspace/
├── memory/                    # 会话记忆目录
│   ├── group:1070573670/      # 群聊记忆
│   │   ├── 2026-03-12.md
│   │   └── 2026-03-13.md
│   └── qq:user:123456/        # 私聊记忆
│       └── 2026-03-12.md
├── knowledge/                 # 知识库目录
│   ├── BlueArchive/
│   │   └── characters.md
│   └── Minecraft/
│       └── recipes.md
└── lancedb/                   # 向量数据库（自动创建）
```

**记忆文件格式** (`YYYY-MM-DD.md`)：

```markdown
# 2026-03-12 群聊记忆

## 今日概况
今天的讨论内容...

## 重要事件
- 事件 A
- 事件 B
```

**知识库文件格式** (支持 frontmatter)：

```markdown
---
domain: game
knowledge_type: fact
tags: [原神, 攻略]
---

# 原神角色攻略

## 角色推荐
...
```

完整示例见 [`deploy/knowledge_example.md`](./deploy/knowledge_example.md)。

### 3. 启动服务器

**方式一：使用部署脚本**

```bash
./deploy/start_memory_server.sh
```

**部署前需修改脚本中的路径：**

```bash
# deploy/start_memory_server.sh 和 deploy/stop_memory_server.sh
WORKSPACE="/your/workspace/path"           # 工作目录
source /your/venv/bin/activate             # Python 虚拟环境路径
```

**方式二：直接运行**

```bash
python run_server.py --port 8765
```

**方式三：systemd 服务**

```bash
# 复制服务文件
sudo cp deploy/memory-server.service /etc/systemd/system/

# 启动服务
sudo systemctl start memory-server
sudo systemctl enable memory-server
```

服务器启动后：
- API 地址：`http://localhost:8765`
- API 文档：`http://localhost:8765/docs`
- 健康检查：`http://localhost:8765/health`

### 4. 停止服务器

```bash
./deploy/stop_memory_server.sh
```

## CLI 使用

deploy目录的 `mem` 脚本用于调用 CLI：

```bash
# 部署前需修改 mem 脚本中的路径
cd /your/workspace/path
source /your/venv/bin/activate
python plugins/memory_manager/memory_cli.py "$@"
```

**CLI 示例：**

```bash
# 搜索会话记忆
./mem search group:1070573670 "原神"

# 搜索知识库
./mem knowledge "角色攻略" --domain game

# 综合搜索（带 Rerank）
./mem search-all group:1070573670 "原神" --rerank-threshold 0.5

# 查看服务器状态
./mem health

# 列出所有聊天
./mem list
```

### Python API

```python
from memory_manager import MemoryManager

manager = MemoryManager(
    db_path="./lancedb",
    memory_path="./memory",
)
manager.enable_reranker()

# 搜索
results = manager.search(
    "group:1070573670",
    "原神",
    limit=10,
    rerank=True,
    rerank_threshold=0.3,
    vector_threshold=1.5,
)

for chunk, score in results:
    print(f"[{score:.3f}] {chunk.section_title}")
    print(chunk.content[:100])
```

### HTTP API

```bash
# 搜索
curl "http://localhost:8765/search?chat_id=group:1070573670&query=原神"

# 搜索知识库
curl "http://localhost:8765/knowledge/search?query=编程"

# 综合搜索
curl "http://localhost:8765/search-all?chat_id=group:1070573670&query=原神"
```

## 搜索参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `vector_threshold` | 1.5 | 向量距离阈值（越小越相似） |
| `rerank_threshold` | 0.3 | Rerank 分数阈值（越大越相关） |
| `limit` | 10 | 最大结果数 |

## 文档

- [FRAMEWORK.md](./FRAMEWORK.md) - 架构设计文档
- [deploy/mem.md](./deploy/mem.md) - CLI 详细用法
- [deploy/prompt.md](./deploy/prompt.md) - Agent 主动调用记忆系统的提示词模板
