# pio-sniffer — PIO bus sniffer / protocol-reversing template (RP2040 / RP2350)

**Provenance: NOT from the SDK book.** Ground truth = the pico-sdk 2.3.1 headers and datasheet
behaviour, plus build verification on this machine (2026-12). Every claim below is marked
**verified** (built here) or **unverified** (not run on hardware). The book digests
(`hw-2-…-dma-…`, `hw-3-…-pio-…`) document the underlying APIs and their gotchas.

A dual-core capture skeleton: a PIO state machine samples 8 consecutive GPIOs, two DMA channels
ping-pong the samples into a ring of SRAM blocks, and core 0 streams them to a host PC over USB
CDC where `host/pio_sniff.py` decodes I2C/SPI traffic and can emit a VCD for PulseView. Tap the
bus you want to reverse-engineer onto GPIO 0–7 (a DualSense bench is the motivating use case:
UART0, SPI0 and I2C0 signals all live in that range), build, open the port, read transactions.

## Wiring

| Sample bit | GPIO | Default board function at that pin (for orientation) |
|---|---|---|
| 0 | GP0 | UART0 TX |
| 1 | GP1 | UART0 RX |
| 2 | GP2 | SPI0 SCK |
| 3 | GP3 | SPI0 MOSI (TX) |
| 4 | GP4 | SPI0 MISO (RX) / I2C0 SDA |
| 5 | GP5 | SPI0 CSn / I2C0 SCL |
| 6 | GP6 | — |
| 7 | GP7 | — |

The pads are configured as inputs with their existing pulls left alone; the bus under test must
drive them. Never connect a 5 V signal directly — the pads are not 5 V tolerant (book,
hardware_gpio section).

## Build

```bash
cmake -B build -G Ninja -DPICO_BOARD=pico          # or pico2
cmake --build build
# copy build/pio_sniffer.uf2 to the RPI-RP2 volume
```

Or through the skill's checker (same commands, plus sizes and picotool metadata):

```bash
python ../../scripts/pico_check.py build . --board pico  --build
python ../../scripts/pico_check.py image build/pio_sniffer.uf2
python ../../scripts/pico_check.py pio sniffer.pio     # re-verify the PIO programs
```

Knobs, settable as `-D` on the cmake command line (see `capture.h` for the exact meaning):

| Knob | Default | Notes |
|---|---|---|
| `CAPTURE_PIN_BASE` | 0 | first of 8 consecutive GPIOs |
| `CAPTURE_MODE` | 0 | 0 = continuous sampler, 1 = clock-strobed (bus-clock edge sampling) |
| `CAPTURE_SAMPLE_HZ` | 10 000 000 | continuous mode only; clkdiv = clk_sys / rate, 1…65536 |
| `CAPTURE_BLOCK_WORDS` | 256 | 1 KB per block, 1024 samples |
| `CAPTURE_POOL_BYTES` | 16384 | SRAM per DMA channel; power of two, ≤ 32768 |

## Firmware architecture (read `capture.c` before changing it)

- **Core 1** owns PIO + DMA. `sniffer.pio` holds two programs: `sniffer` (continuous, one
  instruction, rate set purely by the clock divider) and `sniffer_clkd` (one sample per bus-clock
  edge; its samples with the clock bit = 1 are the rising-edge ones — SPI modes 0/3 — and clock
  bit = 0 the falling-edge ones — modes 1/2). Four samples are packed per 32-bit FIFO word, oldest
  in bits 31:24, with the RX FIFO joined to depth 8.
- **DMA ping-pong with crossed CHAIN_TO** is the datasheet's sustained-throughput pattern
  (RP-008371-DS-3 §2.5.6.1): when a channel completes it immediately starts the other, and the
  DMA_IRQ_0 handler re-arms the channel that finished. `TRANS_COUNT` reloads automatically on
  every trigger (§2.5.1.2), so the handler only rewrites `WRITE_ADDR`.
- **Memory safety**: each channel writes only into its own naturally-aligned, ring-wrapped pool
  (`CTRL.RING_SIZE`); the hardware can never write outside it. The producer stops assigning when
  the ring holds capacity − 3 blocks, so even if the IRQ handler runs more than a block late and
  the chain re-fires a channel with a stale address, the stray block lands in that channel's next
  slot — a slot the consumer has already released. Data is dropped, never corrupted.
- **Core 0** is the only core that touches stdio (the USB CDC driver runs the TinyUSB task from
  whichever core writes). It waits for a CDC host (DTR asserted — a terminal or pyserial does),
  sends one INFO frame describing the capture, then forwards every block as a DATA frame.
