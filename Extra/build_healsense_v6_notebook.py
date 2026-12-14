#!/usr/bin/env python3
"""Build HealSense_Training_v6_SyntheticBalance_2026-10-28.ipynb from v5.

The v6 notebook keeps the Run 2 architecture/split/labels frozen and adds a
training-split-only class-balancing experiment. Synthetic samples are created
only after the patient-wise split, only from training patients, while medians
and the scaler are fitted on real training data only. Validation and test sets
remain entirely real PhysioNet windows in their natural prevalence.
"""
import ast
import json
from pathlib import Path

SRC = Path("/home/user/HealSense_Training_v5.ipynb")
DST = Path("/home/user/HealSense_Training_v6_SyntheticBalance_2026-10-28.ipynb")


def src(cell):
    return "".join(cell.get("source", []))


def set_src(cell, text):
    cell["source"] = text.splitlines(keepends=True)
    if cell.get("cell_type") == "code":
        cell["execution_count"] = None
        cell["outputs"] = []


def replace_once(cell, old, new, label):
    text = src(cell)
    if text.count(old) != 1:
        raise AssertionError(f"{label}: expected exactly one match, found {text.count(old)}")
    set_src(cell, text.replace(old, new))


nb = json.loads(SRC.read_text())
cells = nb["cells"]

# ---------------------------------------------------------------------------
# Cell 0: title / instructions
# ---------------------------------------------------------------------------
set_src(cells[0], r'''
# HealSense — PhysioNet 2019 Training Notebook v6

## Run 3: controlled synthetic class-balancing experiment

**BUILD: `v6-synthetic-balance-2026-10-28`**

If the configuration cell does not print that exact build, stop: an old notebook copy is open.

**Self-contained.** Run the cells top to bottom. Recommended: **Runtime → Change runtime type → GPU (T4)**. The small model can run on CPU, but the full 40,336-patient pipeline is slower.

### What is frozen from Run 2

| Setting | Default |
|---|---|
| `PRESET` | `small` |
| `SEQ_LEN` / `HORIZON` | 24 hours / 6 hours |
| Split | Patient-wise 70/15/15, `SEED=42` |
| Labels | Maximum future severity over the next 6 hours |
| Validation/test | Real PhysioNet windows only, natural class prevalence |

### What v6 changes

Only the **training split** may be rebalanced:

| `BALANCE_STRATEGY` | Meaning |
|---|---|
| `none` | Same-notebook baseline; real training windows only |
| `oversample` | Exact duplicate real minority-class training windows |
| `synthetic_augmentation` | New minority windows made by small physiological jitter/scaling of real training windows |

Safety rules enforced by the code:

1. Patients are split before any synthetic generation.
2. Synthetic windows are derived only from training patients.
3. Medians and the scaler are fitted on real training data only.
4. No synthetic window is added to validation or test.
5. Counts for real, synthetic, validation, and test data are printed and saved.

### Controlled comparison

Default is `synthetic_augmentation`. For a strict same-notebook baseline, after saving its outputs, restart the runtime and run again with `BALANCE_STRATEGY="none"`. Each strategy writes to a different output folder. Prefer validation macro-F1/critical recall for deciding whether the strategy helps; report the untouched test result once for the selected approach and disclose both runs in the thesis.

**Outputs:** `lstm_best.h5`, `scaler.pkl`, `label_encoder.pkl`, `imputer.pkl`, `model_meta.json`, and `evaluation_metrics.json`.
'''.strip() + "\n")

