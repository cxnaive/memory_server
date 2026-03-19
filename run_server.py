#!/usr/bin/env python3
"""
Memory Server 启动脚本

Usage:
    python run_server.py [--port 8765] [--host 0.0.0.0]

Environment Variables (.env):
    MEMORY_SERVER_HOST    监听地址 (default: 0.0.0.0)
    MEMORY_SERVER_PORT    监听端口 (default: 8765)
    MEMORY_DB_PATH        LanceDB 路径 (default: ./lancedb)
    MEMORY_PATH           Memory 目录 (default: ./memory)
    MEMORY_API_KEY        API 密钥 (可选)
"""
import os
import sys
import argparse
from pathlib import Path

# 设置工作目录
WORKSPACE = Path(__file__).parent.parent.parent
os.chdir(WORKSPACE)

# 加载环境变量
from dotenv import load_dotenv
load_dotenv(WORKSPACE / '.env')

# 添加插件路径
sys.path.insert(0, str(WORKSPACE / 'plugins'))

from memory_manager.server import MemoryServer


def main():
    parser = argparse.ArgumentParser(description='Memory Server')
    parser.add_argument('--host', type=str, default=None, help='监听地址')
    parser.add_argument('--port', type=int, default=None, help='监听端口')
    parser.add_argument('--db-path', type=str, default=None, help='LanceDB 路径')
    parser.add_argument('--memory-path', type=str, default=None, help='Memory 目录')
    parser.add_argument('--api-key', type=str, default=None, help='API 密钥')
    args = parser.parse_args()

    # 从环境变量或命令行参数获取配置
    host = args.host or os.getenv('MEMORY_SERVER_HOST', '0.0.0.0')
    port = args.port or int(os.getenv('MEMORY_SERVER_PORT', '8765'))
    db_path = args.db_path or os.getenv('MEMORY_DB_PATH', './lancedb')
    memory_path = args.memory_path or os.getenv('MEMORY_PATH', './memory')
    api_key = args.api_key or os.getenv('MEMORY_API_KEY', '')

    print('=' * 60)
    print('Memory Server')
    print('=' * 60)
    print(f'工作目录: {WORKSPACE}')
    print(f'监听地址: {host}:{port}')
    print(f'数据库路径: {db_path}')
    print(f'记忆目录: {memory_path}')
    print(f'API Key: {"已配置" if api_key else "未配置"}')
    print('=' * 60)
    print()

    # 创建并启动服务器
    server = MemoryServer(
        db_path=db_path,
        memory_path=memory_path,
        api_key=api_key if api_key else None,
        host=host,
        port=port,
    )

    server.run()


if __name__ == '__main__':
    main()
