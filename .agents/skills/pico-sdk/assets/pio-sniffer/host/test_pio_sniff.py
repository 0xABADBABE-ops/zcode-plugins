"""Unit tests for host/pio_sniff.py - framing, resync, gap accounting, and the I2C/SPI decoders.
Runs with the standard library only; no hardware or pyserial needed."""
import io
import os
import struct
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pio_sniff as sn  # noqa: E402


def make_info(mode=sn.MODE_CONTINUOUS, sample_hz=10_000_000):
    return sn.build_frame(sn.TYPE_INFO, 0, sn.INFO.pack(mode, sample_hz, 125_000_000, 0, 8, 256, 30))


def data_frame(seq, samples):
    """Pack 8-bit samples into a protocol-conformant DATA frame: four per word, oldest in bits
    31:24, zero-padded to the full block size the INFO frame advertises (256 words)."""
    samples = list(samples) + [0] * ((-len(samples)) % sn.SAMPLES_PER_WORD)
    words = b"".join(struct.pack("<I", (samples[i] << 24) | (samples[i + 1] << 16) | (samples[i + 2] << 8) | samples[i + 3])
                      for i in range(0, len(samples), sn.SAMPLES_PER_WORD))
    words += b"\x00" * (256 * 4 - len(words))
    return sn.build_frame(sn.TYPE_DATA, seq, words)


def i2c_bytes(addr, data, half=4, addr_ack=0, data_acks=None):
    """I2C write on SDA=bit0, SCL=bit1: START, addr+W, ACK, data bytes, STOP. Each byte is followed
    by its own ACK bit (1 = NACK)."""
    acks = [addr_ack] + (data_acks if data_acks is not None else [0] * len(data))
    s = []
    def lv(sda, scl, n):
        s.extend([sda | (scl << 1)] * n)
    lv(1, 1, 8)
    lv(0, 1, half)
    lv(0, 0, half)
    def byte(b, ack):
        for k in range(7, -1, -1):
            bit = (b >> k) & 1
            lv(bit, 0, half)
            lv(bit, 1, half)
            lv(bit, 0, half)
        lv(ack, 0, half)
        lv(ack, 1, half)
        lv(ack, 0, half)
    byte(addr << 1, acks[0])
    for d, a in zip(data, acks[1:]):
        byte(d, a)
    lv(0, 0, half)
    lv(0, 1, half)
    lv(1, 1, 8)
    return s


def spi_bytes(mosi, miso, mode=0, cs_active=0, half=4):
    """SPI on SCK=bit2, MOSI=bit3, MISO=bit4, CS=bit5.
    CPHA=0 (modes 0/2): data changes on the falling edge, is sampled on the rising edge.
    CPHA=1 (modes 1/3): data changes on the rising edge, is sampled on the falling edge."""
    s = []
    def lv(sck, mo, mi, cs, n):
        s.extend([(sck << 2) | (mo << 3) | (mi << 4) | (cs << 5)] * n)
    idle_sck = 0 if mode in (0, 1) else 1
    cpha1 = mode in (1, 3)
    lv(idle_sck, 0, 0, 1, 6)
    lv(idle_sck, 0, 0, 0, half)
    for k in range(7, -1, -1):
        bit_mo, bit_mi = (mosi >> k) & 1, (miso >> k) & 1
        if cpha1:
            lv(0, 0, 0, 0, half)                    # clock low, previous data
            lv(1, bit_mo, bit_mi, 0, half)         # rising edge carries the new data
            lv(0, bit_mo, bit_mi, 0, half)         # falling edge = sample point
        else:
            lv(idle_sck, bit_mo, bit_mi, 0, half)  # change while the clock idles
            lv(1 - idle_sck, bit_mo, bit_mi, 0, half)  # sample on the active edge
    lv(idle_sck, 0, 0, 0, half)
    lv(idle_sck, 0, 0, 1, 6)
    return s


