"""Replay the captured 'static red' sequence byte-for-byte (from OpenRGB issue 2641)."""
import time
import hid

VID, PID = 0x04D9, 0xA1CD


def open_iface(page):
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] == page:
            h = hid.device()
            h.open_path(d["path"])
            return h
    raise SystemExit(f"interface 0x{page:04x} not found")


cmd = open_iface(0xFF01)     # MI_02: feature 8B + output 64B
status = open_iface(0xFF02)  # MI_01 COL01: 12-byte status reports
status.set_nonblocking(True)

# 1. Read-only liveness: the hello the official app sent, then read the reply.
cmd.send_feature_report(bytes.fromhex("00 80 00 00 00 00 55 aa 00"))
time.sleep(0.05)
print("hello reply:", bytes(cmd.get_feature_report(0, 9)).hex(" "))

# 2. Exact red sequence.
start = bytes.fromhex("00 30 00 00 00 00 55 aa 00")
table = bytes.fromhex(
    "3f 00 00 00 3f 00 3f 3f 00 00 00 3f 00 3f 3f 3f 00 3f 3f 3f 3f 00 77 00"
    " a8 49 92 06 00 00 00 00 00 00 00 00 28 1f 93 02 b8 bd 65 00 a4 43 c6 67"
    " 00 00 00 00 59 00 00 00 18 bf 65 00 40 58 45 05")
assert len(table) == 64
setmode = bytes.fromhex("00 08 00 3f 01 01 00 c4 3b")

cmd.send_feature_report(start)
time.sleep(0.02)
print("wrote table:", cmd.write(b"\x00" + table))
time.sleep(0.02)
cmd.send_feature_report(setmode)

time.sleep(0.3)
while True:
    r = status.read(64)
    if not r:
        break
    print("status:", bytes(r).hex(" "))
