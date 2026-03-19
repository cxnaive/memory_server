#!/usr/bin/env python3
"""
Test script for AronaReranker (ONNX INT8).
Run from workspace root: source arona/bin/activate && pytest plugins/memory_manager/tests/test_reranker.py -v
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from memory_manager.reranker import AronaReranker

def test_reranker():
    print("[Test] Testing AronaReranker (ONNX INT8)...")
    
    reranker = AronaReranker()
    
    query = "什么是阿罗娜"
    documents = [
        "阿罗娜是《蔚蓝档案》中的角色，她是什亭之匣的系统管理员。",
        "老师是夏莱的顾问，阿罗娜是他的专属助手。",
        "基沃托斯是一个由学园都市组成的地方。",
        "《蔚蓝档案》是一款由NEXON开发的游戏。",
    ]
    
    ranked = reranker.rerank(query, documents, top_k=3)
    
    print("\n[Query]", query)
    for idx, score in ranked:
        print(f"  [{score:.4f}] {documents[idx][:50]}...")
    
    print("\n[Test 2] Relevance ranking...")
    
    query2 = "阿罗娜的能力"
    docs2 = [
        "阿罗娜可以使用护盾保护老师。",
        "阿罗娜喜欢吃草莓牛奶。",
        "阿罗娜是人工智能系统管理员。",
    ]
    
    ranked2 = reranker.rerank(query2, docs2)
    print(f"\nQuery: {query2}")
    for idx, score in ranked2:
        print(f"  [{score:.4f}] {docs2[idx][:40]}...")
    
    print("\n[Test] Reranker test completed!")

if __name__ == "__main__":
    test_reranker()
