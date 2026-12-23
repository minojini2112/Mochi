"""Download the small offline speech model used for the "Hey Mochi" wake word.

Run with:  python -m mochi.voice.download_model
"""
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from mochi.voice.engine import MODEL_DIR

URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"


def main() -> int:
    if (MODEL_DIR / "am").exists() or (MODEL_DIR / "conf").exists():
        print("Wake-word model already installed.")
        return 0
    print("Downloading the wake-word model (about 40 MB)...")
    tmp = Path(tempfile.mkdtemp())
    zpath = tmp / "model.zip"
    try:
        def progress(blocks, size, total):
            if total > 0:
                pct = min(100, blocks * size * 100 // total)
                print(f"\r  {pct}%", end="", flush=True)
        urllib.request.urlretrieve(URL, zpath, progress)
        print()
        with zipfile.ZipFile(zpath) as z:
            z.extractall(tmp)
        inner = next(p for p in tmp.iterdir() if p.is_dir())
        MODEL_DIR.parent.mkdir(parents=True, exist_ok=True)
        if MODEL_DIR.exists():
            shutil.rmtree(MODEL_DIR)
        shutil.move(str(inner), str(MODEL_DIR))
        print("Wake-word model installed.")
        return 0
    except Exception as e:
        print(f"\nCouldn't download the wake-word model: {e}")
        print("Mochi still works with the push-to-talk hotkey and the mic button.")
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
