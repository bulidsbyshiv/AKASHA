"""
AKASHA — Voice pipeline (kept for backwards compatibility).
The real implementation now lives in voice/assistant.py (wake word + emotional TTS).

    python akasha_core/voice/voice_pipeline.py --user shivansh
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from voice.assistant import main  # noqa: E402

if __name__ == "__main__":
    main()
