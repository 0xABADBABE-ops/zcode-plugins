# zcode-plugins

A ZCode plugin marketplace for **pico-sdk**: distilled, source-grounded Raspberry Pi Pico-series C/C++ SDK knowledge for RP2040 and RP2350, built so a missing API detail is reported as unverified instead of invented.

![Banner: ZCode plugin marketplace — pico-sdk. Raspberry Pi Pico-series C/C++ SDK knowledge for RP2040 and RP2350, SDK 2.x through 2.3.1, 9 book digests and 2 integration digests, CC-BY-4.0. Motto: route first, read one digest, state the chip.](assets/banner.svg)

[![License: CC-BY-4.0](https://img.shields.io/badge/license-CC--BY--4.0-8C631F?style=flat-square&labelColor=12181D)](LICENSE) [![Marketplace version: v0.3.1](https://img.shields.io/badge/marketplace-v0.3.1-1F7A5C?style=flat-square&labelColor=12181D)](marketplace.json) ![Targets: RP2040 + RP2350](https://img.shields.io/badge/targets-RP2040_%2B_RP2350-2B3A42?style=flat-square&labelColor=12181D) ![SDK coverage: 2.x through 2.3.1](https://img.shields.io/badge/SDK-2.x_through_2.3.1-2B3A42?style=flat-square&labelColor=12181D) ![ZCode plugin marketplace](https://img.shields.io/badge/ZCode-plugin_marketplace-2B3A42?style=flat-square&labelColor=12181D)

## What it contains

One plugin lives in this marketplace: **pico-sdk**, catalog version **0.3.1**, display name *Pico SDK Knowledge*.

- **Marketplace catalog** — [`marketplace.json`](marketplace.json). Lists `pico-sdk` 0.3.1 for ZCode: name, description, version and icon.
- **Plugin manifest** — [`pico-sdk/.zcode-plugin/plugin.json`](pico-sdk/.zcode-plugin/plugin.json). Declares the version, author, CC-BY-4.0 license, and the `skills` / `agents` directories.
- **Routing skill** — [`pico-sdk/skills/pico-sdk/SKILL.md`](pico-sdk/skills/pico-sdk/SKILL.md). Reads the task, routes it to the one digest it needs, and enforces the exactness, chip-naming and citation rules.
- **Reference library** — [`pico-sdk/skills/pico-sdk/references/`](pico-sdk/skills/pico-sdk/references/). Twelve Markdown files: one master synthesis, nine digests distilled from the official SDK book, and two integration digests.
- **Engineer subagent** — [`pico-sdk/agents/pico-sdk-engineer.md`](pico-sdk/agents/pico-sdk-engineer.md). `pico-sdk-engineer` loads the skill, works from the routed digest, and writes or reviews code.
- **Project template** — [`pico-sdk/templates/`](pico-sdk/templates/). An RP2040 FreeRTOS SMP skeleton: CMake, `FreeRTOSConfig.h`, `main.cpp` and `pico_sdk_import.cmake`.
- **Visual assets** — [`assets/`](assets/). Banner, social preview, architecture and routing diagrams; palette and regeneration notes are in [`assets/README.md`](assets/README.md).

There is no second plugin and no application code: the repository distributes the plugin, its reference library and its documentation.

## Supported targets and SDK coverage

| Dimension | Coverage |
|---|---|
| SDK versions | 2.x through 2.3.1 (September 2026). The book edition used is RP-009085-KB-4, build `ea68919-clean` (2026-09-10), 828 pages. |
| Chips | RP2040, RP2350A (QFN-60), RP2350B (QFN-80). |
| CPU / architecture | RP2040: dual Arm Cortex-M0+. RP2350: dual Arm Cortex-M33 or Hazard3 RISC-V (`PICO_PLATFORM=rp2350-riscv`). |
| Boards named by the skill | Pico, Pico 2, Pico W, Pico 2 W. |
| SDK areas | ADC, clocks and PLL, hardware divider, DMA, flash, XIP and PSRAM, GPIO, IRQ, interpolator, PIO, I2C (master and slave), SPI, UART, PWM, timer and alarms, watchdog, RTC, SHA-256, spin locks and sync primitives, multicore, `async_context`, low power, sleep, stdio and printf, float/double support, `binary_info`, bootrom, linker and placement macros; TinyUSB, Wi-Fi/BLE via CYW43, lwIP, BTstack, mbedTLS; CMake, board files and `PICO_*` configuration. |
| Release history | SDK 1.0.0 through 2.3.1: per-release changes and upgrade landmines. |
| Windows host bring-up | Windows 10/11 x64 only: toolchain versions and layout, USB VID/PID identification (including why `0x000A` is the SDK CDC identity and not picoprobe), picotool on Windows, the bootrom WinUSB driver that picotool needs, COM ports (numbers are not stable across re-enumeration) and flash flows. Sourced from the SDK 2.3.1 source tree plus hands-on verification, not from the book. |
| FreeRTOS | SMP integration on **RP2040 only**: CMake wiring, `FreeRTOSConfig.h` requirements, task stacks, USB CDC, and a recorded build/flash/run. Sourced from the `raspberrypi/FreeRTOS-Kernel` RP2040 SMP port plus hands-on verification. |
| Explicitly not covered | MicroPython on Pico (except where PIO programs are shared via pioasm); Linux and macOS host bring-up; FreeRTOS integration on RP2350; SDK releases after 2.3.1; the raw full text of the SDK book. |

Coverage describes what the digests cover; it is not a symbol-by-symbol completeness guarantee. Where the source material was incomplete or out of scope, the digests say so under their own name.

## Installation

1. In ZCode, open **Plugin Marketplace**.
2. Select **Add → Add Plugin Marketplace**.
3. Paste this repository URL:

   ```text
   https://github.com/0xABADBABE-ops/zcode-plugins
   ```

4. Install **pico-sdk** from the marketplace. The catalog entry is version 0.3.1 (display name *Pico SDK Knowledge*).
5. After installation, select the plugin from the composer picker, or just ask a Pico C/C++ question and it loads on its own.

This repository URL is the only installation path documented here.

## Usage examples

Ask in the ZCode composer. The prompts below are illustrative, not transcripts:

```text
Review this RP2040 PIO program and the pio_sm_config its setup uses.
Which DMA abort sequence does RP2350-E5 require? Show the pattern and name the digest it comes from.
Write a CMakeLists.txt for an RP2350A project that links PIO and I2C.
My .NET SerialPort receives nothing from the board's USB CDC port. What do I check first?
```

What happens next:

- **Route first.** The skill starts at `PICO_SDK_KNOWLEDGE.md` (the master synthesis), then reads the one digest that matches the task instead of loading the reference library.
- **Answer in SDK terms.** API answers give the signature, parameters with units, return codes, and then the gotchas the digest records, citing the book page or digest section when it matters.
- **State the chip.** Every recommendation names RP2040, RP2350A, RP2350B, a platform-specific target such as `rp2350-riscv`, or host.
- **Stop at the evidence.** If the digests do not contain a detail, the answer says it is unverified rather than filling the gap. The host and FreeRTOS digests keep their `verified` / `unverified` labels.

For end-to-end work, invoke the engineer subagent:

```text
Use pico-sdk-engineer to scaffold a FreeRTOS SMP project for RP2040.
```

- It loads the `pico-sdk` skill, reads the master synthesis, routes to the digest before writing code, and returns complete, compilable files (`CMakeLists.txt` plus sources) for build tasks.
- Reviews cite the violated gotcha and give the fix inline.
- It keeps the SDK's hard limits: PIO instead of bit-banged GPIO protocols, no blocking SDK calls from IRQ context, no flash erase or program without `flash_safe_execute` or multicore lockout, and no reconfiguration of the 1 MHz microsecond timer.
- It states the target chip for every recommendation and flags chip-specific behaviour.

Scope note: the skill targets C/C++ work on RP-series microcontrollers. MicroPython questions are out of scope except where PIO programs are shared through pioasm.

## Plugin architecture

![Architecture diagram: ZCode Marketplace lists the pico-sdk plugin, which bundles a routing skill and the pico-sdk-engineer subagent. The skill reads the master synthesis and then one reference digest: nine of the digests are distilled from the official SDK book, and two are integration digests for Windows host bring-up and FreeRTOS SMP on RP2040. The engineer subagent loads the skill, states the target chip and refuses to invent API details. Outputs: firmware development for RP2040 and RP2350, and Windows host bring-up.](assets/architecture.svg)

The flow, in text:

1. **ZCode Marketplace** lists the `pico-sdk` plugin from `marketplace.json`.
2. **pico-sdk plugin** (`plugin.json`) bundles one routing skill and one engineer subagent.
3. **Routing skill** (`SKILL.md`) reads `PICO_SDK_KNOWLEDGE.md` first, then routes to exactly one digest.
4. **Reference digests** (`references/`) supply the sourced detail: the master synthesis, nine digests distilled from the official book, and two integration digests whose provenance is not the book.
5. **pico-sdk-engineer** (`agents/pico-sdk-engineer.md`) is the end-to-end worker: it loads the skill, reads the routed digest, names the target chip and refuses to invent API details the digests do not back.

The two output classes are **firmware development** for RP2040 and RP2350, and **Windows host bring-up** (Windows 10/11 x64 only).

## Reference-library routing overview

Routing follows the table in [`SKILL.md`](pico-sdk/skills/pico-sdk/SKILL.md): start with the master synthesis, and when the task goes deeper, read the one digest that matches it. The diagram mirrors that table; the list below is its text equivalent and adds provenance.

![Task routing map: always first is PICO_SDK_KNOWLEDGE.md. Then one digest per task — CMake and build config to config-cmake-board-binary-info.md; ADC, clock tree, claiming and divider to hw-1; DMA, flash, GPIO, exceptions and DCP to hw-2; PIO, I2C, IRQ, interpolator and hardware PLL to hw-3; PWM, SPI, UART, timer, watchdog, PSRAM and XIP to hw-4; USB, Wi-Fi/BLE, lwIP, BTstack and mbedTLS to thirdparty-networking.md; stdio, printf, bootrom, linker, placement and binary_info to runtime-infrastructure.md; sleep, alarms, async_context, multicore, low power and sync to highlevel-aon-to-util.md; release history and upgrade landmines to appendices.md. Non-book integration digests: FreeRTOS SMP on RP2040 to freertos-smp-rp2040.md, and Windows host bring-up to host-setup-windows.md.](assets/routing.svg)

| Reference file | Read it for | Provenance |
|---|---|---|
| [`PICO_SDK_KNOWLEDGE.md`](pico-sdk/skills/pico-sdk/references/PICO_SDK_KNOWLEDGE.md) | Master synthesis: chip matrix, naming and error conventions, builder pattern, cross-cutting traps, PIO cheat sheet, per-domain one-liners, release landmines. Read first. | Book (synthesis of the whole book) |
| [`hw-1-adc-base-bootlock-claim-clocks-divider.md`](pico-sdk/skills/pico-sdk/references/hw-1-adc-base-bootlock-claim-clocks-divider.md) | ADC, clocks and PLL-based clock changes, clock divisor rules, hardware divider, base and atomic register helpers, resource claiming, boot lock stub. | Book, pp. 86–123 |
| [`hw-2-dcp-dma-exception-flash-gpio-hash3.md`](pico-sdk/skills/pico-sdk/references/hw-2-dcp-dma-exception-flash-gpio-hash3.md) | DCP, DMA (configs, sniffer, timers, abort errata), exceptions, flash, GPIO, Hazard3 note. | Book, pp. 124–190 |
| [`hw-3-hash3-i2c-interp-irq-pio-pll.md`](pico-sdk/skills/pico-sdk/references/hw-3-hash3-i2c-interp-irq-pio-pll.md) | Hazard3, I2C, interpolator, IRQ system and handler rules, PIO (exhaustive), hardware PLL API. | Book, pp. 191–280 |
| [`hw-4-powman-to-xosc.md`](pico-sdk/skills/pico-sdk/references/hw-4-powman-to-xosc.md) | Power management (powman timer tail), PSRAM, PWM, resets, RISC-V platform support, ROSC, RTC, SPI, SHA-256, spin locks, tick and timer, UART, watchdog, XIP cache, XOSC. | Book, pp. 280–368 |
| [`highlevel-aon-to-util.md`](pico-sdk/skills/pico-sdk/references/highlevel-aon-to-util.md) | AON timer, `async_context`, flash-safe helpers, I2C slave, low power, multicore, rand, status LED, stdlib, sync primitives, time and alarms, unique ID, utilities. | Book, pp. 369–480 |
| [`thirdparty-networking.md`](pico-sdk/skills/pico-sdk/references/thirdparty-networking.md) | TinyUSB device and host, mbedTLS, BTstack, lwIP, CYW43 driver, `cyw43_arch` variants, init order and threading. | Book, pp. 481–528 |
| [`runtime-infrastructure.md`](pico-sdk/skills/pico-sdk/references/runtime-infrastructure.md) | Base and error codes, `binary_info`, bootrom API, atomics, compiler and runtime glue, float/double, printf, stdio drivers, placement macros, linker scripts, `thread_local`. | Book, pp. 529–609 |
| [`config-cmake-board-binary-info.md`](pico-sdk/skills/pico-sdk/references/config-cmake-board-binary-info.md) | SDK configuration defines, CMake variables and functions, boards, binary types, canonical `CMakeLists.txt`. | Book, pp. 610–659 |
| [`appendices.md`](pico-sdk/skills/pico-sdk/references/appendices.md) | Binary-info usage in examples, board configuration, sensor app patterns (Appendix A), documentation build (Appendix B), release history and upgrade landmines 1.0.0→2.3.1 (Appendix C). | Book, pp. 660–827; the file notes where its source slice is incomplete |
| [`host-setup-windows.md`](pico-sdk/skills/pico-sdk/references/host-setup-windows.md) | Windows 10/11 host bring-up: toolchain versions and layout, USB VID/PID map, picotool, bootrom WinUSB driver, COM ports, flash flows, gotchas. | **Not the book.** SDK 2.3.1 source tree plus hands-on verification (2026-12); unverified items marked |
| [`freertos-smp-rp2040.md`](pico-sdk/skills/pico-sdk/references/freertos-smp-rp2040.md) | FreeRTOS SMP on RP2040: CMake wiring, `FreeRTOSConfig.h` requirements, task stacks, USB CDC, and the recorded build/flash/run. | **Not the book.** `raspberrypi/FreeRTOS-Kernel` RP2040 SMP port plus hands-on verification (2026-12); verified and unverified marked |

Several digest headers cite a `knowledge/slices/...` file as their extraction source. Those labels identify the slice used when the digest was built; the raw slices are not distributed in this repository.

## Included project templates

`pico-sdk/templates/` holds one reference skeleton: an **RP2040 FreeRTOS SMP** project used by the FreeRTOS integration digest. It is not a universal Pico template, and nothing in it is specific to RP2350.

| File | Purpose |
|---|---|
| [`CMakeLists.txt`](pico-sdk/templates/CMakeLists.txt) | Builds `firmware` against `pico_stdlib` and `FreeRTOS-Kernel-Heap4`; enables USB CDC stdio, disables UART stdio, calls `pico_add_extra_outputs()`. Contains a commented, optional Edge Impulse / LiteRT Micro import block that the default build does not use. |
| [`include/FreeRTOSConfig.h`](pico-sdk/templates/include/FreeRTOSConfig.h) | FreeRTOS configuration for the RP2040 SMP port: mandatory `INCLUDE_*` macros, dynamic allocation, `configNUMBER_OF_CORES 2`, Pico sync interop enabled, tickless idle off. |
| [`src/main.cpp`](pico-sdk/templates/src/main.cpp) | Two tasks pinned to core 0 and core 1 with `xTaskCreateAffinitySet`; mutex-guarded `printf` over USB CDC; blinks `PICO_DEFAULT_LED_PIN`. |
| [`pico_sdk_import.cmake`](pico-sdk/templates/pico_sdk_import.cmake) | Copy of SDK 2.3.1's `external/pico_sdk_import.cmake`; its BSD-3-Clause header (Copyright 2020 Raspberry Pi (Trading) Ltd.) is intact. |

**Dependency you supply:** the CMake file expects `raspberrypi/FreeRTOS-Kernel` at `lib/FreeRTOS-Kernel`. The kernel is not vendored here.

**What was verified, and where:** [`freertos-smp-rp2040.md`](pico-sdk/skills/pico-sdk/references/freertos-smp-rp2040.md) records a build, flash and run on a Raspberry Pi Pico (RP2040) with pico-sdk 2.3.1, FreeRTOS-Kernel main and xPack GCC 9.3.1 (2026-12): about 56 KB flash and 70 KB SRAM, flashed by copying `firmware.uf2` to the `RPI-RP2` volume, with two tasks pinned to the two cores. The commands recorded there are:

```bash
cmake -B build -G Ninja -DPICO_BOARD=pico
cmake --build build
```

That verification is a recorded session, not CI. The Windows host digest notes that official SDK 2.x guidance is GCC 10.3+ and that 9.3.1 should not be recommended for new work; use a current toolchain unless you are reproducing the recorded session.

## Provenance and accuracy rules

### What "distilled" means

The master synthesis and the nine library digests are digests of the official *Raspberry Pi Pico-series C/C++ SDK* book (RP-009085-KB-4, build `ea68919-clean`, 2026-09-10, 828 pages), which covers SDK 2.x through 2.3.1. They are not the book and not a full-text copy: signatures are normalized from PDF extraction, explanations are condensed to what an engineer needs, and each library digest header records its page range. The full raw book text is not in this repository.

Digest gaps stay visible. For example, `hw-2-dcp-dma-exception-flash-gpio-hash3.md` records that its extracted pages list no C API or macro names for `hardware_dcp` and points to `hardware/dcp.h`; `appendices.md` notes that its source slice starts at Appendix A and does not include chapters 9–10 in full.

### Three provenance classes

| Class | Files | Ground truth | How uncertainty is shown |
|---|---|---|---|
| Book digests | Master synthesis and nine library digests | Official SDK book, RP-009085-KB-4, SDK 2.x through 2.3.1 | Page ranges in each header; slice gaps and missing APIs are flagged inside the file |
| Windows host bring-up | `host-setup-windows.md` | SDK 2.3.1 source tree plus hands-on verification on Windows 10/11 x64 (2026-12) | Headed "NOT from the SDK book"; every non-book claim marked verified or unverified |
| FreeRTOS integration | `freertos-smp-rp2040.md` | `raspberrypi/FreeRTOS-Kernel` RP2040 SMP port (main) plus hands-on verification with pico-sdk 2.3.1 and xPack GCC 9.3.1 (2026-12) | Headed "NOT from the SDK book"; verified and unverified items marked; the book is used only for the integration surface |

### Rules the skill and subagent follow

1. **Route first.** Start from the master synthesis; read the one digest that matches the task; do not load the whole reference library.
2. **Exactness before invention.** Verify signature, enum values and units against the digest covering that library. If a detail is absent, say it is unverified instead of guessing.
3. **State the chip.** Every recommendation names RP2040, RP2350A, RP2350B, a platform-specific target, or host.
4. **Cite the source** when it matters: book page or digest section. Non-book material is never presented as book fact.
5. **Check release sensitivity.** Build configuration and APIs that changed between releases are checked against the upgrade landmines in `appendices.md`.

### Examples of items marked unverified

- `host-setup-windows.md`: the RP2350 bootrom PID `0x0006` and the historical SDK CDC PID `0x0005` are marked unverified; the current RP2040 SDK CDC identity `0x000A` is traced to `stdio_usb_descriptors.c`.
- `host-setup-windows.md`: xPack GCC 9.3.1 is recorded as compiling a full SDK 2.3.1 RP2040 C build, but RP2350, `pico_riscv_gcc` and C++-heavy projects are marked unverified on 9.x.
- `freertos-smp-rp2040.md`: the two-core build, flash and run is marked verified on a Raspberry Pi Pico (RP2040) only, with the SDK, kernel branch and toolchain named above.

### What is not validated here

There is no CI, test suite or build workflow in this repository. "Verified" means the hands-on session recorded in the relevant digest, with its board, SDK and toolchain named. Re-check an unverified item on your own hardware before relying on it.

## Contributing

PRs are welcome — especially an RP2350 host-setup digest and Linux/macOS equivalents of the Windows one. The original invitation stands: fix it, extend it, fork it; keep the attribution.

- **Say where the fact comes from.** A book page or digest section, an SDK source file, an upstream repository, or a hands-on check you ran. Mark verified claims and leave unverified ones marked.
- **Do not fill gaps by inference.** If the material does not state an API detail, record that it is unknown.
- **Distil, don't paste.** The reference library carries digests, not raw pages of the SDK book.
- **Keep routing in sync.** Adding or renaming a reference file means updating the routing table in `SKILL.md`, the README routing table and diagram, and any counts in `marketplace.json` and `plugin.json`.
- **Keep versions aligned.** `marketplace.json` and `pico-sdk/.zcode-plugin/plugin.json` both carry the plugin version; change both together.
- **For template or verification changes,** name the board, SDK version, toolchain and what you actually built, flashed or ran in the matching digest.
- **For visual changes,** follow [`assets/README.md`](assets/README.md) so palette, type and accessibility rules stay consistent.

## License and author

This repository is released under [CC-BY-4.0](LICENSE).

**Author:** 0xabadbabe jet'aime — jet@awhisper.org

Third-party material keeps its own terms:

- `pico-sdk/templates/pico_sdk_import.cmake` is a copy of the SDK 2.3.1 `external/pico_sdk_import.cmake` and retains its BSD-3-Clause header (Copyright 2020 Raspberry Pi (Trading) Ltd.).
- `pico-sdk/templates/include/FreeRTOSConfig.h` states in its header that it is based on `raspberrypi/pico-examples` and the FreeRTOS-Kernel RP2040 port.

The official *Raspberry Pi Pico-series C/C++ SDK* book is not redistributed here; the digests are summaries written for this repository. If you reuse or adapt this work, keep the author attribution and the license notice.

## Useful repository files

| File | Why open it |
|---|---|
| [`marketplace.json`](marketplace.json) | How ZCode discovers the plugin: name, description, version, icon. |
| [`pico-sdk/.zcode-plugin/plugin.json`](pico-sdk/.zcode-plugin/plugin.json) | Plugin manifest: version, author, license, `skills` and `agents` paths. |
| [`pico-sdk/skills/pico-sdk/SKILL.md`](pico-sdk/skills/pico-sdk/SKILL.md) | The routing skill: working rules, routing table, invariants, output style. |
| [`PICO_SDK_KNOWLEDGE.md`](pico-sdk/skills/pico-sdk/references/PICO_SDK_KNOWLEDGE.md) | Master synthesis — the first thing the skill reads. |
| [`pico-sdk/agents/pico-sdk-engineer.md`](pico-sdk/agents/pico-sdk-engineer.md) | The engineer subagent definition. |
| [`host-setup-windows.md`](pico-sdk/skills/pico-sdk/references/host-setup-windows.md) | Windows 10/11 host bring-up, with verified and unverified labels. |
| [`freertos-smp-rp2040.md`](pico-sdk/skills/pico-sdk/references/freertos-smp-rp2040.md) | FreeRTOS SMP integration on RP2040 and the template's verification record. |
| [`pico-sdk/templates/`](pico-sdk/templates/) | The RP2040 FreeRTOS template. |
| [`assets/README.md`](assets/README.md) | Palette, type, asset inventory and regeneration steps. |
| [`LICENSE`](LICENSE) | CC-BY-4.0 license text. |
