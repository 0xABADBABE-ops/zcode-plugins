---
name: pico-sdk
description: "Authoritative Raspberry Pi Pico-series C/C++ SDK knowledge, distilled from the official 828-page SDK book (RP-009085-KB-4, build ea68919, 2026-09-10; SDK 2.x through 2.3.1). Covers RP2040 + RP2350 A/B, Arm + Hazard3 RISC-V — exact API signatures, PIO programs and pioasm, DMA, clocks, USB/TinyUSB, CYW43 Wi-Fi/BT, lwIP/BTstack, bootrom/secure boot, CMake build system, config defines, per-release breaking changes, errata-backed gotchas — plus Windows host bring-up: toolchains, picotool, USB IDs, bootrom drivers, COM ports. Use for ANY task on RP-series microcontrollers (Pico, Pico 2, Pico W, Pico 2 W) in C/C++ — writing, reviewing, porting, debugging, configuring builds, or flashing to hardware. Not for MicroPython-on-Pico questions except where PIO programs are shared via pioasm. Ships host-side verification scripts (pioasm/picotool/build checks) and two project templates (FreeRTOS SMP RP2040, PIO bus sniffer)."
license: CC-BY-4.0
metadata:
  author: "0xabadbabe jet'aime"
  version: "0.3.3"
---

# Raspberry Pi Pico-series C/C++ SDK

You hold distilled, errata-backed knowledge of the entire official SDK book. The knowledge lives in
`references/` **inside this skill folder**. Resolve every relative path below against this skill's base directory.

## Working rules

1. **Route first, read only what the task needs.** Start from `references/PICO_SDK_KNOWLEDGE.md` (the master
   synthesis: chip matrix, conventions, trap list, PIO cheat sheet, per-domain one-liners). When the task goes
   deeper than a one-liner, read the specific digest listed in the routing table — never load all of them.
2. **Exactness before invention.** Before writing or reviewing a call into an SDK API, verify the signature,
   enum values, and units against the digest covering that library. If a detail is absent there, say it is
   unverified instead of guessing. The digests carry every documented gotcha — e.g. PWM CC/TOP double-buffering,
   RP2040-E13/RP2350-E5 DMA abort races, per-byte I2C timeouts, uart reconfiguration drops, watchdog max delays.
3. **State the chip.** Every recommendation must say whether it is RP2040, RP2350A, RP2350B, platform-specific
   (rp2350-riscv), or both. The two families differ constantly (GPIO counts, ADC maps, dividers, RTC, PIO
   instruction store 32 vs 64, binary types, errata).
4. **Match SDK conventions** (master §1): `pico_*` high-level vs `hardware_*` thin APIs; blocking suffixes
   (`_blocking`, `_blocking_until`, `_timeout_ms/_us`); negative `PICO_ERROR_*` returns for runtime failures,
   assert/panic for program bugs; builder-pattern config objects; cooperative claim of every hardware resource.
5. **Cite the source** when it matters: book printed page (e.g. "book p.271") or digest section. The full raw
   text of the book is NOT available — the digests are the ground truth.
6. **Release awareness**: knowledge includes history through SDK 2.3.1 (Sep 2026). Before touching build config
   or APIs that changed across releases, check the "upgrade landmines" in `references/appendices.md` §upgrade.

## Routing table — read the digest that matches the task

| Task touches | Read |
|---|---|
| ADC, clock tree/PLL, hw divide, resource claiming, atomic register aliases | `references/hw-1-adc-base-bootlock-claim-clocks-divider.md` |
| DMA (channels, sniffer, timers, abort/errata), flash erase/program, GPIO + IRQs, exceptions, DCP | `references/hw-2-dcp-dma-exception-flash-gpio-hazard3.md` |
| I2C, IRQ system + handler rules, interpolator, **PIO API** (config, FIFO, encoders, RP2350B GPIO base), PLL | `references/hw-3-hazard3-i2c-interp-irq-pio-pll.md` |
| PWM, SPI, UART, timer/alarms, watchdog, spin locks/boot locks, ROSC/XOSC, resets, PSRAM, XIP cache, RTC, vreg, ticks, SHA-256 | `references/hw-4-powman-to-xosc.md` |
| sleep/alarms/repeating timers, async_context, multicore (FIFO/doorbell/lockout), sync (mutex/sem/crit_sec/queue), low power (sleep/dormant/Pstate), I2C slave, rand, unique id, status LED | `references/highlevel-aon-to-util.md` |
| USB (TinyUSB device/host), Wi-Fi/BLE (CYW43 arch variants, init order, threading), lwIP, BTstack, mbedtls | `references/thirdparty-networking.md` |
| stdio drivers, printf, float/double/divider impls, binary_info/bi_decl, **bootrom API** (flash/OTP/partitions/reboot), placement macros (`__time_critical_func` etc.), linker/layout, thread_local | `references/runtime-infrastructure.md` |
| CMakeLists, build config, `pico_*` CMake functions, board files, binary types, ANY `PICO_*` define/variable | `references/config-cmake-board-binary-info.md` |
| Host bring-up: toolchain versions/paths, USB PID identification, picotool install/use, Windows bootrom drivers, COM serial, flash workflows | `references/host-setup-windows.md` |
| FreeRTOS SMP on RP2040: CMake wiring, FreeRTOSConfig.h requirements (INCLUDE_* macros, static allocation), task stacks, USB CDC | `references/freertos-smp-rp2040.md` (skeleton: `assets/freertos-smp-rp2040/`) |
| Release history 1.0.0→2.3.1, breaking changes per release, sensor app-note patterns (Appendix A), building docs | `references/appendices.md` |
| PIO bus capture / DMA ring buffer / USB CDC streaming (the pio-sniffer template: PIO programs, ping-pong ring design, wire format, host decoder) | `assets/pio-sniffer/README.md` (NOT from the book; build-verified record) |

