"""Set one state via the app's protocol layer and print the keyboard's status reply.

Usage: python set_state.py mode [color] [brightness] [speed] [direction] [R G B]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from gk16 import MODES, Keyboard, State  # noqa: E402

a = [int(x, 0) for x in sys.argv[1:]]
defaults = [0, 0, 0x3F, 1, 1, 255, 255, 255]
a += defaults[len(a):]
st = State(mode=a[0], color=a[1], brightness=a[2], speed=a[3], direction=a[4],
           custom_rgb=tuple(a[5:8]))

kb = Keyboard()
seen = []
kb.listeners.append(lambda s: seen.append(s))
kb.connect()
time.sleep(0.4)
print("before:", seen[-1] if seen else None)
print("request:", MODES[st.mode] if st.mode < len(MODES) else st.mode, st)
print("result:", kb.apply(st))
time.sleep(0.4)
kb.query()
time.sleep(0.4)
print("after:", seen[-1] if seen else None)
kb.close()
