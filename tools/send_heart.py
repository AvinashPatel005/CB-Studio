"""Upload the static purple heart (per-key test) and print the keyboard's status."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from gk16 import Keyboard  # noqa: E402
from perkey import heart_colors, upload  # noqa: E402

kb = Keyboard()
seen = []
kb.listeners.append(seen.append)
kb.connect()
time.sleep(0.4)
print("before:", seen[-1] if seen else None)
print("result:", upload(kb, heart_colors()))
time.sleep(0.5)
kb.query()
time.sleep(0.5)
print("after:", seen[-1] if seen else None)
kb.close()
