# Raspberry Pi Pico-series C/C++ SDK — Master Knowledge Base

Source: *Raspberry Pi Pico-series C/C++ SDK* (RP-009085-KB-4, build ea68919-clean, 2026-09-10), 828 pages.
Covers SDK 2.x (through 2.3.1, Sep 2026), RP2040 + RP2350 (A/B packages), Arm + RISC-V (Hazard3) platforms.
Detailed per-library digests live in `knowledge/digests/*.md` (indexed at bottom). This file is the
load-bearing synthesis: what to reach for, and the traps that bite.

---

## 1. Identity & mental model

- **Two families of libraries**: `pico_*` = high-level/runtime/services; `hardware_*` = thin register-level
  abstractions. Umbrella: `pico/stdlib.h` ↔ `pico_stdlib` library.
- **Everything is a CMake INTERFACE library** (sources + includes + defines + options + deps, collected
  transitively). All dependent sources are recompiled per-executable → per-binary compile-time config is free.
- **Convention**: `foo_bar` library → `#include "foo/bar.h"`; header not found unless the INTERFACE lib is
  linked (directly or transitively).
- **Naming**: prefix = library (`dma_`), then verb (`get_`/`set_`/`is_`). Blocking suffixes: none = non-blocking;
  `_blocking` (may block forever); `_blocking_until(absolute_time_t)`; `_timeout_ms` / `_timeout_us`.
- **Errors**: runtime-failure functions return bool or int; negative = `PICO_ERROR_*` code (`PICO_OK=0`,
  `GENERIC=-1`, `TIMEOUT=-2`, `NOT_PERMITTED=-4`, `INVALID_ARG=-5`, `BAD_ALIGNMENT=-11`, ... — bootrom uses the
  same codes, spelled `BOOTROM_ERROR_*`). Program bugs (double-claim, bad params) assert or panic instead of
  returning errors. Param asserts off by default; enable with `PARAM_ASSERTIONS_ENABLE_ALL=1` or per-module
  `PARAM_ASSERTIONS_ENABLED_<MODULE>`.
- **Builder pattern** for peripheral config (`dma_channel_config`, `pio_sm_config`, `pwm_config`, `interp_config`,
  `async_context_*_config`): mutate a local struct with static-inline setters, commit once. Compiler folds to a
  single register write; avoids repeated volatile RMW.
- **Claiming**: hardware resources (DMA channels, PIO SMs, PWM slices, spin locks, alarms) are cooperatively
  claimed; double-claim panics — that's a feature. One-call helpers: `pio_claim_free_sm_and_add_program[_for_gpio_range]`,
  `dma_claim_unused_channel`, `alarm_pool_create_with_unused_hardware_alarm`, `spin_lock_claim_unused`,
  `hardware_alarm_claim_unused`, `user_irq_claim_unused`, `hw_claim_unused_from_range`.

## 2. Chip matrix (memorize)

| | RP2040 | RP2350A (QFN-60) | RP2350B (QFN-80) |
|---|---|---|---|
| CPU | 2× Cortex-M0+ @ default 125 MHz | 2× M33 **or** Hazard3 RISC-V @ 150 MHz | same |
| SRAM | 264 KB (striped) | 520 KB | 520 KB |
| GPIO | 30 | 30 | **48** (PIO GPIO base 0 or 16 per block) |
| ADC inputs | GPIO 26–29 (+ temp ch4) | GPIO 26–29 (+ temp ch4) | **GPIO 40–47** (+ temp ch8) |
| PIO blocks × SMs | 2 × 4 (instr store 32) | 3 × 4 (instr store **64**) | 3 × 4 (64, GPIO-base aware) |
| PWM slices / outputs | 8 / 16 | 12 / 24 | 12 / 24 |
| DMA channels | 12 | 16 | 16 (counts: 28-bit + top-4-bit options) |
| Timers | 1× (64-bit µs + 4 alarms) | TIMER0 + TIMER1 (tick block) | same |
| Boot | bootrom + **boot2** (flash setup) | bootrom only (QMI), picobin blocks | same |
| Unique ID | NOR flash RUID (0xEE if no_flash) | OTP | OTP |
| Extras | HW divider (SIO, 8 cyc), RTC, bootrom float | DCP (double coproc), VFP, SHA-256, TRNG, PSRAM/QMI CS1, powman, doorbells, HSTX | + 8 more ADC, more HSTX |
| Clock divisor | 1.0 or 2.0–16.7M in 1/256 steps | 1.0–65536 in 1/65536 steps | same |
| Secure boot | no | yes (secp256k1 sig, AES w/ key shares) | same |

