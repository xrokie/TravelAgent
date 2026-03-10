# Legacy Demo Files

这个目录保存旧项目入口与兼容测试脚本，避免继续污染新的工程根目录。


## 模型权重准备（SFT）

本仓库 **不包含大模型权重文件**，需要在本地手动放置：

1. 在项目根目录下创建以下目录结构（如果还不存在）：

   - `SFT/qwen3-0_6b/`
   - `SFT/qwen3-0_6b_lora_v2_last_assistant/`
   - `SFT/qwen3-0_6b_lora_v2_merged/`

2. 将对应的模型权重文件（如 `pytorch_model.bin` / `model.safetensors` / `config.json` 等）
   放入以上目录中，保持与训练脚本中加载路径一致。

3. 示例（伪代码）：

   ```python
   # 示例：在 SFT/train_qwen_lora.py 中加载本地模型
   base_model_path = "SFT/qwen3-0_6b"
   lora_model_path = "SFT/qwen3-0_6b_lora_v2_merged"
   ```
4. 准备好权重后，即可参考 `SFT/README.md` 和训练脚本（如 `train_qwen_lora.py`）
   运行对应的训练命令。