# ---------------------------------------------------------------------------
# Cell 2: configuration
# ---------------------------------------------------------------------------
replace_once(cells[2], 'PRESET    = "medium"', 'PRESET    = "small"', "preset")
replace_once(
    cells[2],
    'USE_DRIVE        = True   # checkpoint to Google Drive so a disconnect never loses progress\n',
    '''USE_DRIVE        = True   # checkpoint to Google Drive so a disconnect never loses progress

# Run 3 class-balancing experiment. Synthetic/augmented windows are created
# only after the patient-wise split and only from TRAINING windows.
BALANCE_STRATEGY = "synthetic_augmentation"  # "none" | "oversample" | "synthetic_augmentation"
SYNTHETIC_TARGET_RATIO = 0.80       # minority target = 80% of majority-class count
SYNTHETIC_MAX_PER_ORIGINAL = 3      # hard reuse cap per real training window
SYNTHETIC_SCALE_RANGE = (0.97, 1.03)
SYNTHETIC_EXTRA_MISSING_RATE = 0.01
SYNTHETIC_JITTER = {                # Gaussian noise SD in original units
    "HR": 2.0,       # bpm
    "O2Sat": 0.5,    # percentage points
    "Temp": 0.15,    # degrees C
    "SBP": 3.0,      # mmHg
    "DBP": 2.0,      # mmHg
}
''',
    "balance config",
)
replace_once(cells[2], 'NOTEBOOK_VERSION = "v3-2026-10-17"', 'NOTEBOOK_VERSION = "v6-synthetic-balance-2026-10-28"', "build")
replace_once(cells[2], 'MODEL_VERSION = "v1.0.2"', 'MODEL_VERSION = "v1.0.3"\nRUN_NAME = f"{MODEL_VERSION}-{BALANCE_STRATEGY}"', "model version")
replace_once(
    cells[2],
    'print(f"Seq len     : {SEQ_LEN}   Horizon: {HORIZON}h")\n',
    'print(f"Seq len     : {SEQ_LEN}   Horizon: {HORIZON}h")\nprint(f"Balance     : {BALANCE_STRATEGY}  ->  {RUN_NAME}")\n',
    "balance print",
)

# ---------------------------------------------------------------------------
# Cell 7: section 3 markdown
# ---------------------------------------------------------------------------
cells[7]["source"] = [
    "## 3 · Patient-wise split + imputation + scaling\n",
    "\n",
    "Split by **patient**, never by window. The optional synthetic balancing happens **after** this split, uses training windows only, and never alters validation or test data. Medians and the scaler are fitted on real training windows only.\n",
]

# ---------------------------------------------------------------------------
# Cell 8: split, generate, featurize
# ---------------------------------------------------------------------------
replace_once(
    cells[8],
    'print(f"test  {len(y_te):>7} windows / {len(pid_test)} patients")\n',
    '''print(f"test  {len(y_te):>7} windows / {len(pid_test)} patients")

# Keep explicit real-training references. All balancing below starts from these
# arrays; X_va/y_va and X_te/y_te are never used as synthetic sources.
X_tr_real, y_tr_real = X_tr, y_tr

def class_counts(labels):
    return {CLASS_NAMES[i]: int((labels == i).sum()) for i in range(3)}

def print_class_counts(title, labels):
    counts = class_counts(labels)
    total = max(1, sum(counts.values()))
    print(title)
    for name, count in counts.items():
        print(f"  {name:9s}: {count:>8,} ({100*count/total:5.2f}%)")
    return counts

REAL_TRAIN_COUNTS = print_class_counts("\\nReal TRAIN windows (before balancing):", y_tr_real)
VAL_COUNTS = print_class_counts("Real VALIDATION windows (never augmented):", y_va)
TEST_COUNTS = print_class_counts("Real TEST windows (never augmented):", y_te)
''',
    "real counts",
)