RISC-V note: `PICO_PLATFORM=rp2350-riscv` (or `PICO_DEFAULT_RP2350_PLATFORM`). C `/` `%` HW-divide is RP2040-only
(RP2350 = software). Float/double `pico` impls degrade gracefully (RISC-V: double `pico`==`compiler`, float only
add/sub/mul replaced). Exception priorities unsupported on RISC-V.

## 3. Build & config (canonical)

```cmake
cmake_minimum_required(VERSION 3.13)
include(pico_sdk_import.cmake)          # from SDK 'external'
project(app C CXX ASM)
set(CMAKE_C_STANDARD 11); set(CMAKE_CXX_STANDARD 17)
pico_sdk_init()
add_executable(app app.c)
pico_generate_pio_header(app ${CMAKE_CURRENT_LIST_DIR}/app.pio)   # if PIO
target_link_libraries(app pico_stdlib hardware_pio)               # pico_stdlib + extras you include
target_compile_definitions(app PRIVATE PICO_STACK_SIZE=4096)      # board headers use #ifndef → CMake wins
pico_set_program_name(app "app"); pico_set_program_version(app "1.0")
pico_enable_stdio_uart(app 1); pico_enable_stdio_usb(app 0)
pico_add_extra_outputs(app)               # .uf2/.hex/.bin/.dis/.map via picotool
```

- `PICO_BOARD=pico|pico2|...` → board header included by every SDK header (preprocessor-only, `#ifndef`-guarded,
  may set platform via `pico_board_cmake_set(PICO_PLATFORM, ...)`). Custom board: `PICO_BOARD_HEADER_DIRS` +
  `PICO_BOARD_CMAKE_DIRS`. Env-supplied BOARD/PLATFORM latch at first configure.
- Binary types: `default` (flash XIP) / `no_flash` (SRAM, reload each reboot) / `copy_to_ram` / `blocked_ram`
  (RP2040-only non-striped). `PICO_NO_FLASH`, `PICO_COPY_TO_RAM`, `PICO_USE_BLOCKED_RAM` are the global
  equivalents. Sign: `pico_sign_binary(T, key.pem)` → `<T>.otp.json` → `picotool otp load`. Encrypt:
  `pico_encrypt_binary(T, aes.bin, ivsalt.bin, EMBED)` (hardened ~5 s vs `MBEDTLS` ~0.5 s for 512 KB).
  Packaged SRAM: `pico_set_binary_type(T no_flash)` + `pico_package_uf2_output(T 0x10000000)`.
- Key defaults: `SYS_CLK_HZ` 125 M (RP2040) / 150 M (RP2350); `USB_CLK_HZ` 48 M fixed; `XOSC_HZ` 12 M;
  `PICO_STACK_SIZE`/`PICO_HEAP_SIZE` 0x800; `PICO_MAX_SHARED_IRQ_HANDLERS` 6 (w/ stdio_usb) else 4;
  default alarm pool = timer alarm 3, core 0, 16 timers; `PICO_DEFAULT_IRQ_PRIORITY` 0x80.
- Full define/variable tables: `digests/config-cmake-board-binary-info.md`.

## 4. Cross-cutting rules that bite

1. **The 1 MHz µs timer is sacred** — all SDK time/sleep/timeout sits on it; never reconfigure the timer.
   `time_us_32` wraps every 1 h 11 m; hardware alarms match lower 32 bits → max ~72 min lookahead.
2. **sleep_* vs busy_wait_***: sleeps (WFE, lower power) need the default alarm pool — disabled/full pool silently
   degrades to busy wait. Never sleep in IRQs.
3. **IRQ contexts**: alarm/repeating-timer callbacks, PIO IRQ handlers, gpio callbacks, i2c slave handlers
   (<25 µs @ 400 kb/s), async_context threadsafe_background workers, DMA/UART IRQ handlers. No blocking calls,
   no `sleep_` inside.
