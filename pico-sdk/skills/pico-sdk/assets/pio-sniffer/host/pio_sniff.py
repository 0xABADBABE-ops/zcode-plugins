#!/usr/bin/env python3
"""Host side of the pico-sniffer template: read the capture stream from the Pico's USB CDC port
(or from a saved file), decode it, and optionally write a VCD for PulseView / GTKWave.

    python pio_sniff.py COM5 --vcd cap.vcd --decode i2c --i2c SDA=0,SCL=1
    python pio_sniff.py /dev/ttyACM0 --decode spi --spi SCK=6,MOSI=7,MISO=4,CS=5 --spi-mode 0
    python pio_sniff.py COM5 --raw cap.bin                    # save the stream for later
    python pio_sniff.py --from-file cap.bin --decode i2c --i2c SDA=0,SCL=1

Pin numbers are GPIO numbers by default; a number below the firmware's pin base is taken as a
channel index. Needs pyserial (pip install pyserial) only when reading from a serial port. The
firmware streams only while the host asserts DTR, which opening the port does.

Wire format (see main.c): 16-byte header "PSNF" | version | type | seq | words | sample_bits,
followed by a 28-byte INFO payload once per connection and by `words` x u32 per DATA frame. Each
u32 holds four 8-bit samples, oldest in bits 31:24; sample bit N is GPIO (pin_base + N). A gap in
`seq` means the firmware dropped blocks (its ring was full), not that bytes were lost on the wire.
"""
from __future__ import annotations

import argparse
import struct
import sys
import time

MAGIC = b"PSNF"
VERSION = 1
TYPE_INFO = 1
TYPE_DATA = 2
MODE_CONTINUOUS = 0
MODE_CLOCKED = 1
INFO_KEYS = ("mode", "sample_hz", "clk_hz", "pin_base", "pin_count", "block_words", "ring_blocks")
HEADER = struct.Struct("<IHHIHH")  # magic, version, type, seq, words, sample_bits
INFO = struct.Struct("<7I")
SAMPLES_PER_WORD = 4


# --------------------------------------------------------------------------- framing

class FrameReader:
    """Incremental parser for the framed stream. feed() returns the complete frames in `data`."""

    def __init__(self) -> None:
        self.buf = bytearray()
        self.info: dict | None = None
        self.frames = 0
        self.resyncs = 0
        self.dropped = 0
        self.samples = 0
        self._last_seq: int | None = None

    def feed(self, data: bytes) -> list[tuple[int, int, bytes, int]]:
        """Returns (type, seq, payload, gap): gap counts the whole blocks the firmware dropped
        immediately before this frame (0 for INFO frames and for the first DATA of a connection)."""
        self.buf += data
        out = []
        while True:
            frame = self._next()
            if frame is None:
                break
            out.append(frame)
        return out

    def _next(self):
        while True:
            start = self.buf.find(MAGIC)
            if start < 0:
                # Keep the last three bytes: they may be the start of a magic that is still arriving.
                keep = min(3, len(self.buf))
                if len(self.buf) > keep:
                    del self.buf[: len(self.buf) - keep]
                    self.resyncs += 1
                return None
            if start > 0:
                del self.buf[:start]
                self.resyncs += 1
            if len(self.buf) < HEADER.size:
                return None
            _magic, version, ftype, seq, words, bits = HEADER.unpack_from(self.buf)
            valid = version == VERSION and bits == 8 and ftype in (TYPE_INFO, TYPE_DATA)
            if valid and ftype == TYPE_DATA and self.info is not None:
                valid = words == self.info["block_words"]
            if not valid:
                # Not a real header: the magic occurred inside payload data. Drop one byte and
                # keep scanning - more frames may follow in this same chunk.
                self.resyncs += 1
                del self.buf[:1]
                continue
            payload_len = INFO.size if ftype == TYPE_INFO else words * 4
            if len(self.buf) < HEADER.size + payload_len:
                return None
            payload = bytes(self.buf[HEADER.size : HEADER.size + payload_len])
            del self.buf[: HEADER.size + payload_len]
            self.frames += 1
            gap = 0
            if ftype == TYPE_INFO:
                self.info = dict(zip(INFO_KEYS, INFO.unpack(payload)))
                self._last_seq = None  # a new connection restarts the sequence
            else:
                expected = None if self._last_seq is None else (self._last_seq + 1) & 0xFFFFFFFF
                if expected is not None:
                    delta = (seq - expected) & 0xFFFFFFFF
                    if delta > 0x7FFFFFFF:
                        # Duplicate or out-of-order sequence: impossible from the firmware (a single
                        # monotonic counter), so it is an anomaly to resync over - never a gap.
                        # A genuine gap that spans the 32-bit wrap has delta < 2^31.
                        self.resyncs += 1
                    else:
                        gap = delta
                self.dropped += gap
                self._last_seq = seq
                self.samples += words * SAMPLES_PER_WORD
            return ftype, seq, payload, gap


    def expected_seq(self) -> int | None:
        """Sequence number the next DATA frame must carry to be contiguous. Only meaningful between
        feed() calls; the per-frame gap is returned by feed() itself."""
        return None if self._last_seq is None else (self._last_seq + 1) & 0xFFFFFFFF


