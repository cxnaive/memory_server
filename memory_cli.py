#!/usr/bin/env python3
"""
Memory CLI - Agent 友好的命令行接口

Usage:
    mem search <chat_id> <query> [--limit 10] [--vector-threshold 1.5] [--rerank-threshold 0.3]
    mem knowledge <query> [--limit 10] [--vector-threshold 1.5] [--rerank-threshold 0.3]
    mem list
    mem stats [chat_id]
    mem sync [chat_id]
    mem health

Environment Variables:
    MEMORY_API_URL    API 地址 (default: http://localhost:8765)
    MEMORY_API_KEY    API 密钥
"""
import os
import sys
import json
import argparse
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode

# 加载 .env 文件
def load_env():
    env_file = Path(__file__).parent.parent.parent / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip()
                if key and key not in os.environ:
                    os.environ[key] = value

load_env()


class MemoryClient:
    """Memory API 客户端"""

    def __init__(self, base_url: str = None, api_key: str = None):
        self.base_url = (base_url or os.getenv("MEMORY_API_URL", "http://localhost:8765")).rstrip("/")
        self.api_key = api_key or os.getenv("MEMORY_API_KEY", "")

    def _request(self, method: str, path: str, params: dict = None) -> dict:
        """发送 HTTP 请求"""
        url = f"{self.base_url}{path}"
        if params:
            params = {k: v for k, v in params.items() if v is not None}
            if params:
                url += "?" + urlencode(params)

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key

        req = Request(url, data=None, headers=headers, method=method)

        try:
            with urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            try:
                body = e.read().decode("utf-8")
            except:
                body = ""
            return {"error": str(e), "body": body}
        except Exception as e:
            return {"error": str(e)}

    def health(self) -> dict:
        """健康检查"""
        return self._request("GET", "/health")

    def search(
        self, chat_id: str, query: str, limit: int = 10,
        vector_threshold: float = 1.5, rerank: bool = True, rerank_threshold: float = 0.3
    ) -> dict:
        """搜索会话记忆"""
        return self._request("GET", "/search", {
            "chat_id": chat_id,
            "query": query,
            "limit": limit,
            "vector_threshold": vector_threshold,
            "rerank": rerank,
            "rerank_threshold": rerank_threshold,
        })

    def search_knowledge(
        self, query: str, limit: int = 10,
        vector_threshold: float = 1.5, rerank: bool = True, rerank_threshold: float = 0.3, domain: str = None
    ) -> dict:
        """搜索知识库"""
        return self._request("GET", "/knowledge/search", {
            "query": query,
            "limit": limit,
            "vector_threshold": vector_threshold,
            "domain": domain,
            "rerank": rerank,
            "rerank_threshold": rerank_threshold,
        })

    def search_all(
        self, chat_id: str, query: str, limit: int = 10,
        vector_threshold: float = 1.5, rerank: bool = True, rerank_threshold: float = 0.3
    ) -> dict:
        """同时搜索会话记忆和知识库"""
        return self._request("GET", "/search-all", {
            "chat_id": chat_id,
            "query": query,
            "limit": limit,
            "vector_threshold": vector_threshold,
            "rerank": rerank,
            "rerank_threshold": rerank_threshold,
        })

    def list_chats(self) -> dict:
        """列出所有聊天"""
        return self._request("GET", "/chats")

    def list_knowledge(self) -> dict:
        """列出知识库"""
        return self._request("GET", "/knowledge/list")

    def stats(self, chat_id: str = None) -> dict:
        """获取统计"""
        return self._request("GET", "/stats", {"chat_id": chat_id} if chat_id else None)

    def sync(self, chat_id: str = None) -> dict:
        """同步聊天"""
        return self._request("POST", "/sync", {"chat_id": chat_id} if chat_id else None)

    def sync_knowledge(self) -> dict:
        """同步知识库"""
        return self._request("POST", "/knowledge/sync")