4. **IRQ numbers are per-core to enable**; handler tables are shared (single VTOR for both cores by default).
   `irq_set_priority` lower numeric = higher urgency (top 2 bits RP2040, top 4 bits RP2350) — but
   `irq_add_shared_handler`'s `order_priority` is inverted (higher = runs first). An enabled IRQ with no handler
   hits a breakpoint with the IRQ number in r0. Never enable the same shared IRQ number on both cores.
5. **Flash writes freeze XIP**: erase (4K-aligned/4K-multiple) / program (256-aligned/256-multiple) require no
   other core executing from flash and no flash-resident IRQs/VT. Use `flash_safe_execute(func, param, timeout)`
   (+ `flash_safe_execute_core_init()` on multicore-launched core1) or multicore lockout. Pattern:
   clean XIP cache → erase/program → invalidate (`xip_cache_clean_all()` → write → `xip_cache_invalidate_all()`).
6. **RP2350 errata to remember**: E2 (SIO spinlock aliasing → SW spinlocks / `PICO_USE_SW_SPIN_LOCKS`),
   E5 (DMA abort re-trigger → clear enable of channel + chain first), E10 (BTstack NVM 3-sectors-from-end),
   E11 (cache clean also invalidates), E13/E5 abort races on both chips' DMA.
7. **Atomic register aliases** (`hw_set_bits`/`hw_clear_alias`, `gpio_set_mask`, `pio sm irq` etc.) are native bus
   ops — safe cross-core without locks; use them instead of RMW on shared registers.
8. **Spin locks**: 0–13 SDK-reserved, 14–15 OS, 16–23 striped (shared, brief, IRQs-off, never nested),
   24–31 claimable. Never re-entrant; never hold one while acquiring another; `spin_lock_blocking` masks IRQs.

## 5. PIO (the crown jewel) — cheat sheet

- Model: each SM = OSR/ISR shift regs, X/Y scratch, 4×32 FIFO each way (join → 8×32), 16:8 fractional clkdiv
  (`f_SM = clk_sys / div`; small-integer fractional divs jitter), own DREQ, 8 IRQ flags per block (v0: only 0–3
  reach CPU IRQ lines; v1: all 8). Blocks: RP2040 2×4 SMs @ 32 instr; RP2350 3×4 @ **64** instr.
- Standard flow:
  ```c
  pio_claim_free_sm_and_add_program_for_gpio_range(&prog, &pio, &sm, &offset, pin, count, true);
  pio_sm_config c = prog_get_default_config(offset);     // pioasm-generated (wrap + sideset preset)
  sm_config_set_out_shift(&c, false /*MSB-first*/, true /*autopull*/, 32);
  sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);
  sm_config_set_clkdiv(&c, clock_get_hz(clk_sys) / target_hz);   // or _int_frac8
  pio_gpio_init(pio, pin); pio_sm_set_consecutive_pindirs(pio, sm, pin, 1, true);
  pio_sm_init(pio, sm, offset, &c);                      // disables SM, clears FIFOs, resets clkdiv
  pio_sm_set_enabled(pio, sm, true);
  pio_sm_put_blocking(pio, sm, word);                    // CPU feed; or DMA w/ pio_get_dreq(pio, sm, is_tx)
  pio_remove_program_and_unclaim_sm(&prog, pio, sm, offset);
  ```
- Pin groups: OUT (≤32), SET (≤5, immediate), side-set (≤5 bits stolen from delay field, per-instruction,
  fires even while stalled), IN (base only), JMP pin (independent). RP2350B: each PIO sees pins 0–31 or 16–47
  (`PICO_PIO_USE_GPIO_BASE`); mixing ranges → `PICO_ERROR_BAD_ALIGNMENT`.
- Key SM controls: `sm_config_set_in/out_shift(shift_right, auto, threshold)`; `mov STATUS` source
  (`.mov_status`) for FIFO-level feedback; `sm_config_set_out_special(sticky, has_enable_pin, idx)`.
- Lifecycle: `pio_sm_restart` clears shift counters/ISR/delay/IRQ-wait but **keeps PC/OSR/X/Y**;
  `pio_sm_clkdiv_restart` resets dividers; `pio_enable_sm_mask_in_sync` = synchronized start; disable ≠ stop clkdiv.
