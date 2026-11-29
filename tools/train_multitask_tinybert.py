#!/usr/bin/env python3
"""Multitask TinyBERT: BIO spans + effort + urgency.

Heads:
  - BIO token tags (extract)
  - effort: quick_win / medium / heavy
  - urgency: none / soon / due_now  (separate from effort)

Ranking at inference: urgency desc, then effort asc.

Usage:
  python tools/train_multitask_tinybert.py --model google/bert_uncased_L-2_H-128_A-2 --epochs 16
"""

from __future__ import annotations

import argparse
import json
import random
import time
from collections import defaultdict
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModel, AutoTokenizer, get_linear_schedule_with_warmup

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "anchor_multitask_synthetic_v1.jsonl"
OUT_DEFAULT = Path(r"C:\opt\cursor\artifacts\anchor-multitask-bert-tiny-google-urg4")
BASE_MODEL = "google/bert_uncased_L-2_H-128_A-2"

BIO_LABELS = ["O", "B-TASK", "I-TASK"]
BIO2ID = {l: i for i, l in enumerate(BIO_LABELS)}
EFFORT_LABELS = ["quick_win", "medium", "heavy"]
EFFORT2ID = {l: i for i, l in enumerate(EFFORT_LABELS)}
URGENCY_LABELS = ["none", "soon", "due_now"]
URGENCY2ID = {l: i for i, l in enumerate(URGENCY_LABELS)}


def family_prefix(fam: str) -> str:
    if fam.startswith("multi_intent"):
        return "multi_intent"
    if fam.startswith("list_"):
        return "list"
    return fam.split("_")[0] if "_" in fam else fam


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def split_by_family(rows: list[dict], holdout: float, seed: int) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed)
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[family_prefix(r["family"])].append(r)
    train, val = [], []
    for _fam, items in by.items():
        rng.shuffle(items)
        if len(items) == 1:
            n_val = 0
        elif len(items) < 4:
            n_val = 1
        else:
            n_val = max(1, int(round(len(items) * holdout)))
            if len(items) - n_val < 1:
                n_val = 1
        val.extend(items[:n_val])
        train.extend(items[n_val:])
    rng.shuffle(train)
    rng.shuffle(val)
    return train, val


def align_bio_to_wordpieces(char_spans: list[tuple[int, int]], offsets: list[tuple[int, int]]) -> list[int]:
    labels = [BIO2ID["O"]] * len(offsets)
    for s, e in char_spans:
        first = True
        for i, (a, b) in enumerate(offsets):
            if a == b == 0:
                continue
            if b <= s or a >= e:
                continue
            labels[i] = BIO2ID["B-TASK"] if first else BIO2ID["I-TASK"]
            first = False
    return labels


def span_token_indices(offsets: list[tuple[int, int]], start: int, end: int) -> list[int]:
    idxs = []
    for i, (a, b) in enumerate(offsets):
        if a == b == 0:
            continue
        if b <= start or a >= end:
            continue
        idxs.append(i)
    return idxs


class MultitaskDataset(Dataset):
    def __init__(self, rows: list[dict], tokenizer, max_len: int = 256, max_spans: int = 8):
        self.rows = rows
        self.tok = tokenizer
        self.max_len = max_len
        self.max_spans = max_spans

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int) -> dict:
        row = self.rows[idx]
        text = row["text"]
        enc = self.tok(
            text,
            truncation=True,
            max_length=self.max_len,
            padding="max_length",
            return_offsets_mapping=True,
            return_tensors="pt",
        )
        item = {k: v.squeeze(0) for k, v in enc.items()}
        offsets = [(int(a), int(b)) for a, b in item["offset_mapping"].tolist()]

        spans = [(t["start"], t["end"]) for t in row["tasks"]]
        bio = align_bio_to_wordpieces(spans, offsets)
        # ignore special tokens in BIO loss
        bio_t = torch.tensor(bio, dtype=torch.long)
        for i, (a, b) in enumerate(offsets):
            if a == b == 0:
                bio_t[i] = -100
        item["bio_labels"] = bio_t

        span_idx = torch.full((self.max_spans, 64), -1, dtype=torch.long)
        span_lens = torch.zeros(self.max_spans, dtype=torch.long)
        effort = torch.full((self.max_spans,), -100, dtype=torch.long)
        urgency = torch.full((self.max_spans,), -100, dtype=torch.long)
        for si, t in enumerate(row["tasks"][: self.max_spans]):
            toks = span_token_indices(offsets, t["start"], t["end"])[:64]
            if not toks:
                continue
            span_idx[si, : len(toks)] = torch.tensor(toks, dtype=torch.long)
            span_lens[si] = len(toks)
            effort[si] = EFFORT2ID[t["effort"]]
            urg = t.get("urgency")
            if urg in URGENCY2ID:
                urgency[si] = URGENCY2ID[urg]
        item["span_token_idx"] = span_idx
        item["span_lens"] = span_lens
        item["effort_labels"] = effort
        item["urgency_labels"] = urgency
        del item["offset_mapping"]
        return item