# Insert generation immediately after medians are printed, before featurize is
# defined. Generation works in original units and preserves NaN positions.
replace_once(
    cells[8],
    '\n\ndef featurize(Xin, medians, scaler=None, fit=False):',
    r'''

# ── Optional TRAINING-SPLIT-ONLY balancing ───────────────────────────────────
# "Synthetic" here means physiologically bounded augmentation of real training
# sequences, not invented patients and not synthetic validation/test data.
PHYS_BOUNDS = {
    "HR": (25.0, 220.0),
    "O2Sat": (50.0, 100.0),
    "Temp": (30.0, 43.0),
    "SBP": (50.0, 260.0),
    "DBP": (25.0, 180.0),
}
SYNTHETIC_COUNTS = {name: 0 for name in CLASS_NAMES}
X_syn_raw = np.empty((0, SEQ_LEN, len(FEATURES)), dtype=np.float32)
y_syn = np.empty((0,), dtype=np.int8)

if BALANCE_STRATEGY not in {"none", "oversample", "synthetic_augmentation"}:
    raise ValueError(f"Unknown BALANCE_STRATEGY={BALANCE_STRATEGY!r}")

if BALANCE_STRATEGY != "none":
    import warnings
    rng = np.random.default_rng(SEED + 20261028)
    counts_arr = np.array([(y_tr_real == i).sum() for i in range(3)], dtype=int)
    majority_count = int(counts_arr.max())
    target_count = int(round(majority_count * SYNTHETIC_TARGET_RATIO))
    syn_parts, syn_labels = [], []

    for cls in (WARNING, CRITICAL):
        src_idx = np.flatnonzero(y_tr_real == cls)
        n_new = min(
            max(0, target_count - int(counts_arr[cls])),
            int(len(src_idx) * SYNTHETIC_MAX_PER_ORIGINAL),
        )
        if n_new == 0:
            continue

        # Tile then shuffle source indices: guarantees no original window is
        # reused more than SYNTHETIC_MAX_PER_ORIGINAL times.
        reuse_pool = np.tile(src_idx, SYNTHETIC_MAX_PER_ORIGINAL)
        rng.shuffle(reuse_pool)
        chosen = reuse_pool[:n_new]
        aug = X_tr_real[chosen].astype(np.float32, copy=True)

        if BALANCE_STRATEGY == "synthetic_augmentation":
            observed = ~np.isnan(aug)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=RuntimeWarning)
                means = np.nanmean(aug, axis=1, keepdims=True)
            means = np.where(np.isnan(means), 0.0, means)
            scale = rng.uniform(
                SYNTHETIC_SCALE_RANGE[0], SYNTHETIC_SCALE_RANGE[1],
                size=(n_new, 1, len(FEATURES)),
            ).astype(np.float32)
            aug = means + (aug - means) * scale

            sigma = np.array([SYNTHETIC_JITTER[f] for f in FEATURES], dtype=np.float32)
            noise = rng.normal(0.0, 1.0, size=aug.shape).astype(np.float32) * sigma
            aug = np.where(observed, aug + noise, aug)

            for j, feature in enumerate(FEATURES):
                lo, hi = PHYS_BOUNDS[feature]
                aug[:, :, j] = np.where(
                    observed[:, :, j],
                    np.clip(aug[:, :, j], lo, hi),
                    aug[:, :, j],
                )

            if SYNTHETIC_EXTRA_MISSING_RATE > 0:
                extra_missing = observed & (
                    rng.random(aug.shape) < SYNTHETIC_EXTRA_MISSING_RATE
                )
                aug[extra_missing] = np.nan
            aug[~observed] = np.nan

        syn_parts.append(aug.astype(np.float32, copy=False))
        syn_labels.append(np.full(n_new, cls, dtype=np.int8))
        SYNTHETIC_COUNTS[CLASS_NAMES[cls]] = int(n_new)

    if syn_parts:
        X_syn_raw = np.concatenate(syn_parts)
        y_syn = np.concatenate(syn_labels)

print(f"\nBalance strategy: {BALANCE_STRATEGY}")
print(f"Generated/duplicated TRAINING windows: {len(y_syn):,}")
for name, count in SYNTHETIC_COUNTS.items():
    print(f"  {name:9s}: {count:>8,}")


def featurize(Xin, medians, scaler=None, fit=False):''',
    "synthetic generator",
)

replace_once(
    cells[8],
    '''scaler = StandardScaler()
X_tr_f = featurize(X_tr, medians, scaler, fit=True)
X_va_f = featurize(X_va, medians, scaler)
X_te_f = featurize(X_te, medians, scaler)
''',
    '''scaler = StandardScaler()
# Fit scaler on REAL training windows only. Synthetic windows must not move
# the scaler or medians.
X_tr_f = featurize(X_tr_real, medians, scaler, fit=True)
y_tr = y_tr_real

if len(y_syn):
    X_syn_f = featurize(X_syn_raw, medians, scaler)
    X_tr_f = np.concatenate([X_tr_f, X_syn_f])
    y_tr = np.concatenate([y_tr_real, y_syn])
    del X_syn_f

# Shuffle final training order once; Keras also shuffles each epoch.
shuffle_idx = np.random.default_rng(SEED).permutation(len(y_tr))
X_tr_f, y_tr = X_tr_f[shuffle_idx], y_tr[shuffle_idx]

X_va_f = featurize(X_va, medians, scaler)
X_te_f = featurize(X_te, medians, scaler)

FINAL_TRAIN_COUNTS = print_class_counts("\\nFinal TRAIN windows (real + allowed train-only additions):", y_tr)
assert len(y_va) == sum(VAL_COUNTS.values()), "Validation set changed unexpectedly"
assert len(y_te) == sum(TEST_COUNTS.values()), "Test set changed unexpectedly"
''',
    "featurize synthetic",
)

