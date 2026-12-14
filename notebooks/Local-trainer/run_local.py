#!/usr/bin/env python3
"""
HealSense v7.3 — local runner.

One file, no dependencies to install by hand. It creates a virtual environment,
installs what the notebook needs, checks the GPU, and then runs the notebook's
code cells top to bottom in a single process (equivalent to Runtime > Run all,
without needing Jupyter).

  Windows:   python run_local.py
  Linux/Mac: python3 run_local.py

Useful options
  --smoke         tiny run (2,000 patients, 1 epoch, 1 seed) to prove the setup works
  --data PATH     dataset CSV (default: ./Dataset.csv)
  --seeds 42,43   seeds for the variance sweep (default 42,43,44,45,46)
  --epochs N      max epochs per fit (default 30, early stopping usually cuts it)
  --no-venv       use the current Python environment instead of creating .venv
  --reinstall     rebuild the venv from scratch
  --cpu           hide the GPU even if one is present

Nothing is written outside this folder except the virtual environment.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENV = HERE / ".venv"
NOTEBOOK = HERE / "HealSense_Training_v7_3_2026_12_09.ipynb"
LOG = HERE / "run_local.log"

MARKER = "__HEALSENSE_IN_VENV__"

PACKAGES = [
    # pinned where it matters for reproducing the Kaggle run; TF 2.21 is what
    # produced the baseline numbers in the report.
    "tensorflow>=2.16,<2.23",
    "numpy>=1.26,<3",
    "pandas>=2.0,<4",
    "scikit-learn>=1.3,<2",
    "matplotlib>=3.7,<4",
    "joblib>=1.3,<2",
]


# ─────────────────────────────────────────────────────────────
# small helpers
# ─────────────────────────────────────────────────────────────
def say(msg=""):
    print(msg, flush=True)


def rule(title=""):
    say("\n" + "=" * 72)
    if title:
        say(title)
        say("=" * 72)


def venv_python() -> Path:
    if os.name == "nt":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def check_python() -> bool:
    v = sys.version_info
    say(f"Python {v.major}.{v.minor}.{v.micro}  ({platform.system()} {platform.release()})")
    if v < (3, 9):
        say("\nERROR: TensorFlow needs Python 3.9 or newer.")
        return False
    if v >= (3, 14):
        say("\nWARNING: Python 3.14 is very new. If the TensorFlow install fails, "
            "install Python 3.11 or 3.12 and rerun.")
    return True


def gpu_advice():
    """Return (has_gpu, note). Never fatal."""
    system = platform.system()
    if system == "Windows" and not os.environ.get("WSL_DISTRO_NAME"):
        return False, (
            "WINDOWS + NVIDIA: TensorFlow dropped native Windows GPU support after 2.10.\n"
            "  Your 3060 Ti will NOT be used from a plain Windows console.\n"
            "\n"
            "  Options, best first:\n"
            "    1. Run this same script inside WSL2 (Ubuntu). GPU works there, and it is\n"
            "       the only path that also supports modern TensorFlow.\n"
            "    2. Accept CPU training. It works, and it is roughly 10-20x slower:\n"
            "       30 epochs on the full set could take many hours.\n"
            "    3. Pin TensorFlow 2.10 with Python 3.10. That is the last release with\n"
            "       native Windows GPU support, and it is old enough to break parts of\n"
            "       this notebook. Not recommended."
        )
    return True, ""


def torch_free_nvidia_check() -> str:
    """nvidia-smi is present on any machine with a working driver."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return "nvidia-smi not found (no NVIDIA driver visible from here)"
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total,driver_version",
                              "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=20)
        return out.stdout.strip() or "nvidia-smi returned nothing"
    except Exception as e:  # noqa: BLE001
        return f"nvidia-smi failed: {e}"


