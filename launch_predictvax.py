#!/usr/bin/env python3
# One-click launcher for the PredictVax Streamlit app.
# - Creates .venv if missing
# - Installs requirements (or a safe fallback)
# - Runs: streamlit run predictvax_app.py

import os
import sys
import subprocess
from pathlib import Path

REQ_FALLBACK = """streamlit==1.39.0
pandas
numpy
matplotlib
python-pptx
reportlab
requests
"""

def run(cmd):
    print(">", " ".join(cmd))
    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        sys.exit(proc.returncode)

def main():
    here = Path(__file__).resolve().parent
    req = here / "requirements.txt"
    app = here / "predictvax_app.py"
    if not app.exists():
        print("ERROR: predictvax_app.py not found in", here)
        sys.exit(1)

    # Ensure requirements.txt
    if not req.exists():
        print("No requirements.txt found — writing a basic one.")
        req.write_text(REQ_FALLBACK, encoding="utf-8")

    # Create venv if needed
    venv_dir = here / ".venv"
    if not venv_dir.exists():
        print("Creating virtual environment in .venv ...")
        run([sys.executable, "-m", "venv", str(venv_dir)])

    # Resolve paths
    if os.name == "nt":
        pip = venv_dir / "Scripts" / "pip.exe"
        py  = venv_dir / "Scripts" / "python.exe"
        streamlit = venv_dir / "Scripts" / "streamlit.exe"
    else:
        pip = venv_dir / "bin" / "pip"
        py  = venv_dir / "bin" / "python"
        streamlit = venv_dir / "bin" / "streamlit"

    # Upgrade pip and install reqs
    run([str(py), "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel"])
    run([str(pip), "install", "-r", str(req)])

    # Launch
    print("\nLaunching PredictVax on http://localhost:8501 ...\n")
    os.execv(str(streamlit), [str(streamlit), "run", str(app)])

if __name__ == "__main__":
    main()