class FrameReaderTests(unittest.TestCase):
    def test_info_then_data(self):
        r = sn.FrameReader()
        frames = r.feed(make_info() + data_frame(0, [1, 2, 3, 4]) + data_frame(1, [5] * 8))
        self.assertEqual([f[0] for f in frames], [sn.TYPE_INFO, sn.TYPE_DATA, sn.TYPE_DATA])
        self.assertEqual(r.info["block_words"], 256)
        self.assertEqual(r.samples, 2 * 256 * 4)  # every frame carries a full block
        self.assertEqual(r.dropped, 0)

    def test_garbage_before_magic_resyncs(self):
        r = sn.FrameReader()
        frames = r.feed(b"\x00garbage!!" + make_info())
        self.assertEqual([f[0] for f in frames], [sn.TYPE_INFO])
        self.assertGreaterEqual(r.resyncs, 1)

    def test_corrupt_header_resyncs(self):
        # magic + wrong version + garbage: not a frame. The reader skips one byte and finds the
        # real INFO frame that follows.
        r = sn.FrameReader()
        bad = sn.HEADER.pack(int.from_bytes(sn.MAGIC, "little"), 99, sn.TYPE_INFO, 0, 0, 8) + b"junk"
        frames = r.feed(bad + make_info())
        self.assertEqual([f[0] for f in frames], [sn.TYPE_INFO])
        self.assertGreaterEqual(r.resyncs, 1)

    def test_magic_bytes_inside_payload_are_just_data(self):
        payload = sn.MAGIC + b"\x00" * (256 * 4 - 4)  # a valid block whose first word is the magic
        r = sn.FrameReader()
        frames = r.feed(make_info() + sn.build_frame(sn.TYPE_DATA, 0, payload))
        self.assertEqual([f[0] for f in frames], [sn.TYPE_INFO, sn.TYPE_DATA])
        self.assertEqual(r.resyncs, 0)
        self.assertEqual(frames[1][2], payload)

    def test_truncated_frame_waits_for_more_bytes(self):
        r = sn.FrameReader()
        blob = data_frame(0, [1] * 16)
        frames = r.feed(blob[:20])
        self.assertEqual(frames, [])
        frames = r.feed(blob[20:])
        self.assertEqual([f[0] for f in frames], [sn.TYPE_DATA])

    def test_sequence_gap_counts_dropped_blocks(self):
        r = sn.FrameReader()
        r.feed(make_info())
        r.feed(data_frame(0, [0] * 4))
        r.feed(data_frame(7, [0] * 4))
        self.assertEqual(r.dropped, 6)

    def test_new_info_frame_resets_sequence(self):
        r = sn.FrameReader()
        r.feed(make_info())
        r.feed(data_frame(0, [0] * 4))
        r.feed(make_info())
        r.feed(data_frame(0, [0] * 4))
        self.assertEqual(r.dropped, 0)

    def test_wrong_word_count_rejected(self):
        r = sn.FrameReader()
        r.feed(make_info())
        header = sn.HEADER.pack(int.from_bytes(sn.MAGIC, "little"), 1, sn.TYPE_DATA, 0, 7, 8)  # 7 != 256 words
        frames = r.feed(header + b"\x00" * 28)
        self.assertEqual(frames, [])
        self.assertGreaterEqual(r.resyncs, 1)

    def test_per_frame_gap_field(self):
        # gap is carried with each frame: 0 for INFO, 0 for the first DATA, then the missing blocks
        r = sn.FrameReader()
        frames = r.feed(make_info() + data_frame(0, [0] * 4) + data_frame(7, [0] * 4))
        self.assertEqual([f[3] for f in frames], [0, 0, 6])
        self.assertEqual(r.dropped, 6)
        r.feed(make_info())  # a new connection restarts the sequence
        frames = r.feed(data_frame(0, [0] * 4))
        self.assertEqual(frames[0][3], 0)

    def test_gap_field_wraps_at_32_bits(self):
        r = sn.FrameReader()
        r.feed(make_info())
        r.feed(data_frame(0xFFFFFFFF, [0] * 4))
        frames = r.feed(data_frame(0, [0] * 4))
        self.assertEqual(frames[0][3], 0)  # wrap is contiguous, not a gap
        self.assertEqual(r.dropped, 0)

    def test_gap_spanning_the_wrap_counts_correctly(self):
        r = sn.FrameReader()
        r.feed(make_info())
        r.feed(data_frame(0xFFFFFFFD, [0] * 4))
        frames = r.feed(data_frame(2, [0] * 4))
        self.assertEqual(frames[0][3], 4)
        self.assertEqual(r.dropped, 4)

    def test_duplicate_sequence_is_an_anomaly_not_a_gap(self):
        r = sn.FrameReader()
        r.feed(make_info())
        r.feed(data_frame(0, [0] * 4))
        frames = r.feed(data_frame(0, [0] * 4))  # duplicate
        self.assertEqual(frames[0][3], 0)
        self.assertEqual(r.dropped, 0)
        self.assertGreaterEqual(r.resyncs, 1)

    def test_out_of_order_sequence_is_an_anomaly_not_a_gap(self):
        r = sn.FrameReader()
        r.feed(make_info())
        r.feed(data_frame(7, [0] * 4))
        frames = r.feed(data_frame(3, [0] * 4))
        self.assertEqual(frames[0][3], 0)
        self.assertEqual(r.dropped, 0)
        self.assertGreaterEqual(r.resyncs, 1)