def format_output(data: dict, fmt: str = "text") -> str:
    """格式化输出"""
    if fmt == "json":
        return json.dumps(data, ensure_ascii=False, indent=2)

    if "error" in data:
        return f"Error: {data['error']}"

    lines = []

    if "status" in data and data.get("status") == "ok" and "watched_chats" in data:
        # health
        lines.append(f"状态: OK")
        lines.append(f"监控聊天数: {data['watched_chats']}")
        lines.append(f"运行时间: {data['uptime']:.1f}s")

    elif "results" in data:
        lines.append(f"找到 {data.get('count', len(data['results']))} 条结果:")
        for r in data["results"]:
            score = r.get("score", 0)
            date = r.get("source_date", r.get("domain", ""))
            title = r.get("section_title", r.get("title", ""))
            content = r.get("content", "")[:80].replace("\n", " ")
            lines.append(f"  [{score:.3f}] {date} | {title}")
            lines.append(f"      {content}...")

    elif "chats" in data:
        lines.append(f"共 {data.get('count', len(data['chats']))} 个聊天:")
        for c in data["chats"]:
            lines.append(f"  - {c['chat_id']}: {c['file_count']} 个文件")

    elif "knowledge" in data:
        lines.append(f"共 {data.get('count', len(data['knowledge']))} 条知识:")
        for k in data["knowledge"]:
            ktype = k.get("knowledge_type", "?")
            domain = k.get("domain", "")
            lines.append(f"  - [{ktype}] [{domain}] {k['title']}")

    elif "memory_results" in data and "knowledge_results" in data:
        # search-all 结果
        lines.append(f"总共找到 {data.get('total_count', 0)} 条结果:")
        lines.append(f"")
        lines.append(f"=== 会话记忆 ({data.get('memory_count', 0)} 条) ===")
        for r in data["memory_results"]:
            score = r.get("score", 0)
            date = r.get("source_date", "")
            title = r.get("section_title", "")
            content = r.get("content", "")[:80].replace("\n", " ")
            lines.append(f"  [{score:.3f}] {date} | {title}")
            lines.append(f"      {content}...")
        lines.append(f"")
        lines.append(f"=== 知识库 ({data.get('knowledge_count', 0)} 条) ===")
        for k in data["knowledge_results"]:
            score = k.get("score", 0)
            domain = k.get("domain", "")
            title = k.get("title", "")
            content = k.get("content", "")[:80].replace("\n", " ")
            lines.append(f"  [{score:.3f}] [{domain}] {title}")
            lines.append(f"      {content}...")

    elif "total_chunks" in data:
        lines.append(f"总 chunks: {data['total_chunks']}")
        if data.get("chat_id"):
            lines.append(f"Chat: {data['chat_id']}")

    elif "status" in data:
        lines.append(f"状态: {data['status']}")
        if "stats" in data:
            stats = data["stats"]
            if isinstance(stats, dict):
                lines.append(f"  新增: {stats.get('added', 0)}")
                lines.append(f"  更新: {stats.get('updated', 0)}")
                lines.append(f"  删除: {stats.get('deleted', 0)}")

    else:
        lines.append(json.dumps(data, ensure_ascii=False, indent=2))

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Memory CLI - Agent 友好的命令行接口",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    mem search group:1070573670 "弗洛里迪"
    mem search group:1070573670 "原神" --limit 5 --vector-threshold 1.0
    mem search-all group:1070573670 "原神"
    mem knowledge "编程知识"
    mem list
    mem stats
    mem sync
    mem health
        """,
    )
    parser.add_argument("--format", "-f", choices=["json", "text"], default="json", help="输出格式")
    parser.add_argument("--url", "-u", help="API 地址 (或 MEMORY_API_URL)")
    parser.add_argument("--key", "-k", help="API 密钥 (或 MEMORY_API_KEY)")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # health 命令
    subparsers.add_parser("health", help="健康检查")

    # search 命令
    search_parser = subparsers.add_parser("search", help="搜索会话记忆")
    search_parser.add_argument("chat_id", help="聊天ID")
    search_parser.add_argument("query", help="搜索查询")
    search_parser.add_argument("--limit", "-l", type=int, default=10, help="最大结果数")
    search_parser.add_argument("--vector-threshold", "-v", type=float, default=1.5, help="向量距离阈值")
    search_parser.add_argument("--rerank-threshold", "-r", type=float, default=0.3, help="Rerank 分数阈值")
    search_parser.add_argument("--no-rerank", action="store_true", help="禁用 Reranker")

    # knowledge 命令
    knowledge_parser = subparsers.add_parser("knowledge", help="搜索知识库")
    knowledge_parser.add_argument("query", help="搜索查询")
    knowledge_parser.add_argument("--limit", "-l", type=int, default=10, help="最大结果数")
    knowledge_parser.add_argument("--vector-threshold", "-v", type=float, default=1.5, help="向量距离阈值")
    knowledge_parser.add_argument("--rerank-threshold", "-r", type=float, default=0.3, help="Rerank 分数阈值")
    knowledge_parser.add_argument("--domain", "-d", help="领域过滤")
    knowledge_parser.add_argument("--no-rerank", action="store_true", help="禁用 Reranker")

    # search-all 命令
    search_all_parser = subparsers.add_parser("search-all", help="同时搜索会话记忆和知识库")
    search_all_parser.add_argument("chat_id", help="聊天ID")
    search_all_parser.add_argument("query", help="搜索查询")
    search_all_parser.add_argument("--limit", "-l", type=int, default=10, help="最终返回的最大结果数")
    search_all_parser.add_argument("--vector-threshold", "-v", type=float, default=1.5, help="向量距离阈值")
    search_all_parser.add_argument("--rerank-threshold", "-r", type=float, default=0.3, help="Rerank 分数阈值")
    search_all_parser.add_argument("--no-rerank", action="store_true", help="禁用 Reranker")

    # list 命令
    subparsers.add_parser("list", help="列出所有聊天")

    # stats 命令
    stats_parser = subparsers.add_parser("stats", help="获取统计")
    stats_parser.add_argument("chat_id", nargs="?", help="聊天ID (可选)")

    # sync 命令
    sync_parser = subparsers.add_parser("sync", help="同步")
    sync_parser.add_argument("chat_id", nargs="?", help="聊天ID (可选，不指定则同步所有)")

    args = parser.parse_args()

    client = MemoryClient(base_url=args.url, api_key=args.key)

    result = None
    if args.command == "health":
        result = client.health()
    elif args.command == "search":
        result = client.search(
            args.chat_id, args.query, args.limit,
            args.vector_threshold, rerank=not args.no_rerank, rerank_threshold=args.rerank_threshold
        )
    elif args.command == "knowledge":
        result = client.search_knowledge(
            args.query, args.limit,
            args.vector_threshold, rerank=not args.no_rerank, rerank_threshold=args.rerank_threshold, domain=args.domain
        )
    elif args.command == "search-all":
        result = client.search_all(
            args.chat_id, args.query, args.limit,
            args.vector_threshold, rerank=not args.no_rerank, rerank_threshold=args.rerank_threshold
        )
    elif args.command == "list":
        result = client.list_chats()
    elif args.command == "stats":
        result = client.stats(args.chat_id)
    elif args.command == "sync":
        result = client.sync(args.chat_id)

    print(format_output(result, args.format))


if __name__ == "__main__":
    main()