- Data-defined execution: `pio_sm_exec` (single instruction, can stall), OUT EXEC / MOV EXEC (instruction from
  datastream), OUT PC (jump), `pio_encode_*` builders (delay/sideset fields OR-able, share bits).
- FIFO variants (PIO v1): `.fifo txput|txget|putget` + `mov rxfifo[y|n], isr` / `mov osr, rxfifo[y|n]` — RX
  storage as SM↔CPU status/config registers (random access via RXF0_PUTGET0-3).
- Dynamic programs: build `pio_program_t{instructions,length,origin=-1}` + `pio_add_program`; must set wrap
  manually via `sm_config_set_wrap(&c, offset+wrap_target, offset+wrap)`.
- PIO↔CPU IRQ: `pio_interrupt_get/clear(pio, 0–7)` for SM flags; per-block IRQ lines select sources via
  `pio_set_irqn_source_enabled` (SM flags 0–3, per-SM tx_not_full / rx_not_empty). Multiplexed sources →
  shared handler that checks-and-clears each.
- "If you're tempted to bit-bang, use PIO instead."

## 6. Per-domain one-liners (details in digests)

- **ADC**: 12-bit SAR, 48 MHz clk_adc, 500 kS/s; V = raw × 3.3/4096; temp = 27 − (V−0.706)/0.001721 °C;
  FIFO 8-deep silently drops; `adc_set_clkdiv` period clamped ≥96 cycles; `adc_gpio_init` mandatory.
- **Clocks**: `clock_configure` picks achievable ≥ freq; RP2040 divisors can't do 1<x<2; changing clk_sys/peri
  → re-init UART/stdio; `set_sys_clock_khz(f, true)` or vcocalc.py for PLL params; resus protects clk_sys only.
- **PLLs**: `pll_init(pll, ref_div, vco, post_div1, post_div2)`, post1 ≥ post2; pll_usb fixed 48 MHz.
- **DMA**: counts = transfers not bytes; RP2350 counts 28-bit + self-trigger/endless encoders; abort =
  errata minefield (disable IRQ → abort → ack → re-enable; RP2350: clear enable incl. chain first);
  `dma_channel_cleanup()` before reuse; sniffer CRC16/32/XOR/checksum (channel bswap cancels sniffer byteswap);
  DMA timers pace unpaced transfers (rate = sys_clk × num/den); DREQ_FORCE=0x3f unpaced.
- **Flash**: sector 4096 / page 256 rules; FLASH_DEVINFO is runtime copy of OTP (CS sizes/GPIOs, D8h erase);
  `flash_do_cmd` full-duplex + same-length bufs, only at startup; CS1 (PSRAM/2nd flash) RP2350.
- **GPIO**: per-core IRQ state; level IRQs unlatched (disable→re-arm pattern); one default callback per core
  (raw handlers for per-pin); pulls both = bus-keep (RP2040); drive 2/4/8/12 mA; slew slow = EMI limiting.
- **I2C**: 7-bit addr raw (R/W auto); max FM+ 1 Mb/s (no HS); NACK → `PICO_ERROR_GENERIC`; timeout variants use
  **per-byte** sub-timeout (total/len); burst = no stop AND no restart.
- **SPI**: PL022; `spi_init` returns actual baud; 4–16 data bits, MSB-first only; 16-bit variants need 16-bit
  format; blocking = no timeout; SD cards want 0xff repeated_tx during read.
- **UART**: PL011 ×2; init order: gpio_set_function → uart_init; default 8N1, FIFOs on;
  set_baudrate/format/fifo pause ~2 char periods and can drop RX (never from IRQ; flush with
  `uart_tx_wait_blocking`); disabling FIFOs drops TX FIFO contents.
- **PWM**: `f = clk_sys / (div × (wrap+1))`, halved phase-correct; div 1.0–256 (8:4); CC **and** TOP are
  double-buffered (latch at next wrap); GPIOs 16 apart share slice/channel; RP2350 has 2 wrap IRQ lines.
- **Timer**: 64-bit µs + 4 alarms; alarm callbacks install on the core that calls `set_callback` first;
  `hardware_alarm_set_target` returns true if missed; busy_wait runs through IRQ-disabled regions.