- **Drops are visible**: every block carries an absolute sequence number; when the ring is full,
  blocks are discarded and the host sees the gap in the sequence.

## Wire format (little-endian)

```
frame  := header payload?                                  header: 16 bytes
header := u32 magic "PSNF" | u16 version (1) | u16 type | u32 seq | u16 words | u16 sample_bits
INFO   := type 1, payload 28 bytes: u32 mode, u32 sample_hz, u32 clk_hz, u32 pin_base,
          u32 pin_count, u32 block_words, u32 ring_blocks
DATA   := type 2, payload = `words` x u32, each 4 samples, oldest in bits 31:24
```

The CDC driver can cut a frame short on a stall or disconnect; the host re-syncs on the magic and
validates the header before trusting it.

## Host side

```bash
pip install pyserial        # serial input only; --from-file needs nothing
python host/pio_sniff.py COM5 --decode i2c --i2c SDA=0,SCL=1
python host/pio_sniff.py COM5 --decode spi --spi SCK=2,MOSI=3,MISO=4,CS=5 --spi-mode 0 --vcd cap.vcd
python host/pio_sniff.py COM5 --raw cap.bin     # save the stream, decode later:
python host/pio_sniff.py --from-file cap.bin --decode i2c --i2c SDA=0,SCL=1 --vcd cap.vcd
```

Pin roles are GPIO numbers (a number below `pin_base` is treated as a channel index). Open the
VCD in PulseView or GTKWave and run the sigrok I2C/SPI decoders on the channels. COM port numbers
are not stable across re-enumeration — see `references/host-setup-windows.md`.

Dropped blocks are honoured, not hidden: the host derives them from the jump in sequence numbers
between frames, advances the sample timeline by that many samples (VCD timestamps stay real),
resets the decoder (a transaction spanning the gap cannot be reconstructed), and prints a
`-- firmware dropped N block(s) --` line.

## Throughput, and why drops happen

- Full-speed USB CDC sustains roughly ≤ 1 MB/s in practice (**unverified** for this firmware).
  That is ~1 M samples/s in continuous mode. The ring (30 kept blocks × 1 KB) absorbs 30 ms at
  1 MB/s.
- Continuous capture at 10 MS/s produces 10 MB/s: 10× what USB can drain. The ring fills in ~3 ms
  and the rest is dropped until the host catches up. Use continuous mode for bursts, and lower
  `CAPTURE_SAMPLE_HZ` (≥ 4× the bus clock for clean edges) when you need uninterrupted decoding.
- Clock-strobed mode emits one sample per bus-clock edge, so a 400 kHz I2C bus costs ~800 k
  samples/s and drains in real time; SPI at several MHz also fits. Use `CAPTURE_MODE=1` for
  protocol reversing and mode 0 only when you need the waveform (timing) too.

## What was verified, and what was not

- **Verified (built, 2026-12)**: clean builds (0 warnings) for `pico` and `pico2`, continuous and
  clock-strobed modes, with pico-sdk 2.3.1 (the checkout's `pico_sdk_version.cmake` reports
  `2.3.1-develop`), xPack GCC 9.3.1, CMake 4.3.2, Ninja 1.13.2. Sizes: ~29.6/29.0 KB flash and
  39.5 KB RAM on RP2040; ~28.8/27.7 KB flash and 38.9 KB RAM on RP2350 (continuous/clocked). The
  generated headers assemble under pioasm for both `-v 0` and `-v 1`; both pools land 16 KB
  aligned (0x20004000) as the hardware ring requires; `picotool info -a` reports the program name,
  version, description, pin block 0–7 "SNIFF", SDK version and board. The host decoder passes its
  unit tests against synthesized I2C/SPI traffic (`host/test_pio_sniff.py`).
- **Unverified**: everything that needs hardware — actual capture, the DMA/IRQ behaviour under
  load, USB throughput, and `rp2350-riscv` builds (no RISC-V toolchain on this machine). Before
  relying on a rate or a drop behaviour, check it on your own board and record it here.

## Extension points

- Different pin counts: edit `in pins, N` in `sniffer.pio` and the packing constants in
  `capture.h`; the checker (`pico_check.py pio`) verifies both PIO versions and the instruction
  budget afterwards.
- Triggered burst capture (fill the ring, then drain) is deliberately not included; the drop
  policy lives in `capture_arm_channel()` and is the place to add one.
- Adding decoders (UART, PS/2, 1-Wire) is a small stateful class in `host/pio_sniff.py`, fed one
  sample at a time like `I2cDecoder`.

`pico_sdk_import.cmake` is a copy of the SDK 2.3.1 `external/pico_sdk_import.cmake` (BSD-3-Clause
header intact).
