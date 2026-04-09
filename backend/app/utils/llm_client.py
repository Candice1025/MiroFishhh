"""
LLM客户端封装
统一使用OpenAI格式调用
"""

import json
import re
import time
from typing import Optional, Dict, Any, List
from openai import OpenAI, RateLimitError, APIError

from ..config import Config
from ..utils.logger import get_logger
from ..utils.retry import retry_with_backoff


class LLMClient:
    """LLM客户端"""
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None
    ):
        self.api_key = api_key or Config.LLM_API_KEY
        self.base_url = base_url or Config.LLM_BASE_URL
        self.model = model or Config.LLM_MODEL_NAME
        
        if not self.api_key:
            raise ValueError("LLM_API_KEY 未配置")
        
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )
        self._logger = get_logger('mirofish.llm')
    
    @retry_with_backoff(
        max_retries=5,
        initial_delay=2.0,  # 增加初始延迟，因为会处理 429
        max_delay=120.0,    # 最长延迟 2 分钟
        backoff_factor=2.0,
        jitter=True,
        exceptions=(Exception,),
        on_retry=lambda e, retry_count: get_logger('mirofish.llm').warning(
            f"LLM API 调用失败 (重试 {retry_count}/5): {str(e)}"
        )
    )
    def _call_api(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
        response_format: Optional[Dict] = None
    ) -> str:
        """
        内部 API 调用方法，带重试机制
        
        针对 429 (Too Many Requests) 错误会自动延迟并重试
        
        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大token数
            response_format: 响应格式（如JSON模式）
            
        Returns:
            模型响应文本
        """
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        
        if response_format:
            kwargs["response_format"] = response_format
        
        try:
            response = self.client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content
            # 部分模型（如MiniMax M2.5）会在content中包含<think>思考内容，需要移除
            content = re.sub(r'<think>[\s\S]*?</think>', '', content).strip()
            return content
        except RateLimitError as e:
            # 429 Too Many Requests 错误，尝试从响应头获取 Retry-After
            retry_after = getattr(e.response, 'headers', {}).get('retry-after', None) if hasattr(e, 'response') else None
            if retry_after:
                try:
                    delay = float(retry_after)
                    self._logger.warning(f"触发速率限制 (429)，服务器建议延迟 {delay} 秒")
                    time.sleep(min(delay, 120))  # 最多等待 2 分钟
                except (ValueError, TypeError):
                    pass
            raise  # 重新抛出异常让装饰器处理重试
        except APIError as e:
            # 其他 API 错误
            self._logger.error(f"API 错误: {str(e)}")
            raise
    
    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
        response_format: Optional[Dict] = None
    ) -> str:
        """
        发送聊天请求（带自动重试）
        
        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大token数
            response_format: 响应格式（如JSON模式）
            
        Returns:
            模型响应文本
        """
        return self._call_api(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format
        )
    
    def chat_json(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 4096
    ) -> Dict[str, Any]:
        """
        发送聊天请求并返回JSON
        
        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大token数
            
        Returns:
            解析后的JSON对象
        """
        # 尝试使用 JSON 模式（仅 GPT 模型稳定支持，其他模型尝试兼容）
        use_json_mode = self.model.startswith(('gpt-', 'o1-', 'o3-'))
        
        try:
            response = self.chat(
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"} if use_json_mode else None
            )
        except Exception as e:
            # 如果 JSON 模式调用失败，回退到普通模式
            if use_json_mode:
                get_logger('mirofish.llm').warning(f"JSON 模式调用失败，回退到普通模式: {str(e)}")
                response = self.chat(
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=None
                )
            else:
                raise e
        
        # 清理markdown代码块标记
        cleaned_response = response.strip()
        # 匹配 ```json ... ``` 或 ``` ... ```
        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', cleaned_response, re.IGNORECASE)
        if json_match:
            cleaned_response = json_match.group(1)
        else:
            # 如果没有代码块，尝试直接清理首尾标记
            cleaned_response = re.sub(r'^```(?:json)?\s*\n?', '', cleaned_response, flags=re.IGNORECASE)
            cleaned_response = re.sub(r'\n?```\s*$', '', cleaned_response)
        
        cleaned_response = cleaned_response.strip()

        try:
            return json.loads(cleaned_response)
        except json.JSONDecodeError as e:
            get_logger('mirofish.llm').error(f"JSON 解析失败: {str(e)}\n内容: {cleaned_response}")
            raise ValueError(f"模型响应不是有效的 JSON 格式: {str(e)}")