def words_to_samples(payload: bytes):
    """Yield the 8-bit samples of one DATA payload, oldest first."""
    for (w,) in struct.iter_unpack("<I", payload):
        yield (w >> 24) & 0xFF
        yield (w >> 16) & 0xFF
        yield (w >> 8) & 0xFF
        yield w & 0xFF


def build_frame(ftype: int, seq: int, payload: bytes, sample_bits: int = 8) -> bytes:
    """Inverse of FrameReader: used by tests and by tools that synthesize captures."""
    words = len(payload) // 4
    return HEADER.pack(int.from_bytes(MAGIC, "little"), VERSION, ftype, seq, words, sample_bits) + payload


# --------------------------------------------------------------------------- VCD

class VcdWriter:
    """Value Change Dump with one 1-bit signal per captured channel. Timestamps in nanoseconds."""

    def __init__(self, fh, count: int, first_gpio: int, ns_per_sample: float):
        self.fh = fh
        self.count = count
        self.ns_per_sample = ns_per_sample
        self.prev: int | None = None
        fh.write("$timescale 1ns $end\n$scope module sniffer $end\n")
        for i in range(count):
            fh.write(f"$var wire 1 ch{i} GPIO{first_gpio + i} $end\n")
        fh.write("$upscope $end\n$enddefinitions $end\n")

    def write(self, index: int, sample: int) -> None:
        if sample == self.prev:
            return
        if self.prev is None:
            self.fh.write("$dumpvars\n")
            self.fh.writelines(f"{(sample >> i) & 1}!{i}\n" for i in range(self.count))
            self.fh.write("$end\n")
        else:
            self.fh.write(f"#{round(index * self.ns_per_sample)}\n")
            self.fh.writelines(f"{(sample >> i) & 1}!{i}\n" for i in range(self.count) if (sample ^ self.prev) >> i & 1)
        self.prev = sample


# --------------------------------------------------------------------------- decoders
# Both decoders are stateful and take one sample at a time, so a transaction that spans any
# number of frames is decoded intact. feed() returns the events completed by that sample.

