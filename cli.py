#!/usr/bin/env python3
"""
Memory Manager CLI.

Pipeline: 读取 → 清洗 → 切分 → 向量化 → 存储
"""
import argparse
from pathlib import Path

from .manager import MemoryManager


def cmd_import(args):
    """Import .md files to LanceDB."""
    manager = MemoryManager(
        db_path=args.db_path,
        memory_path=args.memory_path,
    )

    if args.chat_id:
        print(f"Syncing: {args.chat_id}")
        stats = manager.sync_chat(args.chat_id)
        print(f"\nResults: {stats}")
    else:
        memory_path = Path(args.memory_path)
        for chat_dir in sorted(memory_path.glob("*:*")):
            chat_id = chat_dir.name
            print(f"\n{'='*50}")
            print(f"Syncing: {chat_id}")
            stats = manager.sync_chat(chat_id)
            print(f"Results: {stats}")


def cmd_search(args):
    """Search memories."""
    manager = MemoryManager(
        db_path=args.db_path,
        memory_path=args.memory_path,
    )
    manager.enable_reranker()

    print(f"Query: {args.query}")
    print(f"Chat: {args.chat_id}")
    print("=" * 50)

    results = manager.search(
        chat_id=args.chat_id,
        query=args.query,
        limit=args.limit,
        rerank=args.rerank,
    )

    if not results:
        print("No results found.")
        return

    for chunk, score in results:
        print(f"\n[{chunk.source_date}] {chunk.section_title}")
        print(f"  Type: {chunk.source_type}")
        print(f"  {chunk.content[:200]}...")
        print(f"  Score: {score:.4f}")
        if chunk.mentioned_users:
            print(f"  Users: {', '.join(chunk.mentioned_users[:5])}")


def cmd_stats(args):
    """Show statistics."""
    manager = MemoryManager(
        db_path=args.db_path,
        memory_path=args.memory_path,
    )

    if args.chat_id:
        stats = manager.get_stats(args.chat_id)
        print(f"Chat {args.chat_id}:")
        print(f"  Total chunks: {stats.get('total_chunks', 0)}")
    else:
        memory_path = Path(args.memory_path)
        total = 0
        for chat_dir in sorted(memory_path.glob("*:*")):
            chat_id = chat_dir.name
            stats = manager.get_stats(chat_id)
            chunks = stats.get('total_chunks', 0)
            print(f"{chat_id}: {chunks} chunks")
            total += chunks
        print(f"\nTotal: {total} chunks")


def main():
    parser = argparse.ArgumentParser(
        description="Memory Manager - LanceDB memory management",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Sync all files for a chat
  python -m plugins.memory_manager.cli import --chat-id group:123456

  # Search memories with reranker
  python -m plugins.memory_manager.cli search "阿罗娜是谁" --chat-id group:123456 --rerank

  # Show stats
  python -m plugins.memory_manager.cli stats --chat-id group:123456
        """,
    )
    parser.add_argument("--db-path", default="./lancedb", help="LanceDB path")
    parser.add_argument("--memory-path", default="./memory", help="Memory files path")

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Import
    import_parser = subparsers.add_parser("import", help="Import .md files to LanceDB")
    import_parser.add_argument("--chat-id", help="Chat ID to import (default: all)")
    import_parser.set_defaults(func=cmd_import)

    # Search
    search_parser = subparsers.add_parser("search", help="Search memories")
    search_parser.add_argument("query", help="Search query")
    search_parser.add_argument("--chat-id", required=True, help="Chat ID")
    search_parser.add_argument("--limit", type=int, default=10, help="Max results")
    search_parser.add_argument("--rerank", action="store_true", help="Use reranker")
    search_parser.set_defaults(func=cmd_search)

    # Stats
    stats_parser = subparsers.add_parser("stats", help="Show statistics")
    stats_parser.add_argument("--chat-id", help="Chat ID (default: all)")
    stats_parser.set_defaults(func=cmd_stats)

    args = parser.parse_args()

    if args.command:
        args.func(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
