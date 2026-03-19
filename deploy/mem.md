# Memory CLI 使用指南

Memory CLI 是一个命令行工具，用于查询和管理记忆数据库。

**新功能**：支持 Rerank 重排序，提升搜索结果相关性。

## 环境变量

自动从 `.env` 文件加载：
```bash
MEMORY_API_URL=http://localhost:8765  # API 地址
MEMORY_API_KEY=arona-memory-2024       # API 密钥
```

## 命令列表

### health - 健康检查

```bash
mem health
```

输出：
```
状态: OK
监控聊天数: 7
运行时间: 123.4s
```

### search - 搜索会话记忆

```bash
mem search <chat_id> <query> [选项]
```

**参数：**
- `chat_id`: 聊天ID，如 `group:1070573670` 或 `qq:user:3883393282`
- `query`: 搜索查询文本

**选项：**
- `--limit, -l`: 最大结果数 (默认: 10)
- `--vector-threshold, -v`: 向量距离阈值 (默认: 1.5)
- `--rerank-threshold, -r`: Rerank 分数阈值 (默认: 0.3)
- `--no-rerank`: 禁用 rerank

**示例：**
```bash
mem search group:1070573670 "弗洛里迪"
mem search group:1070573670 "原神" --limit 5 --rerank-threshold 0.5
mem search group:1070573670 "原神" --no-rerank
```

### knowledge - 搜索知识库

```bash
mem knowledge <query> [选项]
```

搜索全局知识库（跨聊天共享）。

**选项：**
- `--limit, -l`: 最大结果数 (默认: 10)
- `--vector-threshold, -v`: 向量距离阈值 (默认: 1.5)
- `--rerank-threshold, -r`: Rerank 分数阈值 (默认: 0.3)
- `--no-rerank`: 禁用 rerank
- `--domain, -d`: 领域过滤 (game, academic, anime, general) 除非你的知识库超级巨大且你进行了完善的领域划分。否则不要用这个参数

**示例：**
```bash
mem knowledge "编程知识"
mem knowledge "原神" --rerank-threshold 0.4
```

### search-all - 综合搜索

```bash
mem search-all <chat_id> <query> [选项]
```

同时搜索会话记忆和知识库，合并 rerank 后返回 top K。

**参数：**
- `chat_id`: 聊天ID
- `query`: 搜索查询文本

**选项：**
- `--limit, -l`: 最终返回的最大结果数 (默认: 10)
- `--vector-threshold, -v`: 向量距离阈值 (默认: 1.5)
- `--rerank-threshold, -r`: Rerank 分数阈值 (默认: 0.3)
- `--no-rerank`: 禁用 rerank

**示例：**
```bash
mem search-all group:1070573670 "原神"
mem search-all group:1070573670 "弗洛里迪" -l 5 -r 0.5
```

**返回结构 (JSON)：**
```json
{
  "memory_results": [...],
  "memory_count": 3,
  "knowledge_results": [...],
  "knowledge_count": 2,
  "total_count": 5,
  "query": "原神",
  "chat_id": "group:1070573670"
}
```

### list - 列出聊天

```bash
mem list
```

列出所有监控的聊天目录。

### stats - 获取统计

```bash
mem stats [chat_id]
```

**示例：**
```bash
mem stats                    # 全局统计
mem stats group:1070573670   # 指定聊天统计
```

### sync - 同步数据

```bash
mem sync [chat_id]
```

**示例：**
```bash
mem sync                     # 同步所有聊天
mem sync group:1070573670    # 同步指定聊天
```

## 阈值参考

**向量距离阈值 (vector_threshold):**

| vector_threshold | 含义 |
|-----------------|------|
| < 1.0 | 非常相关 |
| 1.0 - 1.5 | 较相关 |
| **1.5** | **默认值** |
| > 2.0 | 可能不相关 |

**Rerank 分数阈值 (rerank_threshold):**

| rerank_threshold | 含义 |
|-----------------|------|
| > 0.7 | 非常相关（强推荐） |
| 0.5 - 0.7 | 较相关 |
| **0.3** | **默认值** |
| < 0.3 | 可能不相关 |

**建议**：
- 结果不够相关 → 提高 `--rerank-threshold`
- 结果太少 → 降低 `--rerank-threshold` 或用 `--no-rerank`

## 输出格式

默认文本格式，支持 JSON。**注意：`-f` 参数需放在子命令之前**：

```bash
mem -f json search group:1070573670 "测试"
mem --format json list
```

## 常用示例

```bash
# 搜索弗洛里迪相关内容
mem search group:1070573670 "弗洛里迪" -l 5

# 高质量搜索（更严格的 rerank）
mem search group:1070573670 "原神" -r 0.5

# 禁用 rerank（仅向量搜索）
mem search group:1070573670 "原神" --no-rerank

# 查看知识库内容
mem knowledge "Python"

# 检查服务器状态
mem health

# 查看所有聊天
mem list
```