class MultitaskTinyBert(nn.Module):
    def __init__(self, model_name: str, dropout: float = 0.1):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(model_name)
        hidden = self.encoder.config.hidden_size
        self.dropout = nn.Dropout(dropout)
        self.bio_head = nn.Linear(hidden, len(BIO_LABELS))
        self.effort_head = nn.Linear(hidden, len(EFFORT_LABELS))
        self.urgency_head = nn.Linear(hidden, len(URGENCY_LABELS))
        # Mild B/I upweight for recall; O raised vs prior 1/8/4 to cut filler FPs.
        self.register_buffer(
            "bio_class_weight",
            torch.tensor([2.0, 5.0, 3.0], dtype=torch.float),
        )

    def forward(
        self,
        input_ids,
        attention_mask,
        bio_labels=None,
        span_token_idx=None,
        span_lens=None,
        effort_labels=None,
        urgency_labels=None,
        lambda_effort: float = 1.0,
        lambda_urgency: float = 1.0,
    ):
        enc = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
        h = self.dropout(enc.last_hidden_state)  # [B, T, H]
        bio_logits = self.bio_head(h)  # [B, T, 3]

        loss = None
        effort_logits = None
        urgency_logits = None
        span_h = None
        if span_token_idx is not None and span_lens is not None:
            bsz, max_spans, _max_tok = span_token_idx.shape
            pooled = []
            for bi in range(bsz):
                row_vecs = []
                for si in range(max_spans):
                    n = int(span_lens[bi, si].item())
                    if n <= 0:
                        row_vecs.append(h.new_zeros(h.size(-1)))
                        continue
                    idxs = span_token_idx[bi, si, :n].clamp(min=0, max=h.size(1) - 1)
                    row_vecs.append(h[bi, idxs].mean(dim=0))
                pooled.append(torch.stack(row_vecs, dim=0))
            span_h = self.dropout(torch.stack(pooled, dim=0))  # [B, S, H]
            effort_logits = self.effort_head(span_h)
            urgency_logits = self.urgency_head(span_h)

        if bio_labels is not None:
            loss_bio = nn.functional.cross_entropy(
                bio_logits.view(-1, len(BIO_LABELS)),
                bio_labels.view(-1),
                weight=self.bio_class_weight,
                ignore_index=-100,
            )
            loss = loss_bio
            if effort_logits is not None and effort_labels is not None:
                loss_eff = nn.functional.cross_entropy(
                    effort_logits.view(-1, len(EFFORT_LABELS)),
                    effort_labels.view(-1),
                    ignore_index=-100,
                )
                loss = loss + lambda_effort * loss_eff
            if urgency_logits is not None and urgency_labels is not None:
                # only contributes when labels present (urgency pack); else all -100
                if (urgency_labels != -100).any():
                    loss_urg = nn.functional.cross_entropy(
                        urgency_logits.view(-1, len(URGENCY_LABELS)),
                        urgency_labels.view(-1),
                        ignore_index=-100,
                    )
                    loss = loss + lambda_urgency * loss_urg

        return {
            "loss": loss,
            "bio_logits": bio_logits,
            "effort_logits": effort_logits,
            "urgency_logits": urgency_logits,
        }


def decode_spans_from_bio(bio_ids: list[int], offsets: list[tuple[int, int]], text: str) -> list[tuple[int, int]]:
    """Decode BIO; treat orphan I-TASK as span start (common early-train failure mode)."""
    spans = []
    i = 0
    while i < len(bio_ids):
        lab = bio_ids[i]
        if lab in (BIO2ID["B-TASK"], BIO2ID["I-TASK"]):
            a, b = offsets[i]
            if a == b == 0:
                i += 1
                continue
            s = a
            j = i + 1
            while j < len(bio_ids) and bio_ids[j] == BIO2ID["I-TASK"]:
                j += 1
            e = offsets[j - 1][1]
            if e > s:
                spans.append((s, e))
            i = j
        else:
            i += 1
    return spans


