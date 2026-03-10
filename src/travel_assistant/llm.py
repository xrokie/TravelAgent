from __future__ import annotations

from typing import Any, Dict, List, Optional

from .local_model import get_local_model_runner


class LLMManager:
    """统一管理本地 Qwen SFT 模型的调用接口。"""

    def __init__(self) -> None:
        self.models: Dict[str, Dict[str, Any]] = {
            "qwen3-local": {"provider": "local"},
            "qwen-plus": {"provider": "local"},
            "qwen-32b": {"provider": "local"},
            "qwen-14b": {"provider": "local"},
            "deepseek-v3": {"provider": "local"},
            "deepseek-r1": {"provider": "local"},
            "glm-4.5": {"provider": "local"},
        }

    def get_available_models(self) -> List[str]:
        return list(self.models.keys())

    def call_model(
        self,
        model_name: str,
        prompt: Optional[str] = None,
        system_prompt: Optional[str] = None,
        messages: Optional[List[Dict[str, Any]]] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_call_handler: Any = None,
        stream: bool = False,
        show_thinking: bool = True,
    ) -> str:
        if model_name not in self.models:
            raise ValueError(f"模型 '{model_name}' 不存在。可用模型: {self.get_available_models()}")

        final_messages = list(messages) if messages is not None else []
        if messages is None:
            if system_prompt:
                final_messages.append({"role": "system", "content": system_prompt})
            if prompt:
                final_messages.append({"role": "user", "content": prompt})

        runner = get_local_model_runner()
        content, _ = runner.generate(final_messages, tools=tools)
        if stream:
            print(content)
        return content


llm_manager = LLMManager()


def call_llm(
    model_name: str,
    prompt: Optional[str] = None,
    system_prompt: Optional[str] = None,
    messages: Optional[List[Dict[str, Any]]] = None,
    tools: Optional[List[Dict[str, Any]]] = None,
    stream: bool = False,
    show_thinking: bool = True,
) -> str:
    return llm_manager.call_model(
        model_name=model_name,
        prompt=prompt,
        system_prompt=system_prompt,
        messages=messages,
        tools=tools,
        stream=stream,
        show_thinking=show_thinking,
    )


def get_model_list() -> List[str]:
    return llm_manager.get_available_models()