replace_once(
    cells[8],
    "del X, X_tr, X_va   # keep X_te: the rules-baseline ablation needs raw values\n",
    """del X, X_tr, X_va, X_tr_real, X_syn_raw   # keep X_te for the rules-baseline ablation
""",
    "free raw arrays",
)

# ---------------------------------------------------------------------------
# Cell 12: strategy-specific output folders
# ---------------------------------------------------------------------------
text12 = src(cells[12])
if text12.count("/ MODEL_VERSION") != 2:
    raise AssertionError("training output paths not found exactly twice")
set_src(cells[12], text12.replace("/ MODEL_VERSION", "/ RUN_NAME"))

# ---------------------------------------------------------------------------
# Cell 14: complete validation/test metric packs
# ---------------------------------------------------------------------------
replace_once(
    cells[14],
    "from sklearn.metrics import classification_report, confusion_matrix, f1_score\n",
    """from sklearn.metrics import (
    accuracy_score, average_precision_score, balanced_accuracy_score,
    classification_report, confusion_matrix, f1_score,
    precision_recall_fscore_support, roc_auc_score,
)
from sklearn.preprocessing import label_binarize
""",
    "metric imports",
)

metric_block = r'''

# ── Complete metric pack: the numbers needed for the final report ────────────
# Validation is for comparing none / oversample / synthetic. Test remains a
# real, natural-prevalence hold-out and contains zero synthetic windows.

def metric_pack(y_true, probabilities):
    y_hat = probabilities.argmax(1)
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_hat, labels=[0, 1, 2], zero_division=0
    )
    pack = {
        "accuracy": float(accuracy_score(y_true, y_hat)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_hat)),
        "macro_f1": float(f1_score(y_true, y_hat, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y_true, y_hat, average="weighted", zero_division=0)),
        "per_class": {
            CLASS_NAMES[i]: {
                "precision": float(precision[i]),
                "recall": float(recall[i]),
                "f1": float(f1[i]),
                "support": int(support[i]),
            }
            for i in range(3)
        },
        "confusion_matrix": confusion_matrix(y_true, y_hat, labels=[0, 1, 2]).tolist(),
    }
    try:
        pack["auroc_macro_ovr"] = float(
            roc_auc_score(y_true, probabilities, multi_class="ovr", average="macro")
        )
        y_bin = label_binarize(y_true, classes=[0, 1, 2])
        pack["auprc_per_class"] = {
            CLASS_NAMES[i]: float(average_precision_score(y_bin[:, i], probabilities[:, i]))
            for i in range(3)
        }
    except Exception as exc:  # keep the core metrics even if a split lacks a class
        pack["ranking_metric_error"] = f"{type(exc).__name__}: {exc}"
    return pack

val_probs = model.predict(X_va_f, batch_size=512, verbose=0)
EVAL_METRICS = {
    "notebook_build": NOTEBOOK_VERSION,
    "run_name": RUN_NAME,
    "balance_strategy": BALANCE_STRATEGY,
    "synthetic_target_ratio": float(SYNTHETIC_TARGET_RATIO),
    "class_counts": {
        "real_train": REAL_TRAIN_COUNTS,
        "synthetic_or_duplicated_train": SYNTHETIC_COUNTS,
        "final_train": FINAL_TRAIN_COUNTS,
        "validation_real_only": VAL_COUNTS,
        "test_real_only": TEST_COUNTS,
    },
    "validation": metric_pack(y_va, val_probs),
    "test": metric_pack(y_te, probs),
}

print("\n" + "=" * 62)
print("FINAL METRIC SUMMARY — copy/save these values exactly")
print("=" * 62)
for split in ("validation", "test"):
    m = EVAL_METRICS[split]
    print(
        f"{split:10s} accuracy={m['accuracy']:.4f}  "
        f"balanced_accuracy={m['balanced_accuracy']:.4f}  "
        f"macro_F1={m['macro_f1']:.4f}  weighted_F1={m['weighted_f1']:.4f}"
    )
    for name in CLASS_NAMES:
        c = m["per_class"][name]
        print(
            f"  {name:9s} P={c['precision']:.3f} R={c['recall']:.3f} "
            f"F1={c['f1']:.3f} support={c['support']:,}"
        )

with open(OUT_DIR / "evaluation_metrics.json", "w") as f:
    json.dump(EVAL_METRICS, f, indent=2)
print(f"\nSaved metrics → {OUT_DIR / 'evaluation_metrics.json'}")
'''
set_src(cells[14], src(cells[14]).rstrip() + metric_block + "\n")

