"""Dry run of the official Firefly app: force its 'protocol 1' path, but BLOCK every
packet it tries to send (logged only). The hello (0x80) is the only packet allowed
through, because the app needs its reply and we already know it's harmless.

Usage (needs admin, because FIREFLY.exe requires elevation):
    python dryrun_firefly.py
Log: ../captures/firefly_dryrun.log
"""
import time
from pathlib import Path

import frida

EXE = r"C:\Program Files (x86)\Cosmic Byte\Firefly\FIREFLY.exe"
LOG = Path(__file__).resolve().parent.parent / "captures" / "firefly_dryrun.log"

JS = r"""
const exe = Process.enumerateModules()[0];
const base = exe.base;
const rva = (va) => base.add(va - 0x400000);
const FLAG = rva(0x426004);           // 1 = protocol 1 (talks to keyboard), 0 = silent

function hex(p, n) {
  n = Math.min(n, 700);
  const b = new Uint8Array(p.readByteArray(n));
  return Array.from(b, x => ('0' + x.toString(16)).slice(-2)).join(' ');
}

// After the version check stores 0 into the flag, set it back to 1.
Interceptor.attach(rva(0x412703), { onEnter() { FLAG.writeU8(1); send('forced protocol 1'); } });

let hid = null;
function hook() {
  hid = Process.findModuleByName('hidapi.dll');
  if (!hid) return false;
  const sfr = hid.findExportByName('hid_send_feature_report');
  const wr = hid.findExportByName('hid_write');
  const realSfr = new NativeFunction(sfr, 'int', ['pointer', 'pointer', 'uint']);
  Interceptor.replace(sfr, new NativeCallback((dev, buf, len) => {
    const cmd = buf.add(1).readU8();
    if (cmd & 0x80) { send('PASS read ' + hex(buf, len)); return realSfr(dev, buf, len); }
    send('BLOCK feature len=' + len + ' ' + hex(buf, len));
    return len;
  }, 'int', ['pointer', 'pointer', 'uint']));
  Interceptor.replace(wr, new NativeCallback((dev, buf, len) => {
    send('BLOCK write len=' + len + ' ' + hex(buf, len));
    return len;
  }, 'int', ['pointer', 'pointer', 'uint']));
  const gfr = hid.findExportByName('hid_get_feature_report');
  Interceptor.attach(gfr, {
    onEnter(a) { this.buf = a[1]; },
    onLeave(r) { if (r.toInt32() > 0) send('  reply ' + hex(this.buf, r.toInt32())); }
  });
  return true;
}
if (!hook()) { const iv = setInterval(() => { if (hook()) { send('hooked'); clearInterval(iv); } }, 20); }
else send('hooked');
"""


def main():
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
