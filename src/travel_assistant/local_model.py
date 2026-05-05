from __future__ import annotations

import inspect
import json
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import settings

TOOL_CALL_PATTERN = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)
THINK_BLOCK_PATTERN = re.compile(r"<think>\s*.*?\s*</think>\s*", re.DOTALL)
SPECIAL_TOKEN_PATTERN = re.compile(r"</?tool_response>|<\|im_end\|>|<\|endoftext\|>")
torch = None
AutoModelForCausalLM = None
AutoTokenizer = None


def _ensure_ml_dependencies():
    global torch, AutoModelForCausalLM, AutoTokenizer
    if torch is not None and AutoModelForCausalLM is not None and AutoTokenizer is not None:
        return
    try:
        import torch as torch_module
        from transformers import AutoModelForCausalLM as model_cls
        from transformers import AutoTokenizer as tokenizer_cls
    except Exception as exc:
        raise RuntimeError(
            "本地模型依赖未安装或当前平台不可用。请在 4080/Linux 训练推理环境安装 torch/transformers，"
            "非推理 API 可继续使用。"
        ) from exc
    torch = torch_module
    AutoModelForCausalLM = model_cls
    AutoTokenizer = tokenizer_cls


def extract_assistant_content(decoded: str) -> str:
    start_tag = "<|im_start|>assistant"
    end_tag = "<|im_end|>"
    if start_tag in decoded:
        last_start = decoded.rfind(start_tag)
        content = decoded[last_start + len(start_tag) :]
        if content.startswith("\n"):
            content = content[1:]
        if end_tag in content:
            content = content.split(end_tag, 1)[0]
        return content.strip()
    return decoded.strip()


def sanitize_assistant_text(text: str) -> str:
    cleaned = THINK_BLOCK_PATTERN.sub("", text)
    cleaned = SPECIAL_TOKEN_PATTERN.sub("", cleaned)
    cleaned = strip_tool_call_blocks(cleaned)
    return cleaned.strip()


def extract_tool_calls(text: str) -> List[Dict[str, Any]]:
    tool_calls: List[Dict[str, Any]] = []
    for match in TOOL_CALL_PATTERN.finditer(text):
        raw = match.group(1).strip()
        try:
            payload = json.loads(raw)
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue
        name = str(payload.get("name", "")).strip()
        arguments = payload.get("arguments") or {}
        if not name:
            continue
        if not isinstance(arguments, dict):
            arguments = {}
        tool_calls.append({"name": name, "arguments": arguments})
    return tool_calls


def strip_tool_call_blocks(text: str) -> str:
    return TOOL_CALL_PATTERN.sub("", text).strip()


class LocalQwenRunner:
    def __init__(self, model_path: Path):
        self.model_path = str(model_path)
        self.tokenizer = None
        self.model = None
        self.runtime_device = self._resolve_runtime_device()

    def _resolve_runtime_device(self) -> str:
        _ensure_ml_dependencies()
        if settings.local_model_device:
            return settings.local_model_device
        return "cuda" if torch.cuda.is_available() else "cpu"

    def _resolve_torch_dtype(self):
        _ensure_ml_dependencies()
        if not self.runtime_device.startswith("cuda"):
            return None
        if torch.cuda.is_bf16_supported():
            return torch.bfloat16
        return torch.float16

    def _supports_tools_kw(self) -> bool:
        return self._supports_chat_template_kw("tools")

    def _supports_enable_thinking_kw(self) -> bool:
        return self._supports_chat_template_kw("enable_thinking")

    def _supports_chat_template_kw(self, name: str) -> bool:
        try:
            sig = inspect.signature(self.tokenizer.apply_chat_template)
            return any(param.name == name for param in sig.parameters.values())
        except Exception:
            return False

    def _ensure_loaded(self) -> None:
        _ensure_ml_dependencies()
        if self.tokenizer is not None and self.model is not None:
            return

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_path,
            trust_remote_code=True,
            local_files_only=settings.local_model_local_files_only,
        )
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        model_kwargs: Dict[str, Any] = {
            "trust_remote_code": True,
            "local_files_only": settings.local_model_local_files_only,
            "torch_dtype": self._resolve_torch_dtype(),
        }
        if settings.local_model_device_map_auto and self.runtime_device.startswith("cuda"):
            model_kwargs["device_map"] = "auto"

        self.model = AutoModelForCausalLM.from_pretrained(self.model_path, **model_kwargs)
        if not (settings.local_model_device_map_auto and self.runtime_device.startswith("cuda")):
            self.model = self.model.to(self.runtime_device)
        self.model.eval()
        if hasattr(self.model, "config"):
            self.model.config.use_cache = True
        if hasattr(self.model, "generation_config"):
            # Avoid transformers warnings when forcing deterministic decoding.
            self.model.generation_config.temperature = None
            self.model.generation_config.top_p = None
            self.model.generation_config.top_k = None

    def _prepare_inputs(self, messages: List[Dict[str, Any]], tools: Optional[List[Dict[str, Any]]]):
        self._ensure_loaded()
        kwargs: Dict[str, Any] = {
            "tokenize": True,
            "add_generation_prompt": True,
            "return_tensors": "pt",
        }
        if tools and self._supports_tools_kw():
            kwargs["tools"] = tools
        if self._supports_enable_thinking_kw():
            kwargs["enable_thinking"] = False
        inputs = self.tokenizer.apply_chat_template(messages, **kwargs)

        if isinstance(inputs, torch.Tensor):
            return {"input_ids": inputs.to(self.runtime_device)}
        if isinstance(inputs, dict):
            return {key: value.to(self.runtime_device) for key, value in inputs.items()}
        raise TypeError(f"无法处理的 tokenizer 输出类型: {type(inputs)}")

    def _resolve_eos_token_id(self):
        eos_ids: List[int] = []
        if self.tokenizer.eos_token_id is not None:
            eos_ids.append(self.tokenizer.eos_token_id)
        try:
            im_end_id = self.tokenizer.convert_tokens_to_ids("<|im_end|>")
            if isinstance(im_end_id, int) and im_end_id != -1 and im_end_id not in eos_ids:
                eos_ids.append(im_end_id)
        except Exception:
            pass
        if not eos_ids:
            return None
        if len(eos_ids) == 1:
            return eos_ids[0]
        return eos_ids

    def generate(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        max_new_tokens: Optional[int] = None,
    ) -> Tuple[str, float]:
        model_inputs = self._prepare_inputs(messages, tools)
        input_len = model_inputs["input_ids"].shape[-1]

        with torch.inference_mode():
            start_ts = time.time()
            output_ids = self.model.generate(
                **model_inputs,
                max_new_tokens=max_new_tokens or settings.local_model_max_new_tokens,
                do_sample=False,
                eos_token_id=self._resolve_eos_token_id(),
                pad_token_id=self.tokenizer.pad_token_id,
            )
            end_ts = time.time()

        gen_only = output_ids[0][input_len:]
        generated_text = self.tokenizer.decode(gen_only, skip_special_tokens=False)
        return extract_assistant_content(generated_text), (end_ts - start_ts) * 1000.0


@lru_cache(maxsize=4)
def get_local_model_runner(model_path: Optional[str] = None) -> LocalQwenRunner:
    resolved = Path(model_path) if model_path else settings.local_model_path
    return LocalQwenRunner(resolved)
