"""Print host->device / device->host payloads from USBPcap pcapng files.

Usage: python dump_usbpcap.py <file.pcapng> [device_address]
"""
import struct
import sys


def blocks(data):
    off = 0
    while off + 12 <= len(data):
        btype, blen = struct.unpack_from("<II", data, off)
        if blen < 12:
            break
        yield btype, data[off + 8: off + blen - 4]
        off += blen


def main():
    path = sys.argv[1]
    want = int(sys.argv[2]) if len(sys.argv) > 2 else None
    data = open(path, "rb").read()
    for btype, body in blocks(data):
        if btype != 6:  # Enhanced Packet Block
            continue
        caplen = struct.unpack_from("<I", body, 12)[0]
        pkt = body[20:20 + caplen]
        hlen, irp, status, func, info, bus, dev, ep, xfer, dlen = struct.unpack_from(
            "<HQIHBHHBBI", pkt, 0)
        if want is not None and dev != want:
            continue
        payload = pkt[hlen:]
        to_host = bool(info & 1)
        if xfer == 2 and hlen >= 28:  # control: stage byte at offset 27
            stage = pkt[27]
            if stage == 0 and not to_host:  # setup + data
                setup, rest = payload[:8], payload[8:]
                print(f"CTRL OUT setup={setup.hex(' ')} data={rest.hex(' ')}")
            continue
        if not payload:
            continue
        kind = {1: "INTR", 3: "BULK", 0: "ISO"}.get(xfer, str(xfer))
        direction = "IN " if to_host else "OUT"
        print(f"{kind} {direction} ep=0x{ep:02x} len={len(payload)} {payload.hex(' ')}")


if __name__ == "__main__":
    main()