def span_f1(pred: list[tuple[int, int]], gold: list[tuple[int, int]]) -> tuple[float, float, float]:
    ps, gs = set(pred), set(gold)
    if not ps and not gs:
        return 1.0, 1.0, 1.0
    tp = len(ps & gs)
    prec = tp / len(ps) if ps else 0.0
    rec = tp / len(gs) if gs else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return prec, rec, f1


@torch.no_grad()
def evaluate(model, rows: list[dict], tokenizer, device, max_len: int = 256) -> dict:
    model.eval()
    f1s = []
    effort_correct = 0
    effort_total = 0
    urg_correct = 0
    urg_total = 0
    for row in rows:
        text = row["text"]
        enc = tokenizer(
            text,
            truncation=True,
            max_length=max_len,
            return_offsets_mapping=True,
            return_tensors="pt",
        )
        offsets = [(int(a), int(b)) for a, b in enc["offset_mapping"][0].tolist()]
        enc_model = {k: v.to(device) for k, v in enc.items() if k != "offset_mapping"}
        out = model(input_ids=enc_model["input_ids"], attention_mask=enc_model["attention_mask"])
        bio_pred = out["bio_logits"][0].argmax(-1).tolist()
        # zero out specials
        for i, (a, b) in enumerate(offsets):
            if a == b == 0:
                bio_pred[i] = BIO2ID["O"]
        pred_spans = decode_spans_from_bio(bio_pred, offsets, text)
        gold_spans = [(t["start"], t["end"]) for t in row["tasks"]]
        _, _, f1 = span_f1(pred_spans, gold_spans)
        f1s.append(f1)

        # effort/urgency on gold spans (isolates heads from extract errors)
        h = model.encoder(
            input_ids=enc_model["input_ids"], attention_mask=enc_model["attention_mask"]
        ).last_hidden_state[0]
        for t in row["tasks"]:
            idxs = span_token_indices(offsets, t["start"], t["end"])
            if not idxs:
                continue
            vec = h[idxs].mean(0)
            pred_e = int(model.effort_head(vec).argmax().item())
            gold_e = EFFORT2ID[t["effort"]]
            effort_correct += int(pred_e == gold_e)
            effort_total += 1
            if t.get("urgency") in URGENCY2ID:
                pred_u = int(model.urgency_head(vec).argmax().item())
                urg_correct += int(pred_u == URGENCY2ID[t["urgency"]])
                urg_total += 1

    return {
        "span_exact_f1": round(sum(f1s) / max(len(f1s), 1), 4),
        "effort_acc_on_gold_spans": round(effort_correct / max(effort_total, 1), 4),
        "urgency_acc_on_gold_spans": round(urg_correct / max(urg_total, 1), 4) if urg_total else None,
        "n_val": len(rows),
        "n_effort": effort_total,
        "n_urgency": urg_total,
    }


