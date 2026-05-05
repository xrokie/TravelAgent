#!/usr/bin/env bash
set -euo pipefail

# Optional 4080-safe experiment branch. This is not the production default.
# Start with 2048 tokens and attention-only LoRA to reduce OOM risk.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

TRAIN_FILE="${TRAIN_FILE:-${PROJECT_ROOT}/SFT/merged_train_final_multiturn_v2.json}"
MODEL_PATH="${MODEL_PATH:-${PROJECT_ROOT}/SFT/qwen3-4b-instruct}"
OUTPUT_DIR="${OUTPUT_DIR:-${PROJECT_ROOT}/SFT/qwen3-4b-qlora-attn-experiment}"
MAX_SEQ_LENGTH="${MAX_SEQ_LENGTH:-2048}"
LORA_R="${LORA_R:-8}"
GRAD_ACCUM="${GRAD_ACCUM:-16}"

mkdir -p "${OUTPUT_DIR}"

python3 "${SCRIPT_DIR}/train_qwen_functioncall_sft.py" \
  --train_file "${TRAIN_FILE}" \
  --model_name_or_path "${MODEL_PATH}" \
  --output_dir "${OUTPUT_DIR}" \
  --max_seq_length "${MAX_SEQ_LENGTH}" \
  --per_device_train_batch_size 1 \
  --gradient_accumulation_steps "${GRAD_ACCUM}" \
  --learning_rate 1e-4 \
  --num_train_epochs 1 \
  --warmup_ratio 0.03 \
  --logging_steps 5 \
  --save_steps 500 \
  --save_total_limit 2 \
  --lr_scheduler_type cosine \
  --qlora \
  --bf16 \
  --gradient_checkpointing \
  --lora_r "${LORA_R}" \
  --lora_alpha "$((LORA_R * 2))" \
  --lora_dropout 0.05 \
  --target_modules q_proj,k_proj,v_proj,o_proj \
  --log_file "${OUTPUT_DIR}/train.log"