# ─────────────────────────────────────────────────────────────
# stage 1: build the virtual environment, then re-enter it
# ─────────────────────────────────────────────────────────────
def bootstrap(argv):
    rule("HealSense local setup")
    if not check_python():
        sys.exit(2)

    gpu_ok, note = gpu_advice()
    if note:
        rule("GPU check")
        say(note)
        say("\nContinuing with CPU. This is safe, just slow.\n")

    if not NOTEBOOK.exists():
        say(f"ERROR: notebook not found next to this script:\n  {NOTEBOOK}")
        sys.exit(2)

    if VENV.exists() and ("--reinstall" in argv):
        say(f"Removing existing environment: {VENV}")
        shutil.rmtree(VENV, ignore_errors=True)

    if not venv_python().exists():
        say(f"Creating virtual environment: {VENV}")
        try:
            subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
        except subprocess.CalledProcessError:
            say("\nERROR: could not create a venv. On Debian/Ubuntu install python3-venv:\n"
                "  sudo apt install python3-venv")
            sys.exit(2)
    else:
        say(f"Reusing existing environment: {VENV}")

    py = str(venv_python())

    # Install into OUR venv, whatever the ambient shell says. A stray PIP_PYTHON
    # (pip's `--python` override, settable via env) or VIRTUAL_ENV would otherwise
    # send the packages to a different interpreter while pip still reports success.
    ienv = os.environ.copy()
    ienv.pop("PIP_PYTHON", None)
    ienv.pop("PYTHONHOME", None)
    ienv["VIRTUAL_ENV"] = str(VENV)

    rule("Installing packages (this is the slow part, once only)")
    say("  " + "\n  ".join(PACKAGES))
    say("")
    subprocess.run([py, "-m", "pip", "install", "--upgrade", "pip", "-q"],
                   check=False, env=ienv)

    # tensorflow[and-cuda] pulls the CUDA libraries on Linux, so no system CUDA
    # install is needed. On Windows it is a plain CPU wheel.
    pkgs = list(PACKAGES)
    if platform.system() == "Linux":
        pkgs[0] = "tensorflow[and-cuda]" + PACKAGES[0][len("tensorflow"):]

    r = subprocess.run([py, "-m", "pip", "install", "-q", *pkgs], env=ienv)
    if r.returncode != 0:
        say("\nERROR: package installation failed. Common causes:")
        say("  - no internet / proxy blocking pypi.org")
        say("  - Python version too new for the TensorFlow wheel")
        say("  - not enough disk space (the environment needs roughly 3-4 GB)")
        sys.exit(2)

    # Verify the install actually landed where we will run it. pip can exit 0
    # having written elsewhere, and that failure only surfaces much later.
    chk = subprocess.run([py, "-c", "import tensorflow, numpy, pandas, sklearn, matplotlib, joblib"],
                         capture_output=True, text=True, env=ienv)
    if chk.returncode != 0:
        say("\nERROR: packages installed but cannot be imported from the new environment.")
        say(chk.stderr.strip()[-1500:])
        say(f"\nInterpreter used: {py}")
        sys.exit(2)

    rule("Setup complete")
    say("Starting the notebook. Use --smoke first if you want a 10-minute check.\n")

    cmd = [py, str(Path(__file__).resolve()), MARKER, *argv]
    sys.exit(subprocess.run(cmd, cwd=str(HERE)).returncode)


# ─────────────────────────────────────────────────────────────
# stage 2: run the notebook inside the environment
# ─────────────────────────────────────────────────────────────
class Tee:
    """Write to the console and to the log at the same time."""

    def __init__(self, path):
        self.f = open(path, "a", encoding="utf-8", buffering=1)
        self.stdout = sys.stdout

    def write(self, s):
        self.stdout.write(s)
        self.f.write(s)

    def flush(self):
        self.stdout.flush()
        self.f.flush()


