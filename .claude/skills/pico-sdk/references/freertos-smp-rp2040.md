# FreeRTOS SMP on RP2040 — integration digest

**Provenance: NOT from the SDK book.** Ground truth = the `raspberrypi/FreeRTOS-Kernel` RP2040 SMP port
(`portable/ThirdParty/GCC/RP2040`, main branch) plus hands-on verification on a Raspberry Pi Pico (RP2040)
with pico-sdk 2.3.1 and xPack GCC 9.3.1 (2026-12). The book states only the FreeRTOS-Kernel integration
surface (`references/config-cmake-board-binary-info.md` §7). Everything here that is not in the book is
marked **verified** (built/flashed/ran) or **unverified** — do not state it as book fact.

A build-tested skeleton lives in `../assets/freertos-smp-rp2040/` (sibling of this `references/`
directory — the skill's `assets/` holds its project templates):
`assets/freertos-smp-rp2040/CMakeLists.txt`, `assets/freertos-smp-rp2040/include/FreeRTOSConfig.h`,
`assets/freertos-smp-rp2040/src/main.cpp`, and `assets/freertos-smp-rp2040/pico_sdk_import.cmake`
(a BSD-3-Clause copy of the SDK's `external/pico_sdk_import.cmake`, SDK 2.3.1 — its own license
header is intact).

## CMake wiring

```cmake
# The FreeRTOS import MUST run after include(pico_sdk_import.cmake) so PICO_PLATFORM
# is already resolved, and BEFORE project():
set(FREERTOS_KERNEL_PATH ${CMAKE_CURRENT_LIST_DIR}/lib/FreeRTOS-Kernel)
include(${FREERTOS_KERNEL_PATH}/portable/ThirdParty/GCC/RP2040/FreeRTOS_Kernel_import.cmake)

project(firmware C CXX ASM)
# ... pico_sdk_init(), add_executable(...) ...

target_include_directories(firmware PRIVATE ${CMAKE_CURRENT_LIST_DIR}/include)  # FreeRTOSConfig.h
target_link_libraries(firmware pico_stdlib FreeRTOS-Kernel-Heap4)
```

Use `raspberrypi/FreeRTOS-Kernel`, main branch, with submodules (submodules are required on RP2350 —
book App.C §2.1.1). The port provides `FreeRTOS-Kernel-Heap4` (and Heap1–3).

## FreeRTOSConfig.h — the requirements that bite

Each item below is **verified** by a build that failed until the item was satisfied, unless tagged otherwise.

- **The `INCLUDE_*` macros are mandatory.** The RP2040 SMP `port.c` calls `xEventGroupSetBitsFromISR()`,
  and `vTaskDelay()` is used by any timed task. With their default (`0`) values these functions are compiled
  out and the link fails:
  - `INCLUDE_vTaskDelay 1` → otherwise `undefined reference to 'vTaskDelay'`
  - `INCLUDE_xTimerPendFunctionCall 1` → otherwise `undefined reference to 'xEventGroupSetBitsFromISR'`
  - Define the rest of the standard `INCLUDE_*` block too (`INCLUDE_vTaskDelete`, `INCLUDE_vTaskSuspend`,
    `INCLUDE_uxTaskPriorityGet`, `INCLUDE_xTaskGetSchedulerState`, …).
- **`configSUPPORT_STATIC_ALLOCATION 0`.** `1` forces you to supply `vApplicationGetIdleTaskMemory`,
  `vApplicationGetPassiveIdleTaskMemory`, and `vApplicationGetTimerTaskMemory`, else the link fails.
  Use `0` with `configSUPPORT_DYNAMIC_ALLOCATION 1`.
- **`configNUMBER_OF_CORES 2`** for SMP (replaces the old `configNUM_CORES`; book App.C §2.0.0).
- **`configSUPPORT_PICO_SYNC_INTEROP 1`** — do NOT disable (fixes a rare RP2040 deadlock; book App.C §2.0.0).
- `configUSE_PORT_OPTIMISED_TASK_SELECTION 0` (relies on `CLZ`, absent on Cortex-M0+);
  `configUSE_TICKLESS_IDLE 0` (unsupported by the port).
- `configCPU_CLOCK_HZ 125000000` (SDK default; informational — SysTick is driven by the SDK's real clock).
- `configCHECK_FOR_STACK_OVERFLOW 2` requires you to define `vApplicationStackOverflowHook`.
- Task stacks are in **words** (4 bytes on Cortex-M0+): 256–512 for light tasks; 1024+ for `printf`/TinyML.

## USB CDC output (verified)

Reading the CDC requires **DTR asserted** on the host. `PICO_STDIO_USB_CONNECTION_WITHOUT_DTR=0` (default)
treats an unasserted-DTR host as disconnected and discards output after
`PICO_STDIO_USB_STDOUT_TIMEOUT_US` (500 ms). A bare `.NET SerialPort` defaults `DtrEnable=false`, producing
a "phantom hang" — the firmware runs and the CDC enumerates, but nothing is received. Set `DtrEnable=true`
(or use a real terminal). See `references/host-setup-windows.md`.

## Verified build + run (2026-12)

- Toolchain: xPack GCC 9.3.1; pico-sdk 2.3.1; FreeRTOS-Kernel main (RP2040 SMP port).
- Build: `cmake -B build -G Ninja -DPICO_BOARD=pico` then `cmake --build build` → ~56 KB flash, ~70 KB SRAM.
- Flash: copy `build/firmware.uf2` to the `RPI-RP2` volume (no driver needed).
- Run: two tasks pinned to the two cores via `xTaskCreateAffinitySet` — `[core 0]` blinks GPIO 25, `[core 1]`
  prints ticks — mutex-guarded, both cores interleaving on the CDC. This is the strongest proof that SMP
  scheduling runs on both Cortex-M0+ cores.
