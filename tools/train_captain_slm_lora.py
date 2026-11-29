#!/usr/bin/env python3
"""LoRA SFT for Captain generative workflows on Boris and/or Supra.

Shared data: tools/data/boris_captain_sft.jsonl (breakdown/replan/chat ChatML).
Eval reuses the generative held-out cases from bench_captain_slm_candidates.py.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import torch
from datasets import Dataset
from huggingface_hub import snapshot_download
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    DataCollatorForLanguageModeling,
    Trainer,
    TrainingArguments,
)
from trl import SFTConfig, SFTTrainer

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "boris_captain_sft.jsonl"
ADHD_MIX = ROOT / "data" / "supra_captain_adhdfree_mix.jsonl"
CACHE = Path(r"C:\Users\CT\Downloads\anchor-bench-models")
OUT_ROOT = Path(r"C:\opt\cursor\artifacts")

MODELS = {
    "supra": {
        "repo": "SupraLabs/Supra2.5-Pro-Instruct",
        "local_name": "Supra2.5-Pro-Instruct",
        "out": OUT_ROOT / "supra-captain-lora-chat",
        "targets": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        "max_length": 512,
        "epochs": 6,
        "lr": 2e-4,
        "trust_remote_code": False,
    },
    "boris": {
        "repo": "opencerebral/Boris-2-Instruct",
        "local_name": "Boris-2-Instruct",
        "out": OUT_ROOT / "boris-captain-lora",
        "targets": ["qkv_proj", "o_proj", "gate_up_proj", "down_proj"],
        "max_length": 768,
        "epochs": 6,
        "lr": 2e-4,
        "trust_remote_code": True,
    },
}


def use_cuda() -> bool:
    return torch.cuda.is_available()


def train_dtype():
    if use_cuda() and torch.cuda.is_bf16_supported():
        return torch.bfloat16
    if use_cuda():
        return torch.float16
    return torch.float32


def ensure_data(path: Path | None = None) -> Path:
    data = path or DATA
    if data.exists():
        return data
    import runpy

    if data == ADHD_MIX or data.name == ADHD_MIX.name:
        runpy.run_path(str(ROOT / "data" / "build_supra_adhdfree_mix.py"), run_name="__main__")
    else:
        runpy.run_path(str(ROOT / "data" / "build_boris_captain_sft.py"), run_name="__main__")
    if not data.exists():
        raise SystemExit(f"expected data at {data}")
    return data


def ensure_model(key: str) -> Path:
    cfg = MODELS[key]
    dest = CACHE / cfg["local_name"]
    if (dest / "config.json").exists() and (
        (dest / "model.safetensors").exists() or any(dest.glob("*.safetensors"))
    ):
        return dest
    print(f"Downloading {cfg['repo']} -> {dest}", flush=True)
    snapshot_download(cfg["repo"], local_dir=str(dest))
    return dest


def load_dataset(path: Path | None = None) -> Dataset:
    data = path or DATA
    rows = []
    for line in data.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return Dataset.from_list(rows)


def patch_boris_linear_path(model) -> None:
    """Boris calls F.linear(weight) and skips module.forward — that breaks LoRA.

    Rebind `_lin` so PEFT-wrapped linears actually run.
    """
    import sys

    mod = sys.modules.get(model.__class__.__module__)
    if mod is None or not hasattr(mod, "_lin"):
        return

    def _lin_forward(x, layer):
        y = layer(x)
        return y.float() if y.dtype != torch.float32 else y

    mod._lin = _lin_forward
    print("Patched Boris `_lin` to use module.forward (LoRA-safe)", flush=True)


def train_one(key: str, *, data_path: Path | None = None, out_dir: Path | None = None) -> Path:
    cfg = MODELS[key]
    local = ensure_model(key)
    out = out_dir or cfg["out"]
    out.mkdir(parents=True, exist_ok=True)
    data_path = ensure_data(data_path)

    print(f"\n=== Training {key}: {cfg['repo']} ===", flush=True)
    print(f"data={data_path}", flush=True)
    tok = AutoTokenizer.from_pretrained(
        str(local),
        trust_remote_code=cfg["trust_remote_code"],
    )
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    cuda = use_cuda()
    dtype = train_dtype()
    print(f"device={'cuda' if cuda else 'cpu'} dtype={dtype}", flush=True)
    model = AutoModelForCausalLM.from_pretrained(
        str(local),
        trust_remote_code=cfg["trust_remote_code"],
        torch_dtype=dtype,
        device_map="auto" if cuda else "cpu",
    )
    model.config.use_cache = False
    if key == "boris":
        patch_boris_linear_path(model)

    peft_config = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=cfg["targets"],
    )

    raw = load_dataset(data_path)

    def to_text(ex: dict) -> dict:
        text = tok.apply_chat_template(
            ex["messages"],
            tokenize=False,
            add_generation_prompt=False,
        )
        return {"text": text}

    ds = raw.map(to_text, remove_columns=raw.column_names)
    print(f"examples={len(ds)} epochs={cfg['epochs']} max_length={cfg['max_length']}", flush=True)

    bf16 = bool(cuda and dtype == torch.bfloat16)
    fp16 = bool(cuda and dtype == torch.float16)
    batch = 4 if cuda else 1
    grad_accum = 2 if cuda else 4

    t0 = time.perf_counter()
    # Boris custom code breaks TRL's fused LM-head path — use plain HF Trainer.
    if key == "boris":
        model = get_peft_model(model, peft_config)
        model.print_trainable_parameters()

        def tokenize(ex: dict) -> dict:
            enc = tok(
                ex["text"],
                truncation=True,
                max_length=cfg["max_length"],
                padding=False,
            )
            enc["labels"] = enc["input_ids"].copy()
            return enc

        tokenized = ds.map(tokenize, remove_columns=["text"])
        collator = DataCollatorForLanguageModeling(tok, mlm=False)
        args = TrainingArguments(
            output_dir=str(out),
            num_train_epochs=cfg["epochs"],
            per_device_train_batch_size=batch,
            gradient_accumulation_steps=grad_accum,
            learning_rate=cfg["lr"],
            lr_scheduler_type="cosine",
            warmup_steps=5,
            logging_steps=5,
            save_strategy="epoch",
            save_total_limit=2,
            bf16=bf16,
            fp16=fp16,
            optim="adamw_torch",
            report_to="none",
            seed=42,
            use_cpu=not cuda,
            dataloader_num_workers=0,
            gradient_checkpointing=False,
            remove_unused_columns=False,
        )
        trainer = Trainer(
            model=model,
            args=args,
            train_dataset=tokenized,
            data_collator=collator,
        )
        trainer.train()
        trainer.save_model(str(out / "final"))
    else:
        args = SFTConfig(
            output_dir=str(out),
            num_train_epochs=cfg["epochs"],
            per_device_train_batch_size=batch,
            gradient_accumulation_steps=grad_accum,
            learning_rate=cfg["lr"],
            lr_scheduler_type="cosine",
            warmup_steps=5,
            logging_steps=5,
            save_strategy="epoch",
            save_total_limit=2,
            bf16=bf16,
            fp16=fp16,
            optim="adamw_torch",
            max_length=cfg["max_length"],
            packing=False,
            report_to="none",
            seed=42,
            use_cpu=not cuda,
            dataloader_num_workers=0,
            dataset_text_field="text",
            assistant_only_loss=False,
            completion_only_loss=False,
            gradient_checkpointing=cuda,
            activation_checkpointing=False,
        )
        trainer = SFTTrainer(
            model=model,
            args=args,
            train_dataset=ds,
            processing_class=tok,
            peft_config=peft_config,
        )
        trainer.train()
        trainer.save_model(str(out / "final"))

    minutes = (time.perf_counter() - t0) / 60
    print(f"Train done in {minutes:.1f} min", flush=True)
    tok.save_pretrained(str(out / "final"))
    meta = {
        "base": cfg["repo"],
        "local_base": str(local),
        "adapter": str(out / "final"),
        "minutes": minutes,
        "epochs": cfg["epochs"],
        "examples": len(ds),
    }
    (out / "train_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return out / "final"


def load_tuned(key: str, adapter: Path):
    cfg = MODELS[key]
    local = ensure_model(key)
    tok = AutoTokenizer.from_pretrained(
        str(local),
        trust_remote_code=cfg["trust_remote_code"],
    )
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    cuda = use_cuda()
    base = AutoModelForCausalLM.from_pretrained(
        str(local),
        trust_remote_code=cfg["trust_remote_code"],
        torch_dtype=train_dtype(),
        device_map="auto" if cuda else "cpu",
    )
    if key == "boris":
        patch_boris_linear_path(base)
    model = PeftModel.from_pretrained(base, str(adapter))
    model.eval()
    return tok, model


def generate(tok, model, system: str, user: str, *, temperature: float, n_predict: int) -> tuple[str, dict]:
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    try:
        enc = tok.apply_chat_template(
            messages,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
            tokenize=True,
        )
        inputs = {k: v for k, v in enc.items() if k in ("input_ids", "attention_mask")}
    except Exception:  # noqa: BLE001
        prompt = (
            f"<|im_start|>system\n{system}<|im_end|>\n"
            f"<|im_start|>user\n{user}<|im_end|>\n"
            f"<|im_start|>assistant\n"
        )
        inputs = tok(prompt, return_tensors="pt")

    inputs = {k: v.to(model.device) for k, v in inputs.items()}
    in_len = inputs["input_ids"].shape[1]
    gen_kwargs = {
        "max_new_tokens": n_predict,
        "do_sample": temperature > 0,
        "repetition_penalty": 1.1,
    }
    if temperature > 0:
        gen_kwargs["temperature"] = temperature
    else:
        gen_kwargs["do_sample"] = False

    t0 = time.perf_counter()
    with torch.inference_mode():
        try:
            out = model.generate(
                **inputs,
                **gen_kwargs,
                stop_strings=["<|im_end|>", "<|eos|>"],
                tokenizer=tok,
            )
        except TypeError:
            out = model.generate(**inputs, **gen_kwargs)
    latency = (time.perf_counter() - t0) * 1000
    text = tok.decode(out[0, in_len:], skip_special_tokens=True)
    for s in ("<|im_end|>", "<|eos|>"):
        text = text.split(s)[0]
    text = text.strip()
    n = int(out.shape[1] - in_len)
    tps = n / (latency / 1000.0) if latency > 0 else 0.0
    return text, {"latency_ms": latency, "completion_tokens": n, "tokens_per_sec": tps}


def evaluate(key: str, adapter: Path) -> dict:
    # Import scoring + cases from the existing bench module
    sys.path.insert(0, str(ROOT))
    from bench_captain_slm_candidates import CASES, score_case

    print(f"\n=== Eval tuned {key} ===", flush=True)
    tok, model = load_tuned(key, adapter)
    rows = []
    for case in CASES:
        print(f"  [{key}] {case['id']} ...", flush=True)
        text, timings = generate(
            tok,
            model,
            case["system"],
            case["user"],
            temperature=case["temperature"],
            n_predict=case["n_predict"],
        )
        ok, score, notes = score_case(case, text)
        row = {
            "model": f"{key}-lora",
            "case_id": case["id"],
            "ok_json": ok if case["kind"] != "chat" else True,
            "score": score,
            "latency_ms": timings["latency_ms"],
            "tokens_per_sec": timings["tokens_per_sec"],
            "tokens_predicted": timings["completion_tokens"],
            "notes": notes,
            "output": text[:1200],
        }
        rows.append(row)
        print(
            f"    score={score:.2f} {timings['latency_ms']:.0f}ms "
            f"{timings['tokens_per_sec']:.1f} t/s notes={notes}",
            flush=True,
        )
    mean = sum(r["score"] for r in rows) / len(rows)
    return {
        "model": f"{key}-lora",
        "adapter": str(adapter),
        "mean_score": round(mean, 3),
        "mean_latency_ms": round(sum(r["latency_ms"] for r in rows) / len(rows), 1),
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--models",
        nargs="+",
        choices=list(MODELS) + ["both"],
        default=["both"],
    )
    parser.add_argument("--skip-train", action="store_true")
    parser.add_argument("--skip-eval", action="store_true")
    parser.add_argument(
        "--data",
        type=Path,
        default=None,
        help="SFT JSONL path (default: hand mix). Use data/supra_captain_adhdfree_mix.jsonl for adhdfree.",
    )
    parser.add_argument(
        "--adhdfree",
        action="store_true",
        help="Shortcut: train on supra_captain_adhdfree_mix.jsonl (builds it if missing).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Override adapter output dir (useful for adhdfree run).",
    )
    args = parser.parse_args()

    data_path = ADHD_MIX if args.adhdfree else args.data
    if data_path is None:
        data_path = DATA
    ensure_data(data_path)

    keys = list(MODELS) if "both" in args.models else args.models
    out_dir = args.out
    if out_dir is None and args.adhdfree and "supra" in keys:
        out_dir = OUT_ROOT / "supra-captain-lora-adhdfree"

    results = []
    for key in keys:
        adapter_root = out_dir if (out_dir and key == "supra") else MODELS[key]["out"]
        adapter = adapter_root / "final"
        if not args.skip_train:
            adapter = train_one(
                key,
                data_path=data_path if key == "supra" else DATA,
                out_dir=adapter_root if key == "supra" else None,
            )
        elif not adapter.exists():
            raise SystemExit(f"missing adapter {adapter}; run without --skip-train")
        if not args.skip_eval:
            results.append(evaluate(key, adapter))

    if results:
        out_json = OUT_ROOT / "captain-slm-lora-eval.json"
        out_md = OUT_ROOT / "captain-slm-lora-eval.md"
        prior = {
            "Supra2.5-Pro-Instruct-Q8": 0.625,
            "Boris-2-Instruct": 0.188,
        }
        payload = {"prior_untuned_mean": prior, "tuned": results}
        out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        lines = [
            "# Captain SLM LoRA tune (Boris + Supra)",
            "",
            "Same generative cases: breakdown / replan / chat.",
            "",
            "| Model | Mean score | Mean latency |",
            "|---|---:|---:|",
            f"| Untuned Supra Q8 | {prior['Supra2.5-Pro-Instruct-Q8']:.3f} | ~954 ms |",
            f"| Untuned Boris-2-Instruct | {prior['Boris-2-Instruct']:.3f} | ~115 s |",
        ]
        for r in results:
            lines.append(
                f"| **{r['model']}** | **{r['mean_score']:.3f}** | {r['mean_latency_ms']:.0f} ms |"
            )
        lines.append("")
        for r in results:
            lines.append(f"## {r['model']}")
            for row in r["rows"]:
                lines.append(
                    f"- **{row['case_id']}**: score={row['score']:.2f}, "
                    f"{row['latency_ms']:.0f} ms — {', '.join(row['notes']) or 'ok'}"
                )
                lines.append(f"  - output: `{row['output'][:180].replace(chr(10), ' / ')}`")
            lines.append("")
        out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {out_json}", flush=True)
        print(f"Wrote {out_md}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
