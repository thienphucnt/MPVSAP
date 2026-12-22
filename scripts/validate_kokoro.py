#!/usr/bin/env python3
"""
Kokoro TTS Asset Validator
Thin wrapper delegating to `mpvsap.audio.ensure_kokoro_model_files` (single source of truth).
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mpvsap.audio import ensure_kokoro_model_files


def main():
    print("=== Validating Kokoro TTS Model Assets Integrity ===")
    ensure_kokoro_model_files(verbose=True)
    print("=== Kokoro TTS Model Asset Validation Complete ===")


if __name__ == "__main__":
    main()