- **Watchdog**: max 8388 ms RP2040 (E1) / 16777 ms RP2350; `watchdog_reboot(0,0,ms)` = normal reboot;
  RP2040 `get_time_remaining` broken; UF2-drag reset clears the enable-marker.
- **Multicore**: `multicore_launch_core1[_with_stack|_raw]`; FIFO 8-deep RP2040 / 4-deep RP2350, reserved by
  SDK/RTOS → use `queue` for data; lockout victim init consumes FIFO IRQ; doorbells (RP2350) for IRQ signaling;
  printf always core-safe; malloc mutex-wrapped with pico_multicore.
- **sync**: mutex = long, cross-core, NOT for blocking-in-IRQ (try_ variants OK); recursive_mutex for nesting;
  critical_section = short + IRQ+cross-core safe, non-reentrant (nested → `init_with_lock_num`); sem capped at
  max_permits; queue = IRQ+multicore safe copies (try_ from IRQ); lock_core WFE/SEV wait/notify with FreeRTOS
  notify-wakes-one caveat.
- **time**: `alarm_callback_t` return: <0 = reschedule from prev fire, >0 = from now, 0 = stop; repeating timer:
  negative delay = start-to-start, positive = end-to-start; the `repeating_timer_t*` must outlive the timer;
  alarm IDs eventually reused.
- **async_context**: single logical thread + fixed core; when_pending (IRQ-flaggable) before at_time workers;
  threadsafe_background workers must be IRQ-safe; `execute_sync` not while holding lock; `wait_for_work_*`
  poll-loop only. This is the substrate of cyw43/status LED/BTstack integration.
- **USB**: TinyUSB device/host are separate targets, mutually exclusive on the USB HW; stdio_usb owns the device
  unless you link TinyUSB directly (then define `PICO_STDIO_USB_ENABLE_TINYUSB_INIT=0` etc.); magic baud 1200
  reboots to BOOTSEL (`PICO_ENABLE_USB_RESET_VIA_BAUD_RATE`); `rp2040_usb_device_enumeration_fix()` in bus-reset IRQ (RP2040).
- **WiFi/BT (Pico W/2W)**: arch variants — `pico_cyw43_arch_lwip_poll` (call `cyw43_arch_poll()`),
  `_lwip_threadsafe_background` (lwIP callbacks in low-pri IRQ), `_lwip_sys_freertos` (blocking sockets; link
  FreeRTOS yourself), `_none` (LED only). Init: `cyw43_arch_init[_with_country]` → enable_sta/ap → connect →
  deinit (same core). Country matters (default WORLDWIDE = slower). lwIP init-once; bracket lwIP calls with
  `cyw43_arch_lwip_begin/_end`. BTstack: link `pico_btstack_cyw43` + ble/classic; `btstack_config.h` required;
  ENABLE_CLASSIC/ENABLE_BLE set by the linked libs.
- **Bootrom**: `rom_func_lookup(ROM_TABLE_CODE('c','2'))`; low-level flash seq = connect_internal_flash →
  flash_exit_xip → erase/program → flush_cache; workarea APIs need ~3264 B; `rom_reboot` is async unless
  `REBOOT2_FLAG_NO_RETURN_ON_SUCCESS`; partitions/permissions via picobin; OTP access 2-byte ECC or 4-byte rows.
- **stdio**: drivers coexist and broadcast; `stdio_filter_driver` pins output; `stdio_deinit_all` covers only
  uart+semihosting; printf = Marco Paland (`pico_set_printf_implementation`; float support on by default).
- **Float/double**: impls `pico`(default)|`compiler`|`none` via `pico_set_{float,double}_implementation` or
  `PICO_DEFAULT_{FLOAT,DOUBLE}_IMPL`; RP2350 float variants `pico_vfp` (default, needs FPU enable) vs
  `pico_dcp` (no FP state in IRQ stacks — RTOS-friendly; only dcp gets `fdiv_fast`/`sqrtf_fast`);
  `PICO_FLOAT/DOUBLE_PROPAGATE_NANS` off by default; RP2040 uses bootrom float (`PICO_*_SUPPORT_ROM_V1=0` shrinks
  binary if B0-bootrom boards excluded).