def collate(batch: list[dict]) -> dict:
    keys = batch[0].keys()
    return {k: torch.stack([b[k] for b in batch], dim=0) for k in keys}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--out", type=Path, default=OUT_DEFAULT)
    ap.add_argument("--model", default=BASE_MODEL)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--holdout", type=float, default=0.15)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-steps", type=int, default=0, help="If >0, stop after N optimizer steps")
    ap.add_argument("--lambda-effort", type=float, default=1.0)
    ap.add_argument("--lambda-urgency", type=float, default=1.2)
    ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument(
        "--resume",
        type=Path,
        default=None,
        help="Directory with best.pt to continue from (keeps base_model from ckpt)",
    )
    ap.add_argument(
        "--data-extra",
        type=Path,
        nargs="*",
        default=None,
        help="Additional JSONL files merged into --data",
    )
    args = ap.parse_args()

    random.seed(args.seed)
    torch.manual_seed(args.seed)

    rows = load_jsonl(args.data)
    if args.data_extra:
        for p in args.data_extra:
            rows.extend(load_jsonl(p))
    train_rows, val_rows = split_by_family(rows, args.holdout, args.seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if args.resume:
        ckpt = torch.load(args.resume / "best.pt", map_location=device, weights_only=False)
        base = ckpt.get("base_model", args.model)
        tok_src = args.resume if (args.resume / "tokenizer_config.json").exists() else base
        tokenizer = AutoTokenizer.from_pretrained(tok_src)
        model = MultitaskTinyBert(base).to(device)
        model.load_state_dict(ckpt["model_state"])
        args.model = base
        print(
            f"resume={args.resume} data_n={len(rows)} train={len(train_rows)} "
            f"val={len(val_rows)} base={base} lr={args.lr}",
            flush=True,
        )
    else:
        print(
            f"data_n={len(rows)} train={len(train_rows)} val={len(val_rows)} base={args.model}",
            flush=True,
        )
        tokenizer = AutoTokenizer.from_pretrained(args.model)
        model = MultitaskTinyBert(args.model).to(device)

    train_ds = MultitaskDataset(train_rows, tokenizer, max_len=args.max_len)
    loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, collate_fn=collate)

    optim = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    total_steps = max(1, args.epochs * len(loader))
    if args.max_steps:
        total_steps = min(total_steps, args.max_steps)
    sched = get_linear_schedule_with_warmup(optim, int(0.1 * total_steps), total_steps)

    args.out.mkdir(parents=True, exist_ok=True)
    best = {"span_exact_f1": -1.0}
    step = 0
    t0 = time.time()

    for epoch in range(args.epochs):
        model.train()
        losses = []
        for batch in loader:
            batch = {k: v.to(device) for k, v in batch.items()}
            out = model(
                input_ids=batch["input_ids"],
                attention_mask=batch["attention_mask"],
                bio_labels=batch["bio_labels"],
                span_token_idx=batch["span_token_idx"],
                span_lens=batch["span_lens"],
                effort_labels=batch["effort_labels"],
                urgency_labels=batch.get("urgency_labels"),
                lambda_effort=args.lambda_effort,
                lambda_urgency=args.lambda_urgency,
            )
            loss = out["loss"]
            optim.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optim.step()
            sched.step()
            losses.append(float(loss.item()))
            step += 1
            if args.max_steps and step >= args.max_steps:
                break
        metrics = evaluate(model, val_rows, tokenizer, device, max_len=args.max_len)
        mean_loss = sum(losses) / max(len(losses), 1)
        urg_s = metrics.get("urgency_acc_on_gold_spans")
        urg_txt = f" urg_acc={urg_s}" if urg_s is not None else ""
        print(
            f"epoch={epoch+1} step={step} loss={mean_loss:.4f} "
            f"span_f1={metrics['span_exact_f1']} effort_acc={metrics['effort_acc_on_gold_spans']}{urg_txt}",
            flush=True,
        )
        # Prefer span F1; on ties prefer urgency then effort (product ranking needs urgency).
        def _better(m: dict, b: dict) -> bool:
            sf, bf = m["span_exact_f1"], b.get("span_exact_f1", -1.0)
            if sf > bf + 1e-9:
                return True
            if abs(sf - bf) > 1e-9:
                return False
            u, bu = m.get("urgency_acc_on_gold_spans"), b.get("urgency_acc_on_gold_spans")
            u = -1.0 if u is None else u
            bu = -1.0 if bu is None else bu
            if u > bu:
                return True
            if u < bu:
                return False
            return m.get("effort_acc_on_gold_spans", 0) >= b.get("effort_acc_on_gold_spans", 0)

        if _better(metrics, best):
            best = {**metrics, "epoch": epoch + 1, "loss": round(mean_loss, 4)}
            ckpt = {
                "model_state": model.state_dict(),
                "bio_labels": BIO_LABELS,
                "effort_labels": EFFORT_LABELS,
                "urgency_labels": URGENCY_LABELS,
                "base_model": args.model,
                "metrics": best,
            }
            torch.save(ckpt, args.out / "best.pt")
            tokenizer.save_pretrained(args.out)
            (args.out / "metrics.json").write_text(json.dumps(best, indent=2), encoding="utf-8")
        if args.max_steps and step >= args.max_steps:
            break

    elapsed = round(time.time() - t0, 1)
    summary = {
        "elapsed_sec": elapsed,
        "train": len(train_rows),
        "val": len(val_rows),
        "best": best,
        "base_model": args.model,
        "out": str(args.out),
    }
    (args.out / "run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