class I2cDecoder:
    """Data bits on rising edges of SCL; START/STOP are SDA changes while SCL is high."""

    def __init__(self, sda: int, scl: int):
        self.sda, self.scl = sda, scl
        self.prev_scl = self.prev_sda = None
        self.acc = self.bits = 0
        self.expect_ack = False

    def reset(self) -> None:
        """Drop all state after a gap in the capture: a transaction spanning the gap is garbage."""
        self.prev_scl = self.prev_sda = None
        self.acc = self.bits = 0
        self.expect_ack = False

    def feed(self, sample: int, index: int) -> list[tuple[str, int, int]]:
        sda = (sample >> self.sda) & 1
        scl = (sample >> self.scl) & 1
        p_scl, p_sda = self.prev_scl, self.prev_sda
        self.prev_scl, self.prev_sda = scl, sda
        out: list[tuple[str, int, int]] = []
        if p_scl is None:
            return out
        if p_scl and scl:
            if p_sda and not sda:
                out.append(("start", index, 0))
                self.acc = self.bits = 0
                self.expect_ack = False
            elif not p_sda and sda:
                out.append(("stop", index, 0))
                self.acc = self.bits = 0
                self.expect_ack = False
        elif not p_scl and scl:  # rising edge: SDA holds a valid bit
            if self.expect_ack:
                out.append(("ack", index, sda))  # 0 = ACK, 1 = NACK
                self.expect_ack = False
            else:
                self.acc = (self.acc << 1) | sda
                self.bits += 1
                if self.bits == 8:
                    out.append(("byte", index, self.acc))
                    self.acc = self.bits = 0
                    self.expect_ack = True
        return out


class SpiDecoder:
    """One transaction per chip-select. Continuous captures take each bit on the mode's sampling
    edge (rising for modes 0 and 3, falling for 1 and 2). Clock-strobed captures already hold one
    sample per edge, so the samples whose clock bit equals that level are the bits."""

    def __init__(self, sck: int, mosi: int, miso: int, cs: int, mode: int, cs_active: int, strobed: bool):
        self.sck, self.mosi, self.miso, self.cs = sck, mosi, miso, cs
        self.level = 1 if mode in (0, 3) else 0
        self.cs_active = cs_active
        self.strobed = strobed
        self.prev_sck = None
        self.active = False
        self.start = 0
        self.mo = self.mi = self.n = 0

    def feed(self, sample: int, index: int) -> list[tuple]:
        sck = (sample >> self.sck) & 1
        selected = ((sample >> self.cs) & 1) == self.cs_active
        p_sck = self.prev_sck
        self.prev_sck = sck
        out = []
        if selected != self.active:
            if self.active and self.n:
                out.append(self._close(index))
            self.active = selected
            self.start, self.mo, self.mi, self.n = index, 0, 0, 0
        edge = sck == self.level and (self.strobed or (p_sck is not None and p_sck != self.level))
        if self.active and edge:
            self.mo = (self.mo << 1) | ((sample >> self.mosi) & 1)
            self.mi = (self.mi << 1) | ((sample >> self.miso) & 1)
            self.n += 1
        return out

    def flush(self, index: int) -> list[tuple]:
        """Close a transaction still open at the end of the capture."""
        if not self.active or not self.n:
            return []
        self.active = False
        return [self._close(index)]

    def reset(self) -> None:
        """Drop all state after a gap in the capture: a transaction spanning the gap is garbage,
        and the next chip-select starts fresh."""
        self.active = False
        self.prev_sck = None
        self.mo = self.mi = self.n = 0

    def _close(self, index: int) -> tuple:
        return (self.start, index, _pack(self.mo, self.n), _pack(self.mi, self.n), self.n % 8)