class UnpackingTests(unittest.TestCase):
    def test_word_to_samples_oldest_first(self):
        self.assertEqual(list(sn.words_to_samples(struct.pack("<I", 0xDEADBEEF))),
                         [0xDE, 0xAD, 0xBE, 0xEF])

    def test_roundtrip(self):
        samples = [i & 0xFF for i in range(100)]
        r = sn.FrameReader()
        frames = r.feed(make_info() + data_frame(0, samples))
        data = [f for f in frames if f[0] == sn.TYPE_DATA]
        out = [s for _, _, p, _ in data for s in sn.words_to_samples(p)]
        self.assertEqual(len(out), 1024)  # one padded block
        self.assertEqual(out[: len(samples)], samples)
        self.assertTrue(all(x == 0 for x in out[len(samples):]))


def i2c_repeated_start(half=4):
    """START, addr 0x20 W + ACK, data 0x01 + ACK, repeated START, addr 0x30 W + ACK, data 0x02 + ACK, STOP."""
    s = []
    def lv(sda, scl, n):
        s.extend([sda | (scl << 1)] * n)
    def byte(b, ack):
        for k in range(7, -1, -1):
            bit = (b >> k) & 1
            lv(bit, 0, half)
            lv(bit, 1, half)
            lv(bit, 0, half)
        lv(ack, 0, half)
        lv(ack, 1, half)
        lv(ack, 0, half)
    def start():
        lv(0, 1, half)  # SDA falls while SCL high
        lv(0, 0, half)
    lv(1, 1, 8)
    start()
    byte(0x20 << 1, 0)
    byte(0x01, 0)
    # repeated START: SDA rises while SCL is low, then falls while SCL is high
    lv(1, 0, half)
    lv(1, 1, half)
    lv(0, 1, half)
    lv(0, 0, half)
    byte(0x30 << 1, 0)
    byte(0x02, 0)
    lv(0, 0, half)
    lv(0, 1, half)
    lv(1, 1, 8)
    return s


class I2cDecoderTests(unittest.TestCase):
    def feed(self, samples):
        dec = sn.I2cDecoder(sda=0, scl=1)
        events = []
        for i, s in enumerate(samples):
            events += dec.feed(s, i)
        return events

    def test_full_transaction(self):
        evs = self.feed(i2c_bytes(0x68, [0x12, 0x34]))
        kinds = [(k, v) for k, _, v in evs]
        self.assertEqual(kinds, [("start", 0), ("byte", 0xD0), ("ack", 0), ("byte", 0x12), ("ack", 0),
                                 ("byte", 0x34), ("ack", 0), ("stop", 0)])

    def test_nack(self):
        evs = self.feed(i2c_bytes(0x50, [], addr_ack=1))
        self.assertIn(("ack", 1), [(k, v) for k, _, v in evs])

    def test_repeated_start_resets_address_flag(self):
        evs = self.feed(i2c_repeated_start())
        starts = [k for k, _, _ in evs if k == "start"]
        self.assertEqual(len(starts), 2)
        bytes_seen = [v for k, _, v in evs if k == "byte"]
        self.assertEqual(bytes_seen, [0x40, 0x01, 0x60, 0x02])


class SpiDecoderTests(unittest.TestCase):
    def feed_spi(self, samples, mode=0, strobed=False):
        dec = sn.SpiDecoder(sck=2, mosi=3, miso=4, cs=5, mode=mode, cs_active=0, strobed=strobed)
        out = []
        for i, s in enumerate(samples):
            out += dec.feed(s, i)
        out += dec.flush(len(samples))
        return out

    def test_mode0_transaction(self):
        txns = self.feed_spi(spi_bytes(0xA5, 0x3C))
        self.assertEqual(len(txns), 1)
        _start, _end, mo, mi, partial = txns[0]
        self.assertEqual(mo, bytes([0xA5]))
        self.assertEqual(mi, bytes([0x3C]))
        self.assertEqual(partial, 0)

    def test_modes_1_and_3_sample_on_the_other_edge(self):
        for mode in (1, 2, 3):
            txns = self.feed_spi(spi_bytes(0xA5, 0x3C, mode=mode), mode=mode)
            self.assertEqual(len(txns), 1, f"mode {mode}")
            _s, _e, mo, _mi, _p = txns[0]
            self.assertEqual(mo, bytes([0xA5]), f"mode {mode}")

    def test_cs_framing_and_idle_between_transfers(self):
        samples = spi_bytes(0x11, 0x22) + spi_bytes(0x33, 0x44)
        txns = self.feed_spi(samples)
        self.assertEqual(len(txns), 2)
        self.assertEqual(txns[0][2], bytes([0x11]))
        self.assertEqual(txns[1][2], bytes([0x33]))

    def test_strobed_sampling_takes_the_edge_level(self):
        # one strobed sample per edge already; SCK bit alternates 1/0, CS active throughout
        bits = [0xA5]  # mosi bit sequence MSB first
        samples = []
        for b in bits:
            for k in range(7, -1, -1):
                samples.append((1 << 2) | (((b >> k) & 1) << 3) | (1 << 4) | (0 << 5))  # SCK=1 samples only
        txns = self.feed_spi(samples, mode=0, strobed=True)
        self.assertEqual(len(txns), 1)
        self.assertEqual(txns[0][2], bytes([0xA5]))


