"""Launch the official Firefly app under Frida and log every HID call it makes.

Read-only observation: we only log arguments/results; nothing is modified.
Usage: python trace_firefly.py   (Ctrl+C or close Firefly to stop)
Log: ../captures/firefly_trace.log
"""
import sys
import time
from pathlib import Path

import frida

EXE = r"C:\Program Files (x86)\Cosmic Byte\Firefly\FIREFLY.exe"
LOG = Path(__file__).resolve().parent.parent / "captures" / "firefly_trace.log"

JS = r"""
function hex(p, n) {
  if (p.isNull() || n <= 0) return '';
  n = Math.min(n, 600);
  const b = new Uint8Array(p.readByteArray(n));
  return Array.from(b, x => ('0' + x.toString(16)).slice(-2)).join(' ');
}
function hookHidapi() {
  const m = Process.findModuleByName('hidapi.dll');
  if (!m) return false;
  const f = (n) => m.findExportByName(n);
  const H = {
    hid_open: [a => `vid=${a[0].toInt32().toString(16)} pid=${a[1].toInt32().toString(16)}`],
    hid_open_path: [a => 'path=' + a[0].readCString()],
    hid_write: [a => `len=${a[2].toInt32()} ${hex(a[1], a[2].toInt32())}`],
    hid_send_feature_report: [a => `len=${a[2].toInt32()} ${hex(a[1], a[2].toInt32())}`],
    hid_get_feature_report: [a => { this_buf = a[1]; return `req len=${a[2].toInt32()} id=${a[1].readU8()}`; }, true],
    hid_read: [a => `max=${a[2].toInt32()}`, true],
    hid_read_timeout: [a => `max=${a[2].toInt32()} to=${a[3].toInt32()}`, true],
    hid_enumerate: [a => `vid=${a[0].toInt32().toString(16)} pid=${a[1].toInt32().toString(16)}`],
    hid_close: [a => ''],
    hid_error: [a => ''],
  };
  for (const name in H) {
    const addr = f(name);
    if (!addr) continue;
    const [fmt, readsBuf] = H[name];
    Interceptor.attach(addr, {
      onEnter(args) { this.buf = args[1]; send(`${name}(${fmt(args)})`); },
      onLeave(ret) {
        let s = `  -> ${ret.toInt32()}`;
        if (readsBuf && ret.toInt32() > 0) s += '  data: ' + hex(this.buf, ret.toInt32());
        if (name === 'hid_enumerate') {
          // walk the linked list: struct hid_device_info { char* path; ushort vid; ushort pid; ... next at end }
          let p = ret, i = 0;
          while (!p.isNull() && i < 20) {
            s += `\n     dev ${p.add(Process.pointerSize).readU16().toString(16)}:${p.add(Process.pointerSize + 2).readU16().toString(16)} ${p.readPointer().readCString()}`;
            const nextOff = Process.pointerSize === 4 ? 40 : 64;
            p = p.add(nextOff).readPointer(); i++;
          }
        }
        if (name === 'hid_error' && !ret.isNull()) s += ' ' + ret.readUtf16String();
        send(s);
      }
    });
  }
  return true;
}
if (!hookHidapi()) {
  const iv = setInterval(() => { if (hookHidapi()) { send('hooked hidapi'); clearInterval(iv); } }, 50);
} else send('hooked hidapi');
"""


def main():
    LOG.parent.mkdir(exist_ok=True)
    log = LOG.open("w", encoding="utf-8")

    def on_msg(msg, data):
        line = msg.get("payload") if msg["type"] == "send" else str(msg)
        stamp = time.strftime("%H:%M:%S")
        print(stamp, line, flush=True)
        log.write(f"{stamp} {line}\n")
        log.flush()

    pid = frida.spawn([EXE])
    session = frida.attach(pid)
    script = session.create_script(JS)
    script.on("message", on_msg)
    script.load()
    frida.resume(pid)
    print("tracing pid", pid, "- use the Firefly app now; close it to stop", flush=True)
    done = []
    session.on("detached", lambda *a: done.append(1))
    try:
        while not done:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    log.close()


if __name__ == "__main__":
    sys.exit(main())