def run_notebook(args):
    if not NOTEBOOK.exists():
        say(f"ERROR: notebook not found: {NOTEBOOK}")
        sys.exit(2)

    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    code_cells = [(i, "".join(c["source"]))
                  for i, c in enumerate(nb["cells"]) if c["cell_type"] == "code"]

    data = Path(args.data).expanduser().resolve()
    # Accept "run_local.py" being invoked from anywhere.
    if not data.is_absolute():
        data = (HERE / args.data).resolve()
    if not data.exists():
        say(f"ERROR: dataset not found:\n  {data}\n"
            "Put Dataset.csv next to this script, or pass --data /path/to/Dataset.csv")
        sys.exit(2)

    os.environ["HEALSENSE_CSV"] = str(data)
    os.environ["HEALSENSE_EPOCHS"] = str(args.epochs)
    os.environ["HEALSENSE_SEEDS"] = args.seeds
    os.environ["MPLBACKEND"] = "Agg"          # headless-safe; figures are still saved
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "1")

    if args.cpu:
        os.environ["CUDA_VISIBLE_DEVICES"] = "-1"

    if args.smoke:
        os.environ["HEALSENSE_PATIENTS"] = "2000"
        os.environ["HEALSENSE_EPOCHS"] = "1"
        os.environ["HEALSENSE_SEEDS"] = "42"

    rule("HealSense v7.3 — local run")
    if args.smoke:
        say("SMOKE MODE: 2,000 patients, 1 epoch, 1 seed. "
            "This tests the plumbing, not the science.\n")
    say(f"Dataset      : {data}")
    say(f"Notebook     : {NOTEBOOK.name}")
    say(f"Epochs       : {os.environ['HEALSENSE_EPOCHS']}")
    say(f"Seeds        : {os.environ['HEALSENSE_SEEDS']}")
    say(f"Patients     : {os.environ.get('HEALSENSE_PATIENTS', 'all')}")
    say(f"Log          : {LOG}")
    say(f"Started      : {time.strftime('%Y-%m-%d %H:%M:%S')}")

    import tensorflow as tf  # noqa: F401  (import here so failures are reported plainly)
    say(f"TensorFlow   : {tf.__version__}")
    devs = tf.config.list_physical_devices("GPU")
    say(f"GPU visible  : {[d.name for d in devs] if devs else 'NONE (CPU)'}")
    if not devs:
        say(f"nvidia-smi   : {torch_free_nvidia_check()}")
        say("Training on CPU. If you expected the 3060 Ti and are on Windows, see the note above.")

    say("")
    say("Running cells. Ctrl+C stops the run; finished artifacts stay on disk.")
    say("")

    g = {"__name__": "__main__", "__builtins__": __builtins__}
    t_start = time.time()

    for idx, (cell_no, src) in enumerate(code_cells):
        if not src.strip():
            continue
        head = src.strip().splitlines()[0][:70]
        say(f"\n{'—' * 72}\n[{idx + 1}/{len(code_cells)}] cell {cell_no}: {head}\n{'—' * 72}")
        t0 = time.time()
        try:
            exec(compile(src, f"<cell {cell_no}>", "exec"), g)
        except Exception:
            import traceback
            say(f"\n\n*** FAILED in cell {cell_no} after {time.time() - t0:.1f}s ***")
            traceback.print_exc()
            say("\nNothing above this line should be treated as a result. "
                "The full log is at:")
            say(f"  {LOG}")
            sys.exit(1)
        say(f"   ok ({time.time() - t0:.1f}s)")

    elapsed = time.time() - t_start
    rule("DONE")
    say(f"Total wall time: {elapsed / 60:.1f} min")
    say(f"Log: {LOG}")
    say("")
    say("Artifacts are in the folder printed above as 'Saved to ...'.")
    say("The numbers to copy into your report are under FINAL METRIC SUMMARY,")
    say("PATIENT-CLUSTERED BOOTSTRAP, and the seed-sweep table.")


# ─────────────────────────────────────────────────────────────
def main():
    argv = sys.argv[1:]
    in_venv = bool(argv) and argv[0] == MARKER
    if in_venv:
        argv = argv[1:]

    p = argparse.ArgumentParser(add_help=not in_venv)
    p.add_argument("--data", default="Dataset.csv")
    p.add_argument("--epochs", default="30")
    p.add_argument("--seeds", default="42,43,44,45,46")
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--cpu", action="store_true")
    p.add_argument("--no-venv", action="store_true")
    p.add_argument("--reinstall", action="store_true")
    args = p.parse_args(argv)

    if not in_venv and not args.no_venv:
        bootstrap(argv)
        return

    LOG.write_text("", encoding="utf-8")
    sys.stdout = Tee(LOG)
    try:
        run_notebook(args)
    except KeyboardInterrupt:
        say("\n\nInterrupted by user. Partial artifacts may exist.")
        sys.exit(130)
    finally:
        sys.stdout.flush()


if __name__ == "__main__":
    main()