- **Divider (RP2040)**: safe vs `_unsafe` variants (unsafe skips state save → never in IRQs); C `/` routed
  through pico_divider; result packing: quotient low 32, remainder high 32.
- **PSRAM (RP2350)**: only auto-detect paths verify presence; CS1 timing via QMI; `psram_or_malloc` macro;
  detect/reinit unsafe while other core runs XIP → `flash_safe_execute`.
- **Low power**: sleep (clocks gated, wake by enabled IRQ) / dormant (XOSC+ROSC off; wake AON-timer or
  `gpio_set_dormant_irq_enabled`) / Pstate (RP2350; program restarts; `__persistent_data` +
  `pico_set_persistent_data_loc`; consumes last 2 powman scratch regs). RP2040 dormant+AON needs external RTC
  clock (`low_power_set_external_clock_source`, GP20/22).
- **AON timer**: RTC-backed on RP2040 (calendar methods there avoid newlib size hit), powman on RP2350;
  past alarms fire on RP2350, not RP2040.
- **Exceptions** (`hardware_exception`): positive enum 2–15 only; per-core handlers; RISC-V cause numbers
  differ entirely; no priorities on RISC-V.
- **Interp**: 2 per core; blend (lane1 = BASE0..BASE1 lerp on 8 LSBs), clamp (INTERP1), cross_input/result,
  signed, add_raw, force_bits (bits 29:28); POP updates accumulators, PEEK doesn't; `interp_save/restore`.
- **SHA-256 (RP2350)**: hw: configure → start → 64-byte blocks → digest (bswap default on; DMA size 1/2/4);
  `pico_sha256_*` wraps with lock + optional DMA (non-blocking update: data must survive until next update).
- **binary_info**: `bi_decl` = kept always; `bi_decl_if_func_used` = stripped with enclosing function;
  exists for `picotool info` only.

## 7. Repo layout & toolchain facts

- `src/rp2040 | src/rp2350` (regs/structs), `src/rp2_common` (hardware_*/pico_*), `src/common`, `src/host`
  (host builds for unit tests). `PICO_PLATFORM`: rp2040 | rp2350 (→ `PICO_DEFAULT_RP2350_PLATFORM`=arm-s) |
  rp2350-arm-s | rp2350-riscv | host.
- Compilers: GCC arm-none-eabi (M0+: v6+, M33: v9+), LLVM/clang v14+, Pigweed LLVM; RISC-V:
  Pico SDK Tools or `gcc-riscv32-pico-elf` (Debian/PPA, `-mcpu=hazard3-rp2350`). SDK 2.3.0 auto-detects
  GCC vs clang. `PICO_CLIB` = newlib|picolibc|llvm_libc (auto). `PICO_HARD_FLOAT_ABI=1` = hard-float on RP2350 Arm.
- pioasm auto-built by SDK (`pico_generate_pio_header`); standalone: cmake `$PICO_SDK_PATH/tools/pioasm`.
  Output formats: c-sdk (default), python, hex.
- FreeRTOS: set `FREERTOS_KERNEL_PATH`, `FreeRTOS_Kernel_import.cmake`, your `FreeRTOSConfig.h`, link
  `FreeRTOS-Kernel-Heap4` etc. RP2350 needs repo submodules. lwIP full API = NO_SYS=0 under FreeRTOS.
- picotool is a build dependency (UF2, signing, hashing, info). `PICO_NO_PICOTOOL=1` drops it.

## 8. Digest index (detailed per-library knowledge)

