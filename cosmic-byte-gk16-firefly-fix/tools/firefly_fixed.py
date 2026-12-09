"""Launch the official Cosmic Byte Firefly app with the firmware-version check fixed.

Why it's needed: FIREFLY.exe only enables keyboard communication for firmware
0x0804 / 0x0102. This keyboard reports 0x0202, so the app silently sends nothing.
This launcher flips the app's "protocol 1" flag after the check (no files modified).

Safety: only commands verified on this keyboard are allowed through:
  reads (0x80-0xFF), 0x30 start + colour table, 0x12 per-key pages, 0x08 set mode.
Key remapping (0x0c/0x0d), macros and other untested commands are blocked,
together with the data packets that follow them.
Log: ../captures/firefly_fixed.log
"""
import hashlib
import sys
import time
from pathlib import Path

import frida

EXE = r"C:\Program Files (x86)\Cosmic Byte\Firefly\FIREFLY.exe"
# The code addresses below are only valid for this exact build
# ("Firefly Keyboard Software V5 July 23", FireflySetup_20230710_Black.exe).
KNOWN_SHA256 = "1bcb51b40803cb1d0f1c2b6c90fe0bcb6596ab8faf8c299ed905028792c140a3"
if getattr(sys, "frozen", False):
    import os
    LOG = Path(os.environ.get("APPDATA", Path.home())) / "GK16 Studio" / "firefly_fixed.log"
else:
    LOG = Path(__file__).resolve().parent.parent / "captures" / "firefly_fixed.log"

JS = r"""
const base = Process.enumerateModules()[0].base;
const rva = (va) => base.add(va - 0x400000);
const FLAG = rva(0x426004);
Interceptor.attach(rva(0x412703), { onEnter() { FLAG.writeU8(1); send('fixed version check'); } });

const ALLOWED = new Set([0x30, 0x12, 0x08]);
let lastCmd = 0;
function hex(p, n) {
  const b = new Uint8Array(p.readByteArray(Math.min(n, 16)));
  return Array.from(b, x => ('0' + x.toString(16)).slice(-2)).join(' ');
}
function hook() {
  const hid = Process.findModuleByName('hidapi.dll');
  if (!hid) return false;
  const sfr = hid.findExportByName('hid_send_feature_report');
  const wr = hid.findExportByName('hid_write');
  const realSfr = new NativeFunction(sfr, 'int', ['pointer', 'pointer', 'uint']);
  const realWr = new NativeFunction(wr, 'int', ['pointer', 'pointer', 'uint']);
  Interceptor.replace(sfr, new NativeCallback((dev, buf, len) => {
    const cmd = buf.add(1).readU8();
    if (cmd & 0x80) return realSfr(dev, buf, len);          // reads
    lastCmd = cmd;
    if (ALLOWED.has(cmd)) { send('send ' + hex(buf, len)); return realSfr(dev, buf, len); }
    send('BLOCKED untested command ' + hex(buf, len));
    return len;
  }, 'int', ['pointer', 'pointer', 'uint']));
  Interceptor.replace(wr, new NativeCallback((dev, buf, len) => {
    if (lastCmd === 0x30 || lastCmd === 0x12) return realWr(dev, buf, len);
    send('BLOCKED data for command 0x' + lastCmd.toString(16));
    return len;
  }, 'int', ['pointer', 'pointer', 'uint']));
  return true;
}
if (!hook()) { const iv = setInterval(() => { if (hook()) clearInterval(iv); }, 20); }
"""


def main():
    digest = hashlib.sha256(Path(EXE).read_bytes()).hexdigest()
    if digest != KNOWN_SHA256:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            None, "This FIREFLY.exe is a different version than the one this fix was made "
                  "for, so the fix was not applied.\n\nSHA-256: " + digest,
            "Firefly (Fixed)", 0x10)
        sys.exit(1)
    LOG.parent.mkdir(exist_ok=True)
    log = LOG.open("w", encoding="utf-8")

    def on_msg(msg, data):
        line = msg.get("payload") if msg["type"] == "send" else str(msg)
        log.write(time.strftime("%H:%M:%S ") + str(line) + "\n")
        log.flush()

    pid = frida.spawn([EXE])
    session = frida.attach(pid)
    script = session.create_script(JS)
    script.on("message", on_msg)
    script.load()
    frida.resume(pid)
    done = []
    session.on("detached", lambda *a: done.append(1))
    while not done:
        time.sleep(0.5)
    log.close()


if __name__ == "__main__":
    main()