def _pack(bits_value: int, n: int) -> bytes:
    return bytes((bits_value >> (n - 8 * (k + 1))) & 0xFF for k in range(n // 8))


# --------------------------------------------------------------------------- formatting

class Clock:
    """Formats sample indices as wall-clock time for continuous captures, as indices for strobed."""

    def __init__(self, info: dict, strobe_ns: float):
        self.strobed = info["mode"] == MODE_CLOCKED
        self.hz = max(info["sample_hz"], 1)
        self.strobe_ns = strobe_ns

    def __call__(self, index: int) -> str:
        if self.strobed:
            return f"[{index * self.strobe_ns / 1e6:12.6f} ms~]"  # nominal: strobed captures carry no timing
        return f"[{index / self.hz:12.9f} s ]"


def format_i2c(events, clock, first_byte: dict) -> list[str]:
    """Event lines. The first byte after a START is printed as the address with R/W."""
    lines = []
    for kind, index, value in events:
        t = clock(index)
        if kind == "start":
            first_byte["pending"] = True
            lines.append(f"{t} I2C START")
        elif kind == "stop":
            lines.append(f"{t} I2C STOP")
        elif kind == "byte":
            if first_byte.pop("pending", False):
                lines.append(f"{t} I2C ADDR 0x{value >> 1:02x} {'R' if value & 1 else 'W'}")
            else:
                lines.append(f"{t} I2C DATA 0x{value:02x}")
        else:
            lines.append(f"{t} I2C   {'ACK' if value == 0 else 'NACK'}")
    return lines


def format_spi(transaction, clock) -> str:
    start, end, mo, mi, partial = transaction
    tail = f"  (+{partial} trailing bit{'s' if partial != 1 else ''})" if partial else ""
    return f"{clock(start)} SPI MOSI {mo.hex(' ') or '-'} | MISO {mi.hex(' ') or '-'}{tail}"


# --------------------------------------------------------------------------- sources

def file_chunks(path: str):
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            yield chunk


def serial_chunks(port: str):
    try:
        import serial  # pyserial
    except ImportError:
        sys.exit("pyserial is required for serial input: pip install pyserial")
    with serial.Serial(port, baudrate=115200, timeout=0.5) as ser:
        while True:
            chunk = ser.read(max(ser.in_waiting, 1))
            if chunk:
                yield chunk


# --------------------------------------------------------------------------- CLI

def parse_pins(spec: str | None, names: list[str], pin_base: int) -> dict[str, int]:
    """'SDA=0,SCL=1' -> {'sda': 0, 'scl': 1}. GPIO numbers; a number below pin_base is a channel index."""
    if not spec:
        sys.exit(f"--decode needs pin roles: {'='.join(names[:-1]) + '=' + names[-1]} form, e.g. --i2c SDA=0,SCL=1")
    given = {}
    for item in spec.split(","):
        name, _, value = item.partition("=")
        v = int(value.strip(), 0)
        given[name.strip().upper()] = v - pin_base if v >= pin_base else v
    missing = [n for n in names if n not in given]
    if missing:
        sys.exit(f"pin spec {spec!r} is missing {', '.join(missing)}")
    return {n.lower(): given[n] for n in names}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port", nargs="?", help="serial port of the Pico's CDC device (COM5, /dev/ttyACM0)")
    ap.add_argument("--from-file", help="read a saved stream instead of a serial port")
    ap.add_argument("--raw", help="also save the raw stream to this file")
    ap.add_argument("--vcd", help="write a Value Change Dump for PulseView / GTKWave")
    ap.add_argument("--decode", choices=["none", "i2c", "spi"], default="none")
    ap.add_argument("--i2c", help="I2C roles: SDA=<gpio>,SCL=<gpio>")
    ap.add_argument("--spi", help="SPI roles: SCK=<gpio>,MOSI=<gpio>,MISO=<gpio>,CS=<gpio>")
    ap.add_argument("--spi-mode", type=int, default=0, choices=[0, 1, 2, 3])
    ap.add_argument("--cs-active", type=int, default=0, choices=[0, 1])
    ap.add_argument("--strobe-ns", type=float, default=100.0, help="nominal time per sample in clock-strobed mode (labels and VCD only)")
    ap.add_argument("--seconds", type=float, default=0.0, help="stop after this much wall time (0 = until Ctrl+C)")
    ap.add_argument("--limit-samples", type=int, default=0, help="stop after this many samples")
    ap.add_argument("--quiet", action="store_true", help="print only the summary")
    args = ap.parse_args(argv)
    if not args.port and not args.from_file:
        ap.error("give a serial port or --from-file")

    reader = FrameReader()
    raw = open(args.raw, "wb") if args.raw else None
    vcd_fh = open(args.vcd, "w") if args.vcd else None
    vcd = None
    clock = None
    decoder = None
    first_byte: dict = {}
    index = events = 0
    gap_blocks = gap_samples = 0
    started = time.monotonic()
    chunks = file_chunks(args.from_file) if args.from_file else serial_chunks(args.port)

    def stop() -> bool:
        return (args.limit_samples and index >= args.limit_samples) or \
               (args.seconds and time.monotonic() - started > args.seconds)

    def show(line: str) -> None:
        if not args.quiet:
            print(line, flush=True)

    def on_frame(ftype: int, seq: int, payload: bytes, gap: int) -> None:
        nonlocal vcd, clock, decoder, index, events, gap_blocks, gap_samples
        if ftype == TYPE_INFO:
            info = reader.info
            clock = Clock(info, args.strobe_ns)
            strobed = info["mode"] == MODE_CLOCKED
            if args.decode == "i2c":
                pins = parse_pins(args.i2c, ["SDA", "SCL"], info["pin_base"])
                decoder = ("i2c", I2cDecoder(pins["sda"], pins["scl"]))
            elif args.decode == "spi":
                pins = parse_pins(args.spi, ["SCK", "MOSI", "MISO", "CS"], info["pin_base"])
                decoder = ("spi", SpiDecoder(pins["sck"], pins["mosi"], pins["miso"], pins["cs"], args.spi_mode, args.cs_active, strobed))
            if vcd_fh:
                ns = args.strobe_ns if strobed else 1e9 / max(info["sample_hz"], 1)
                vcd = VcdWriter(vcd_fh, info["pin_count"], info["pin_base"], ns)
            show(_describe(info))
            return
        # The firmware drops whole blocks when its ring is full. `gap` blocks of samples are
        # missing before this frame: advance the timeline past them (VCD timestamps stay honest)
        # and reset the decoder, because a transaction spanning the gap cannot be reconstructed.
        if gap:
            missing = gap * (len(payload) // 4) * SAMPLES_PER_WORD  # one full block per dropped frame
            gap_blocks += gap
            gap_samples += missing
            prefix = clock(index) if clock else "[ before INFO ]"
            print(f"{prefix} -- firmware dropped {gap} block(s): {missing} samples missing --", flush=True)
            if decoder:
                decoder[1].reset()
            index += missing
        for sample in words_to_samples(payload):
            if vcd:
                vcd.write(index, sample)
            if decoder:
                kind, dec = decoder
                if kind == "i2c":
                    evs = dec.feed(sample, index)
                    events += sum(1 for e in evs if e[0] == "start")
                    for line in format_i2c(evs, clock, first_byte):
                        show(line)
                else:
                    for txn in dec.feed(sample, index):
                        events += 1
                        show(format_spi(txn, clock))
            index += 1

    status = 0
    try:
        for chunk in chunks:
            if raw:
                raw.write(chunk)
            for ftype, seq, payload, gap in reader.feed(chunk):
                on_frame(ftype, seq, payload, gap)
            if stop():
                break
    except KeyboardInterrupt:
        pass
    except OSError as e:
        sys.exit(f"cannot read the stream: {e}")
    finally:
        if raw:
            raw.close()
        if vcd_fh:
            vcd_fh.close()
    if decoder and decoder[0] == "spi":
        for txn in decoder[1].flush(index):
            events += 1
            show(format_spi(txn, clock))

    info = reader.info
    what = "STARTs" if decoder and decoder[0] == "i2c" else "transactions"
    gap_note = f"; {gap_blocks} dropped-block gap(s), timeline advanced {gap_samples} samples" if gap_blocks else ""
    print(f"--- {reader.samples} samples in {reader.frames} frames; {reader.dropped} block(s) dropped by the firmware, "
          f"{reader.resyncs} resync(s){gap_note}"
          + (f"; {events} {what}" if decoder else ""))
    if info is None:
        print("no INFO frame seen: is the firmware running and the right port open?")
        status = 1
    return status


def _describe(info: dict) -> str:
    mode = "clock-strobed, one sample per bus-clock edge" if info["mode"] == MODE_CLOCKED else f"continuous at {info['sample_hz'] / 1e6:g} MS/s"
    return (f"# pio-sniffer: {mode}; GPIO {info['pin_base']}..{info['pin_base'] + info['pin_count'] - 1}; "
            f"{info['block_words'] * SAMPLES_PER_WORD} samples/block; ring {info['ring_blocks']} blocks; clk {info['clk_hz'] / 1e6:g} MHz")


if __name__ == "__main__":
    sys.exit(main())