| File | Covers |
|---|---|
| `digests/hw-1-adc-base-bootlock-claim-clocks-divider.md` | adc, base (io_rw/hw_set_bits), boot_lock (stub; real API under hardware_sync), claim, clocks (full API + divisor rules), divider |
| `digests/hw-2-dcp-dma-exception-flash-gpio-hash3.md` | dcp, **dma** (configs, sniffer, timers, errata), exception, **flash** (alignment, devinfo, safety), **gpio** (all), hash3/hazard3 note |
| `digests/hw-3-hash3-i2c-interp-irq-pio-pll.md` | hazard3, **i2c**, interp (mode table), **irq** (full IRQ maps + handler rules), **pio** (exhaustive: loading, config, FIFO, clkdiv, encoders, RP2350B base), pll |
| `digests/hw-4-powman-to-xosc.md` | powman, psram, **pwm**, rcp, resets (per-chip enum), riscv(+platform timer), rosc, rtc, **spi**, sha256, **sync** (spinlock map, RP2350-E2), ticks, **timer**, **uart**, vreg, **watchdog**, xip_cache, xosc |
| `digests/highlevel-aon-to-util.md` | aon_timer, **async_context**, bootsel_double_reset, pico_fix, **flash safe**, i2c_slave, **low_power** (sleep/dormant/pstate), **multicore** (fifo/doorbell/lockout), rand, sha256, status_led, stdlib, **sync** (crit_sec/mutex/sem), **time** (alarms, repeating), unique_id, usb_reset, util (datetime/bitset/pheap/queue) |
| `digests/thirdparty-networking.md` | tinyusb dev/host, mbedtls, **btstack** (+cyw43), **lwip** (variants + httpd pipeline), cyw43_driver (full API: scan/pm/RSSI/AP/auth/PM constants), **cyw43_arch** (variants + init order + threading) |
| `digests/runtime-infrastructure.md` | base/error codes, binary_info, standard_binary_info, **bootrom** (flash/OTP/partition/reboot/sysinfo), atomic, bit_ops, cxx/clib/crt0, divider, double, float (vfp/dcp), int64/mem/malloc, **platform** (placement macros!), printf, runtime(_init), **stdio** (drivers + USB), standard_link, thread_local, picoboot/uf2 headers |
| `digests/config-cmake-board-binary-info.md` | full define tables (ch6), CMake vars (ch7), platform/board rules, binary types, **all pico_* CMake functions**, canonical CMakeLists |
| `digests/appendices.md` | binary info (ch10), board config (ch9), Appendix A sensor patterns, Appendix B doc build, Appendix C release history 1.0.0→2.3.1 |

## 9. Release history & upgrade landmines (full detail: `digests/appendices.md`)

- 1.0.0 (2021-01) → 1.4.0 (2022-06, **Pico W** + cyw43/lwIP) → 1.5.0/1.5.1 (2023, async_context, BTstack, pico_flash) →
  **2.0.0** (2024-08, RP2350 + RISC-V + security) → 2.1.x (Pico 2 W, Bazel, RP2040 200 MHz certified) →
  2.2.0 (2025-07, encrypted binaries, `pico_status_led`, wifi firmware partition) →
  2.3.0 (2026-07, XIP-as-SRAM, modular linker scripts, psram/low_power/thread_local libs, hard-float ABI,
  compiler auto-detect) → **2.3.1 (2026-09)**.
- **2.0.0 landmines**: delete build dirs; `pico_base`→`pico_base_headers`, `boot_*`→`*_headers`;
  `PICO_ERROR_GENERIC`/`TIMEOUT` swapped to -1/-2; `set_sys_clock_*` out of `pico/stdlib.h`;
  `clock_index`/`gpio_function`/`NUM_TIMERS` enums gone; linker scripts changed (embedded block);
  elf2uf2→picotool; env `PICO_*` latched at first configure.
- Later: 1.3.0 recursive-mutex split; 2.1.0 clkdiv rounding → nearest (`PICO_CLKDIV_ROUND_NEAREST=0` reverts),
  clkdiv names gain `8`/`4` suffix; 2.2.0 `pico_encrypt_binary` requires IVFILE, cyw43-driver 1.1.0 needs GCC ≥8;
  2.3.0 `PICO_DEFAULT_*_IMPL` expects bare suffix; 2.3.1 `PICO_SPIN_LOCK_UNLOCK_CAUSES_SEV` renamed,
  `__time_critical_func` no-inline reverted (use `__no_inline_time_critical_func`).
- Facts worth keeping: RP2040 certified 200 MHz since 2.1.1 (`SYS_CLK_MHZ=200`, vreg auto-raised);
  hardware_rtc is RP2040-only (RP2350 → pico_aon_timer/powman); hardware_divider is RP2040-only;
  Pico W/2W on-board LED is behind the WiFi chip (`cyw43_arch_gpio_put` / pico_status_led).