# ---------------------------------------------------------------------------
# Cell 16: complete metadata + strategy-specific download message
# ---------------------------------------------------------------------------
replace_once(
    cells[16],
    '''    "metrics": {"val_accuracy": float(va_acc), "train_val_gap": float(gap),
                "test_macro_f1": float(f1_score(y_te, pred, average="macro", zero_division=0))},
''',
    '''    "metrics": {
        "val_accuracy": float(va_acc),
        "train_val_gap": float(gap),
        "test_accuracy": float(EVAL_METRICS["test"]["accuracy"]),
        "test_balanced_accuracy": float(EVAL_METRICS["test"]["balanced_accuracy"]),
        "test_macro_f1": float(EVAL_METRICS["test"]["macro_f1"]),
        "test_weighted_f1": float(EVAL_METRICS["test"]["weighted_f1"]),
        "evaluation": EVAL_METRICS,
    },
    "class_balance": {
        "strategy": BALANCE_STRATEGY,
        "synthetic_target_ratio": float(SYNTHETIC_TARGET_RATIO),
        "synthetic_max_per_original": int(SYNTHETIC_MAX_PER_ORIGINAL),
        "synthetic_jitter": SYNTHETIC_JITTER,
        "real_train_counts": REAL_TRAIN_COUNTS,
        "synthetic_or_duplicated_counts": SYNTHETIC_COUNTS,
        "final_train_counts": FINAL_TRAIN_COUNTS,
        "validation_counts_real_only": VAL_COUNTS,
        "test_counts_real_only": TEST_COUNTS,
        "scaler_and_medians_fit_on": "real training windows only",
    },
''',
    "meta metrics",
)
replace_once(
    cells[16],
    '"Missing indicators are fed to the model; medians compress variance of missing features.",',
    '''"Missing indicators are fed to the model; medians compress variance of missing features.",
        "Optional balancing used training windows only; validation and test contain real windows only.",''',
    "meta limitation",
)
text16 = src(cells[16])
set_src(cells[16], text16.replace('"\\nZipped → download it and commit to data/models/" + MODEL_VERSION', '"\\nZipped → download it; do not deploy until the strategy comparison is accepted: " + RUN_NAME'))

# ---------------------------------------------------------------------------
# Cell 19: report notes
# ---------------------------------------------------------------------------
set_src(cells[19], src(cells[19]).rstrip() + r'''

- **Class balancing:** `BALANCE_STRATEGY` is recorded in `model_meta.json`. Synthetic/augmented windows were created only from the training split after patient-wise separation; medians/scaler were fitted on real training windows only; validation and test retained real windows and natural prevalence.
- **Selection rule:** compare `none`, `oversample`, and `synthetic_augmentation` using validation macro-F1 and critical recall. Report test accuracy, balanced accuracy, macro-F1, per-class F1, AUROC/AUPRC, and the confusion matrix. Synthetic data is a training intervention, not evidence and not a new patient cohort.
''' + "\n")

# Add a short audit markdown after preprocessing/split cell (original index 8).
audit_md = {
    "cell_type": "markdown",
    "metadata": {},
    "source": [
        "### Synthetic-data audit point\n",
        "\n",
        "Before continuing, check the counts printed above. `Generated/duplicated TRAINING windows` may be greater than zero, but validation and test counts must be exactly their real split counts. If that is not true, stop and do not train.\n",
    ],
}
cells.insert(9, audit_md)

# Clear every output and validate code syntax.
for idx, cell in enumerate(cells):
    if cell.get("cell_type") == "code":
        cell["execution_count"] = None
        cell["outputs"] = []
        code = src(cell)
        try:
            ast.parse(code)
        except SyntaxError as exc:
            raise AssertionError(f"Syntax error in notebook cell {idx}: {exc}") from exc

DST.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n")
print(f"written {DST} ({DST.stat().st_size:,} bytes, {len(cells)} cells)")
