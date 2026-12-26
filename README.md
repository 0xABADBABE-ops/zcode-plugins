# zcode-plugins

A plugin marketplace for ZCode. One plugin lives here right now: pico-sdk.

## What pico-sdk gives you

The Raspberry Pi Pico C/C++ SDK book (RP-009085-KB-4, 828 pages, SDK 2.x through 2.3.1), distilled into ten reference digests. A routing skill reads your task and points at the one digest you need, so you get exact API signatures plus the gotchas the book documents, including chip errata, without paging through 800 pages first.

Nine digests cover the SDK libraries: ADC and clocks, DMA with the RP2040-E13 and RP2350-E5 abort errata, PIO, I2C and IRQ rules, PWM, SPI, UART, USB via TinyUSB, Wi-Fi and Bluetooth on CYW43, bootrom and secure boot, the CMake build system, and release history through 2.3.1.

The tenth, host-setup-windows, covers what the book leaves out: getting a project onto hardware. Toolchain versions and layout, USB PID identification (including why 0x000A is the SDK CDC and not picoprobe), picotool on Windows, the bootrom WinUSB driver that picotool needs, and why COM port numbers cannot be trusted across re-enumeration. It comes from the SDK source tree and hands-on verification rather than the book, and it marks everything it could not verify instead of guessing.

A pico-sdk-engineer subagent rides along. It loads the skill, routes to a digest, states the target chip for every recommendation, and refuses to invent API details the digests do not back.

## Install

In ZCode: Plugin Marketplace, Add, Add Plugin Marketplace, then paste this repository URL:

    https://github.com/0xabadbabe-ops/zcode-plugins

Install pico-sdk from the market. After installation, pick it from the composer picker, or just ask a Pico question and it loads on its own.

## Provenance

The nine library digests come from the official SDK book. The host-setup digest comes from the SDK source and verified practice on Windows 10/11. If a digest does not state a fact, the skill says so rather than filling the gap. That rule is the reason this plugin exists.

## License and contact

CC-BY-4.0. Fix it, extend it, fork it; keep the attribution. PRs are welcome, especially for an RP2350 host-setup digest and Linux/macOS equivalents of the Windows one.

Author: 0xabadbabe jet'aime, jet@awhisper.org