class VcdTests(unittest.TestCase):
    def test_header_and_changes(self):
        out = io.StringIO()
        v = sn.VcdWriter(out, count=2, first_gpio=0, ns_per_sample=100.0)
        v.write(0, 0b01)
        v.write(1, 0b01)
        v.write(2, 0b11)
        text = out.getvalue()
        self.assertIn("$timescale 1ns $end", text)
        self.assertIn("$var wire 1 ch0 GPIO0 $end", text)
        self.assertIn("#200", text)
        self.assertIn("1!1", text)

    def test_gap_advances_timestamps(self):
        # Same I2C transaction on each side of a 2-block sequence gap: the VCD must jump 2*1024
        # samples (204800 ns at 10 MS/s) and the decoder must not bridge the gap.
        out = io.StringIO()
        v = sn.VcdWriter(out, count=2, first_gpio=0, ns_per_sample=100.0)
        v.write(0, 0b01)
        v.write(1024, 0b10)   # last change before the gap
        v.write(1024 + 2048, 0b01)  # first change after the gap
        self.assertIn("#307200", out.getvalue())


class GapCliTests(unittest.TestCase):
    def test_dropped_blocks_gap_is_marked_and_timeline_advances(self):
        import contextlib, tempfile
        # block 0 ends mid-transaction (the decoder is waiting for an ACK bit); blocks 1-2 were
        # dropped by the firmware; block 3 holds a complete transaction. A decoder that bridged the
        # gap would read block 3's first edge as the missing ACK (a spurious NACK); the reset
        # decoder must decode block 3 cleanly.
        cut = i2c_bytes(0x68, [0x12])[:244]  # after the data byte, before its ACK
        stream = make_info() + data_frame(0, cut) + data_frame(3, i2c_bytes(0x30, [0x02]))
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            f.write(stream)
            path = f.name
        try:
            with contextlib.redirect_stdout(io.StringIO()) as cap:
                code = sn.main(["--from-file", path, "--decode", "i2c", "--i2c", "SDA=0,SCL=1"])
            text = cap.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("dropped 2 block(s): 2048 samples missing", text)
            self.assertIn("dropped-block gap(s), timeline advanced 2048 samples", text)
            self.assertIn("ADDR 0x30 W", text)   # block 3 decodes cleanly after the reset
            self.assertNotIn("NACK", text)       # the missing ACK was not read across the gap
        finally:
            os.unlink(path)


class ClockTests(unittest.TestCase):
    def test_continuous_seconds(self):
        c = sn.Clock({"mode": 0, "sample_hz": 10_000_000}, strobe_ns=100)
        self.assertIn("0.000000800", c(8))

    def test_strobed_nominal(self):
        c = sn.Clock({"mode": 1, "sample_hz": 0}, strobe_ns=100)
        self.assertIn("~", c(8))


class FormatTests(unittest.TestCase):
    def test_i2c_lines(self):
        events = [("start", 0, 0), ("byte", 12, 0xD0), ("ack", 24, 0), ("byte", 60, 0x12), ("ack", 72, 0), ("stop", 84, 0)]
        clock = sn.Clock({"mode": 0, "sample_hz": 1_000_000}, strobe_ns=100)
        lines = sn.format_i2c(events, clock, {})
        self.assertEqual(lines[0].split()[-2:], ["I2C", "START"])
        self.assertIn("ADDR 0x68 W", lines[1])
        self.assertIn("ACK", lines[2])
        self.assertIn("DATA 0x12", lines[3])
        self.assertIn("STOP", lines[5])

    def test_spi_line(self):
        clock = sn.Clock({"mode": 0, "sample_hz": 1_000_000}, strobe_ns=100)
        line = sn.format_spi((10, 20, b"\xa5", b"\x3c", 0), clock)
        self.assertIn("a5", line)
        self.assertIn("3c", line)


if __name__ == "__main__":
    unittest.main(verbosity=2)