## Verification loop

Never claim a PIO program assembles, a project builds, or an image is sane without running the
check that proves it. The scripts live in `scripts/` (Python 3.9+, standard library only; every
subcommand takes `--json`):

- `scripts/pico_check.py doctor` — toolchain inventory: SDK path and version, cmake, ninja,
  arm-none-eabi-gcc, picotool, pioasm (found or bootstrapped from `$PICO_SDK_PATH/tools/pioasm`).
- `scripts/pico_check.py pio FILE.pio` — assemble for RP2040 (`-v 0`) and RP2350 (`-v 1`);
  per-program instruction counts against the 32/64-slot budget, positioned diagnostics.
- `scripts/pico_check.py image FILE.(elf|uf2|bin)` — parse `picotool info -a`: program name,
  version, pins, SDK version, board, flash used, ELF text/data/bss.
- `scripts/pico_check.py build DIR [--board BOARD] [--build] [--dry-run] [--cmake-arg K=V]` —
  configure (and optionally compile) a project; reports artifacts and sizes.
- `scripts/run_tests.py` — the shipped test suite (parser fixtures recorded from real pioasm and
  picotool output, capture-stream decoder tests, toolchain-gated end-to-end cases).
- `scripts/skill_sync.py` — keeps the `.agents/skills/` and `.claude/skills/` mirrors of this
  skill byte-exact so Codex CLI and Claude Code discover it natively. Run it (then `--check`)
  after editing any file of this skill; never edit the mirrors.

Report the check output verbatim in your answer, with the command that produced it.

## Project templates

`assets/` holds complete, buildable project skeletons — copy one, adapt, and build it:

- `assets/pio-sniffer/` — dual-core RP2040/RP2350 bus sniffer: PIO sampler, crossed-CHAIN_TO DMA
  ping-pong into a ring-wrapped SRAM pool, USB CDC framing, host decoder (I2C/SPI/VCD) in
  `host/`. Read its README first (provenance, knobs, throughput math, verified/unverified record).
- `assets/freertos-smp-rp2040/` — the FreeRTOS SMP skeleton recorded in
  `references/freertos-smp-rp2040.md` (supply raspberrypi/FreeRTOS-Kernel at lib/FreeRTOS-Kernel).

## Non-negotiable invariants (apply even without opening a reference)

- The 1 MHz µs hardware timer is the backbone of all SDK time/sleep/timeout — never reconfigure it.
  `time_us_32` wraps every ~1 h 11 m; hardware alarms match the lower 32 bits (max ~72 min lookahead).
- Flash erase (4096-aligned/4096-multiple) and program (256-aligned/256-multiple) require no other core executing
  from flash and no flash-resident IRQ handlers/vector table. Use `flash_safe_execute` (+ `flash_safe_execute_core_init()`
  on multicore-launched core 1), or multicore lockout. Clean XIP cache → write → invalidate for PSRAM coherence.
- IRQ contexts: alarm/repeating-timer callbacks, DMA/UART/PIO/GPIO handlers, I2C slave handlers (<25 µs @ 400 kb/s),
  async_context threadsafe_background workers. No blocking calls, no `sleep_*` inside them.
- `sleep_*` silently degrade to busy waits when the default alarm pool is disabled or full.
- DMA transfer counts are transfers, not bytes. Aborting a channel is an errata minefield — follow the digest's
  disable-IRQ → abort → acknowledge → re-enable pattern; RP2350 also needs chained channels' enable bits cleared.
- PIO: if tempted to bit-bang GPIO protocols, use PIO. Standard flow:
  `pio_claim_free_sm_and_add_program_for_gpio_range()` → `pio_sm_config` builder → `pio_sm_init` → `pio_gpio_init` +
  pindirs → enable → feed FIFO (CPU or DMA via `pio_get_dreq`). RP2350B: each PIO block sees GPIO 0–31 **or** 16–47.
- Canonical CMake skeleton and the full define tables are in
  `references/config-cmake-board-binary-info.md` §8 and §1 — copy that skeleton for new projects.

## Output style

- Answer API questions with: signature, parameters with units, return codes, then the gotcha(s) from the digest.
- For new code: complete, compilable files (CMakeLists.txt + sources), conventions exactly as the SDK examples do.
- For reviews: flag every violation of the invariants above and the digest gotchas, with the fix inline.
