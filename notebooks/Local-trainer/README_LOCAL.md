# Running HealSense v7.3 locally (3060 Ti, 8 GB)

Four files, nothing to install by hand:

| File | What it is |
|---|---|
| `run_local.py` | the launcher: builds a virtual environment, installs the packages, runs the notebook |
| `run_local.bat` | double-click entry point for Windows |
| `run_local.sh` | entry point for Linux / macOS / WSL2 |
| `HealSense_Training_v7_3_2026_12_09.ipynb` | the notebook being run (must sit next to `run_local.py`) |
| `Dataset.csv` | your data (must sit next to it too, or pass `--data`) |

Put all of them in one folder, e.g. `D:\HealSense\`.

---

## The one thing to know first: Windows and TensorFlow

TensorFlow dropped native Windows GPU support after **2.10**. On a plain Windows
console, `pip install tensorflow` gives you a **CPU-only** build, and your 3060 Ti
sits idle. This is a TensorFlow packaging decision, not something the script can
work around.

Three ways forward, best first:

### 1. WSL2 (recommended, keeps the GPU)

One-time setup, in an **Administrator** PowerShell:

```powershell
wsl --install -d Ubuntu
```

Reboot, set a Linux username and password, then inside Ubuntu:

```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-pip
mkdir -p ~/healsense && cd ~/healsense
# copy the four files + Dataset.csv here (from /mnt/c/Users/<you>/... )
cp /mnt/c/Users/<you>/Downloads/Dataset.csv .
cp /mnt/c/Users/<you>/Downloads/run_local.py .
cp /mnt/c/Users/<you>/Downloads/HealSense_Training_v7_3_2026_12_09.ipynb .
chmod +x run_local.sh && cp /mnt/c/Users/<you>/Downloads/run_local.sh .
```

Then:

```bash
nvidia-smi                 # should list the 3060 Ti - the Windows driver covers WSL2
cd ~/healsense && ./run_local.sh --smoke
```

Keep the project **inside the Linux filesystem** (`~/healsense`), not on
`/mnt/c/`. Reading a 300 MB CSV and writing checkpoints across that boundary is
much slower.

No separate CUDA install is needed. `run_local.py` installs
`tensorflow[and-cuda]`, which bundles the CUDA and cuDNN libraries as pip
packages.

### 2. Windows, CPU only

```bat
run_local.bat --smoke
run_local.bat
```

It works, it is correct, and it is roughly an order of magnitude slower. The
notebook prints its own time estimate before training starts; on CPU take that
number seriously before committing an evening.

### 3. Pin TensorFlow 2.10 with Python 3.10

The last release with native Windows GPU support. It is old enough that parts
of this notebook will break. Not recommended.

---

## Quick start

Always smoke-test first. It takes a few minutes and proves the whole chain
works before you invest hours:

```bash
./run_local.sh --smoke          # 2,000 patients, 1 epoch, 1 seed
```

The results of a smoke run are meaningless by design. What you are checking is
that the last line says `DONE` and nothing says `FAILED`.

Then the real run:

```bash
./run_local.sh                              # full data, 30 epochs, seeds 42-46
./run_local.sh --data /path/to/Dataset.csv  # if the CSV is elsewhere
./run_local.sh --seeds 42,43,44             # 3 seeds instead of 5
./run_local.sh --cpu                        # force CPU
./run_local.sh --reinstall                  # rebuild the environment from scratch
```

On Windows, drop the `./` and use `run_local.bat` with the same flags.

---

## What the first run does

1. Creates `.venv/` next to the script (about 3-4 GB with the CUDA libraries).
2. `pip install` of TensorFlow, NumPy, pandas, scikit-learn, matplotlib, joblib.
3. Confirms those actually import from that environment.
4. Runs the notebook's 16 code cells top to bottom in one process, exactly as
   Runtime -> Run all would.
5. Writes everything, including a full console transcript, to `run_local.log`.

Runs after the first skip straight to step 4, so they start in seconds.

---

## What to expect on your hardware

The notebook will print its own estimate (`rough time ... min`) before training
and again before the seed sweep. Trust those numbers over anything here; they
are computed from your actual step count and device.

For orientation only, as estimates rather than measurements:

- the model is **medium LSTM, about 150k parameters**, so 8 GB of VRAM is not
  the constraint. Use of memory growth (already set in the config cell) is what
  keeps the display driver alive while training.
- the binding constraint is **host RAM**: the training tensor is
  `498,337 x 24 x 10` float32, about 478 MB, and the featurised copies plus the
  1.55 M-row CSV push the peak to a few GB. 8 GB of system RAM is tight but
  workable; 16 GB is comfortable.
- early stopping has patience 5 and usually fires well before 30 epochs.
- the seed sweep is **five full fits**. If time is short, `--seeds 42,43,44`
  still gives a usable spread, and `--seeds 42` gives you just the baseline.

---

## Outputs

Artifacts land in `models/<run-name>/`:

- `lstm_best.h5`, `scaler.pkl`, `label_encoder.pkl`, `imputer.pkl`
- `model_meta.json`, `evaluation_metrics.json`
- `reliability_critical.png`
- `seed_sweep/seed<NN>.h5` and the per-seed table inside `evaluation_metrics.json`

The three blocks to copy into your report are `FINAL METRIC SUMMARY`,
`PATIENT-CLUSTERED BOOTSTRAP`, and `DOES THE EFFECT SURVIVE THE NOISE?` in
`run_local.log`.

---

## If something goes wrong

**`No module named 'tensorflow'` after a successful install.**
The install went to a different interpreter. Run `--reinstall`; the script now
verifies the import and refuses to continue silently.

**`Could not create a venv` on Ubuntu/WSL.**
`sudo apt install python3-venv`.

**`No space left on device`.**
The environment needs around 4 GB. Delete `.venv/` and free space, or install
on a drive with room.

**GPU not detected in WSL2.**
Run `nvidia-smi` inside WSL. If that fails, update the Windows NVIDIA driver;
WSL2 GPU support comes from the Windows driver, not from a Linux one.

**Out of memory during training.**
Lower `BATCH` in the config cell, or add `--seeds 42` to skip the sweep.

---

## Honest status of this launcher

Executed and verified here: the full path, meaning venv creation, package
installation, the import check, the re-exec into that environment, and all 16
notebook cells completing on a 320-patient synthetic cohort, on CPU. The log
for that run is `run_local.log`.

Not verified: this has never run on Windows, on WSL2, or on a 3060 Ti; none were
available. The GPU detection and memory-growth lines are the ones to watch on
your first `--smoke` run.
