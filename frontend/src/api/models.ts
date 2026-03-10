export interface ModelOption {
  id: string;
  name: string;
  description?: string;
  default?: boolean;
}

export const STATIC_MODELS: ModelOption[] = [
  {
    id: "qwen3-0_6b_lora_v2_merged",
    name: "Qwen3-0.6B LoRA（本地）",
    description: "本地微调旅行助手模型，默认推荐。",
    default: true,
  },
];

