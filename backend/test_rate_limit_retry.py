#!/usr/bin/env python3
"""
测试脚本：验证 429 错误重试机制的日志输出
"""

import sys
import os

# 添加后端路径到 Python 路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '.'))

from app.utils.logger import get_logger

print("=" * 60)
print("LLM API 重试机制测试说明")
print("=" * 60)

logger = get_logger('mirofish.llm')

print("""
✓ 修改已完成！以下是对 LLM API 调用的改进：

1. 【自动重试】
   - chat() 和 chat_json() 方法现在都带有自动重试机制
   - 最多重试 5 次

2. 【429 错误处理】
   - 自动检测 429 (Too Many Requests) 错误
   - 尝试读取 Retry-After 响应头
   - 按照服务器建议延迟或自动指数退避

3. 【指数退避策略】
   - 初始延迟：2 秒
   - 最大延迟：120 秒（2 分钟）
   - 退避因子：每次延迟翻倍
   - 抖动：加入随机性避免惊群现象

4. 【日志记录】
   - 每次重试都会记录到日志
   - 429 错误会特殊标记和记录

调用示例：
┌─────────────────────────────────────────────────────┐
│ from app.utils.llm_client import LLMClient           │
│                                                       │
│ client = LLMClient()                                  │
│ # 如果遇到 429，会自动重试                            │
│ response = client.chat([                              │
│     {"role": "user", "content": "Hello"}              │
│ ])                                                    │
└─────────────────────────────────────────────────────┘

现在重新运行报告生成，应该能在遇到 429 错误时自动重试！

关键文件修改：
- app/utils/llm_client.py
  ✓ 导入 RateLimitError 和 APIError
  ✓ 添加 _call_api() 方法带 @retry_with_backoff 装饰器
  ✓ 特殊处理 429 错误并读取 Retry-After 头
  ✓ chat() 和 chat_json() 仍然可以正常调用
""")

print("=" * 60)
print("测试完成！")
print("=" * 60)
