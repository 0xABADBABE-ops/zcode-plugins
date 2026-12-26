# Pico SDK — SDK configuration, CMake build configuration, CMake functions, board & binary info (book pp. 610–659)

How SDK config is applied: every option is a **C preprocessor definition**. Set per-target with
`target_compile_definitions(target PRIVATE PICO_STACK_SIZE=4096)`, or on an INTERFACE library so consumers
inherit them. Board headers guard each define with `#ifndef` so CMake values still win. For a header included
by *all* SDK sources, add before `pico_sdk_init()`:
`list(APPEND PICO_CONFIG_HEADER_FILES path/to/your/header.h)` (included via generated `pico/config.h`;
`PICO_CONFIG_HEADER` can replace that mechanism entirely).

## 1. SDK configuration defines (Chapter 6, Table 37)

Note: `PICO_ASYNC_CONTEXT_*` defines are **not on these pages** (see the multicore/async-context chapter).

### 1.1 SDK version / build identity (CMake-provided)

| Define | Meaning | Default |
|---|---|---|
| `PICO_SDK_VERSION_MAJOR/MINOR/REVISION` | SDK version numbers | current SDK version |
| `PICO_SDK_VERSION_PRE_RELEASE_ID` | Optional pre-release identifier | (empty for releases) |
| `PICO_SDK_VERSION_STRING` | Full SDK version string | current SDK version string |
| `PICO_PLATFORM_STRING` | Platform as a string | "unknown" unless build sets it |
| `PICO_NO_BINARY_INFO` | Omit all "binary info" from output binary | 0 (1 on PICO_PLATFORM=host) |
| `PICO_NO_HARDWARE` / `PICO_ON_DEVICE` | CMake-provided: build targets hardware vs host | set from PICO_PLATFORM |

### 1.2 Board defaults (normally in board header)

| Define | Meaning | Default |
|---|---|---|
| `PICO_DEFAULT_LED_PIN` | GPIO of plain on-board LED | board header |
| `PICO_DEFAULT_LED_PIN_INVERTED` | LED is active-low | 0 |
| `PICO_DEFAULT_WS2812_PIN` / `PICO_DEFAULT_WS2812_POWER_PIN` | WS2812 data / power GPIO | board header |
| `PICO_DEFAULT_UART` / `PICO_DEFAULT_UART_BAUD_RATE` | printf UART instance / speed | board header / 115200 |
| `PICO_DEFAULT_UART_TX_PIN` / `PICO_DEFAULT_UART_RX_PIN` | default UART pins | board header |
| `PICO_DEFAULT_I2C` / `PICO_DEFAULT_I2C_SDA_PIN` / `PICO_DEFAULT_I2C_SCL_PIN` | default I2C instance + pins | board header |
| `PICO_DEFAULT_SPI` / `PICO_DEFAULT_SPI_SCK_PIN` / `PICO_DEFAULT_SPI_TX_PIN` / `PICO_DEFAULT_SPI_RX_PIN` / `PICO_DEFAULT_SPI_CSN_PIN` | default SPI instance + pins | board header |
| `PICO_DEFAULT_TIMER` | timer instance for legacy single-timer APIs | 0 |
| `PICO_FLASH_SIZE_BYTES` | primary flash size in bytes | board header (Pico: 2 MiB) |
| `PICO_RP2350A` | 1 = RP2350 A package (30 GPIO), 0 = B package (48 GPIO) | board header |
| `PICO_SMPS_MODE_PIN`, `PICO_VBUS_PIN` (24), `PICO_VSYS_PIN` (29) | power/measure pins (pico.h values in parens) | board header |

### 1.3 Memory / runtime / linker layout

| Define | Meaning | Default |
|---|---|---|
| `PICO_STACK_SIZE` | Min stack reserved in linker script **per core** | 0x800 |
| `PICO_CORE1_STACK_SIZE` | Min stack reserved for core 1 (0 = user-provided) | `PICO_STACK_SIZE` |
| `PICO_HEAP_SIZE` | Min heap reserved by linker script | 0x800 |
| `PICO_USE_STACK_GUARDS` | Stack guard pages | 0 |
| `PICO_NO_RAM_VECTOR_TABLE` | Disable RAM vector table | 0 |
| `PICO_NUM_VTABLE_IRQS` | Vector-table IRQ count (lower to save RAM) | `NUM_IRQS` |
| `PICO_MINIMAL_STORED_VECTOR_TABLE` | Tiny vector table on Arm | 0 |
| `PICO_VTABLE_PER_CORE` | Separate vector table per core | 0 |
| `PICO_USE_XIP_CACHE_AS_RAM` | Use XIP cache as RAM | 0 (never for flash binaries — big perf penalty) |
| `PICO_USE_MALLOC_MUTEX` | Protect malloc with mutex | 1 with pico_multicore, else 0 |
| `PICO_MALLOC_PANIC` / `PICO_DEBUG_MALLOC` / `PICO_DEBUG_MALLOC_LOW_WATER` | Panic on alloc failure / printf allocations / min address | 1 / 0 / 0 |
| `PICO_QUEUE_MAX_LEVEL` | Track high-water mark in queues | 0 |
| `PICO_OPAQUE_ABSOLUTE_TIME_T` | Opaque absolute_time_t (catches uint64 confusion) | 0 |
| `PICO_THREAD_LOCAL_MODE_PER_THREAD` | Real per-thread TLS | 1 |
| `PICO_THREAD_LOCAL_MODE_GLOBAL` / `..._NONE` | Degenerate TLS modes | 0 |

### 1.4 Clocks & PLLs

| Define | Meaning | Default |
|---|---|---|
| `SYS_CLK_HZ` | System clock | 125000000 (RP2040), 150000000 (RP2350) |
| `USB_CLK_HZ` | USB clock — must be 48 MHz | 48000000 |
| `XOSC_HZ` | Crystal frequency | 12000000 |
| `PLL_SYS_VCO_FREQ_HZ` / `PLL_SYS_REFDIV` / `PLL_SYS_POSTDIV1/2` | sys PLL setup | 1500 MHz / 1 / 6(RP2040) or 5(RP2350) / 2 |
| `PLL_USB_VCO_FREQ_HZ` / `PLL_USB_REFDIV` / `PLL_USB_POSTDIV1/2` | USB PLL setup | 1200 MHz / 1 / 5 / 5 |
| `PICO_USE_FASTEST_SUPPORTED_CLOCK` | Boot at fastest official clock | 0 |
| `PICO_CLKDIV_ROUND_NEAREST` | Round fp clock divisors to nearest vs down | 1 |
| `PICO_ADC_CLKDIV_ROUND_NEAREST` / `PICO_GPIO_CLKDIV_ROUND_NEAREST` / `PICO_PIO_CLKDIV_ROUND_NEAREST` / `PICO_PWM_CLKDIV_ROUND_NEAREST` | Per-peripheral override | follow `PICO_CLKDIV_ROUND_NEAREST` |
| `SYS_CLK_VREG_VOLTAGE_AUTO_ADJUST` (+ `_MIN`, `_DELAY_US` 1000) | Raise VREG for higher clocks | 0 |
| `PICO_XOSC_FREQ_RANGE_MAX`, `PICO_XOSC_STARTUP_DELAY_MULTIPLIER` | XOSC range (non-RP2040), startup delay ×1 ms | XOSC_HZ/MHZ, 6 |

### 1.5 Boot stage 2, bootrom, BOOTSEL

| Define | Meaning | Default |
|---|---|---|
| `PICO_BOOT_STAGE2_CHOOSE_GENERIC_03H` / `_W25Q080` / `_IS25LP080` / `_AT25SF128A` / `_W25X10CL` | Compile-time boot2 selection (applies to boot2 compilation only) | GENERIC_03H=1, others 0 |
| `PICO_FLASH_SPI_CLKDIV` / `PICO_FLASH_SPI_RXDELAY` | boot2 flash timing (RP2040 clkdiv must be even; boot2-only define) | board header |
| `PICO_EMBED_XIP_SETUP` | Embed custom XIP setup (boot2) in RP2350 binary | 0 |
| `PICO_BOOTROM_LOCKING_ENABLED` | Bootrom locks around shared-resource ROM fns | 1 |
| `PICO_BOOTROM_WORKAROUND_RP2350_A2_ACTIVITY_LED_BUG` | ROM workaround: reboot to RISC-V for LED | 1 |
| `PICO_BOOTSEL_VIA_DOUBLE_RESET_TIMEOUT_MS` | Double-tap window into BOOTSEL | 200 |
| `PICO_BOOTSEL_VIA_DOUBLE_RESET_ACTIVITY_LED` (+ `_ACTIVE_LOW`, `_INTERFACE_DISABLE_MASK`) | LED / disable MS (bit0) or PICOBOOT (bit1) iface on double-reset | unset / 0 / 0 |
| `PICO_ENABLE_USB_RESET_VIA_BAUD_RATE` | Baud=1200 reboots to BOOTSEL | 1 unless app uses TinyUSB directly |
| `PICO_ENABLE_USB_RESET_VIA_VENDOR_INTERFACE` | VENDOR USB iface for picotool reset | 1 unless app uses TinyUSB directly |
| `PICO_USB_RESET_MAGIC_BAUD_RATE` | The magic baud rate | 1200 |
| `PICO_USB_RESET_BOOTSEL_ACTIVITY_LED` (+ `_ACTIVE_LOW` 0, `_FIXED_ACTIVITY_LED` 0, `_INTERFACE_DISABLE_MASK` 0) | LED/iface control for USB reset | unset / 0 |
| `PICO_USB_RESET_RESET_TO_FLASH_DELAY_MS` | Delay before flash reboot | 100 |
| `PICO_USB_RESET_SUPPORT_RESET_TO_BOOTSEL/FLASH_BOOT`, `_SUPPORT_MS_OS_20_DESCRIPTOR`, `_MS_OS_20_DESCRIPTOR_ITF`, `_INCLUDE_DEFAULT_APP_DRIVER_CB` | Vendor reset interface options | 1 / 1 / 1(if no TinyUSB) / 2(if no TinyUSB) / 1(if stdio_usb) |

### 1.6 crt0 / picobin metadata

| Define | Meaning | Default |
|---|---|---|
| `PICO_CRT0_INCLUDE_PICOBIN_BLOCK` | Metadata block at image start | follows IMAGE_TYPE item |
| `PICO_CRT0_INCLUDE_PICOBIN_END_BLOCK` | Metadata block at image end | 1 for flash binaries with start block |
| `PICO_CRT0_INCLUDE_PICOBIN_IMAGE_TYPE_ITEM` | IMAGE_TYPE item | 0 on RP2040, 1 otherwise |
| `PICO_CRT0_INCLUDE_PICOBIN_ENTRY_POINT_ITEM` / `_VECTOR_TABLE_ITEM` | EP item / VT item | 1 for RISC-V / 1 for no_flash, else 0 |
| `PICO_CRT0_IMAGE_TYPE_TBYB` | TBYB flag (needs flash update boot) | 0 |
| `PICO_CRT0_NO_DATA_COPY` / `PICO_CRT0_NO_RESET_SECTION` / `PICO_CRT0_NEAR_CALLS` | crt0 data copy / replace startup / near calls | no_flash:1/0/0 |
| `PICO_CRT0_DEBUG_ENTRY_RESETS_VIA_BOOTROM` | Debug-load resets via bootrom (not RP2040) | 1 |
| `PICO_CRT0_ALLOCATE_SPACERS`, `PICO_CRT0_VERSION_MAJOR/MINOR` | Spacer sections allocatable; version items | 1 / 0 |

### 1.7 Flash

| Define | Meaning | Default |
|---|---|---|
| `PICO_FLASH_BANK_TOTAL_SIZE` / `PICO_FLASH_BANK_STORAGE_OFFSET` | BTstack flash storage size/offset | 2 sectors / tail of flash |
| `PICO_FLASH_SAFE_EXECUTE_SUPPORT_MULTICORE_LOCKOUT` / `..._FREERTOS_SMP` | Make other core safe for flash writes | 1 with pico_multicore / FreeRTOS SMP |
| `PICO_FLASH_ASSERT_ON_UNSAFE` | Assert instead of error when flash_safe_execute unsafe (debug) | 1 |
| `PICO_FLASH_ASSUME_CORE0_SAFE` / `PICO_FLASH_ASSUME_CORE1_SAFE` | Skip checking that core during flash_safe_execute | 0 / 0 |
| `PICO_ALWAYS_INCLUDE_FLASH_ID_FUNCTIONS` | Keep flash unique-ID fns in no_flash binaries | 0 |

### 1.8 Stdio

| Define | Meaning | Default |
|---|---|---|
| `PICO_STDIO_ENABLE_CRLF_SUPPORT` / `PICO_STDIO_DEFAULT_CRLF` | CRLF support / default on all outputs | 1 / 1 |
| `PICO_STDIO_UART_DEFAULT_CRLF` / `PICO_STDIO_USB_DEFAULT_CRLF` / `PICO_STDIO_RTT_DEFAULT_CRLF` / `PICO_STDIO_SEMIHOSTING_DEFAULT_CRLF` | CRLF default per driver | `PICO_STDIO_DEFAULT_CRLF` |
| `PICO_STDIO_SHORT_CIRCUIT_CLIB_FUNCS` | Replace libc putchar etc. with light SDK versions | 1 |
| `PICO_STDIO_STACK_BUFFER_SIZE` | printf working buffer on stack (not an output max) | 128 |
| `PICO_STDOUT_MUTEX` | Mutex around stdout | 1 |
| `PICO_STDIO_DEADLOCK_TIMEOUT_MS` | Give up if stdio_usb deadlocks in IRQ | 1000 |
| `PICO_STDIO_UART_SUPPORT_CHARS_AVAILABLE_CALLBACK` / `PICO_STDIO_USB_SUPPORT_CHARS_AVAILABLE_CALLBACK` | chars-available callback support (disable to free the driver) | 1 / 1 |
| `PICO_STDIO_USB_ENABLE_TINYUSB_INIT` / `..._ENABLE_IRQ_BACKGROUND_TASK` / `..._USE_DEFAULT_DESCRIPTORS` | stdio_usb owns TinyUSB (all 1) unless app uses TinyUSB directly | 1 / 1 / 1 |
| `PICO_STDIO_USB_CONNECTION_WITHOUT_DTR` | Assume connection without DTR | 0 |
| `PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS` (neg = forever) / `PICO_STDIO_USB_POST_CONNECT_WAIT_DELAY_MS` | Wait for CDC connect / extra wait after connect | 0 / 50 |
| `PICO_STDIO_USB_STDOUT_TIMEOUT_US` | Block limit before discarding USB output | 500000 |
| `PICO_STDIO_USB_TASK_INTERVAL_US` / `PICO_STDIO_USB_LOW_PRIORITY_IRQ` (deprecated) | tud_task background cadence / explicit IRQ | 1000 / — |
| `PICO_STDIO_USB_DEVICE_SELF_POWERED` / `PICO_STDIO_USB_DEINIT_DELAY_MS` | Self-powered descriptor / deinit wait | 0 / 110 |

### 1.9 Time / alarm pool / low power

| Define | Meaning | Default |
|---|---|---|
| `PICO_TIME_DEFAULT_ALARM_POOL_DISABLED` | Disable default alarm pool | 0 |
| `PICO_TIME_DEFAULT_ALARM_POOL_HARDWARE_ALARM_NUM` | HW alarm used by default pool | 3 |
| `PICO_TIME_DEFAULT_ALARM_POOL_MAX_TIMERS` | Max concurrent timers in pool | 16 |
| `PICO_TIME_SLEEP_OVERHEAD_ADJUST_US` | Wake early + busy_wait when low-power sleeping | 6 |
| `PICO_LOW_POWER_MIN_AON_SLEEP_TIME_MS` / `PICO_LOW_POWER_MIN_DORMANT_TIME_MS` / `PICO_LOW_POWER_MIN_PSTATE_TIME_MS` | Minimum supported sleep durations | 2000 RP2040 / 2000 RP2040 / 10 (others 10/10/10) |

### 1.10 IRQs, spinlocks, mutex

| Define | Meaning | Default |
|---|---|---|
| `PICO_MAX_SHARED_IRQ_HANDLERS` | Max shared IRQ handlers | 6 with stdio_usb, else 4 |
| `PICO_DISABLE_SHARED_IRQ_HANDLERS` | Turn off shared IRQ handlers | 0 |
| `PICO_DEFAULT_IRQ_PRIORITY` | Default IRQ priority | 0x80 |
| `PICO_SHARED_IRQ_HANDLER_DEFAULT_ORDER_PRIORITY` (+ GPIO/RAW variants) | Shared-handler ordering | 0x80; GPIO default follows lowest order |
| `PICO_USE_SW_SPIN_LOCKS` | Software spinlocks | 1 on RP2350 (errata E2) |
| `PICO_SPINLOCK_ID_ATOMIC/HARDWARE_CLAIM/IRQ/TIMER/RAND/OS1/OS2` + `STRIPED_FIRST/LAST`, `CLAIM_FREE_FIRST/LAST` | Reserved spinlock numbers | 13/11/9/10/12/14/15, 16..23, 24..31 (RP2350 hw numbers differ when SW locks off) |
| `PICO_SYNC_EXCLUSIVE_ACCESS_EVENT_WORKAROUND` | Preserve WFE waits with exclusive access | 1 with SW spinlocks on affected platform |

### 1.11 Math, divider, printf

| Define | Meaning | Default |
|---|---|---|
| `PICO_FLOAT_IN_RAM` / `PICO_DOUBLE_IN_RAM` / `PICO_DIVIDER_IN_RAM` | Force math code into RAM | 0 |
| `PICO_FLOAT_SUPPORT_ROM_V1` / `PICO_DOUBLE_SUPPORT_ROM_V1` | RP2040 B0 ROM float/double support | 1 |
| `PICO_DIVIDER_DISABLE_INTERRUPTS` | Disable IRQ around hw divider (no save/restore in handlers) | 0 |
| `PICO_DIVIDER_CALL_IDIV0` / `PICO_DIVIDER_CALL_LDIV0` | Divide-by-zero calls `__aeabi_idiv0/ldiv0` | 1 / 1 |
| `PICO_PRINTF_SUPPORT_FLOAT` / `..._EXPONENTIAL` / `..._LONG_LONG` / `..._PTRDIFF_T` | printf feature switches | 1 / 1 / 1 / 1 |
| `PICO_PRINTF_DEFAULT_FLOAT_PRECISION` / `PICO_PRINTF_MAX_FLOAT` / `PICO_PRINTF_FTOA_BUFFER_SIZE` / `PICO_PRINTF_NTOA_BUFFER_SIZE` | printf tuning | 6 / 1e9 / 32 / 32 |
| `PICO_PRINTF_ALWAYS_INCLUDED` | Keep printf even if only weakly called | 1 debug, 0 release |

### 1.12 Panic, assertions, debug pins

| Define | Meaning | Default |
|---|---|---|
| `PICO_PANIC_FUNCTION` | Replacement panic fn ("" = just breakpoint) | stock panic |
| `PICO_PANIC_FUNCTION_DOES_NOT_RETURN` / `..._WITH_CALL_STACK` / `..._WITH_ALL_VAARGS` | Custom-panic behaviour (call stack vs vaargs conflict) | 0 / 1 / 0 |
| `PARAM_ASSERTIONS_ENABLE_ALL` / `PARAM_ASSERTIONS_DISABLE_ALL` | Global assert switches | 0 |
| `PARAM_ASSERTIONS_ENABLED_<MODULE>` | Per-module asserts (hardware_adc, _clocks, _dma, _flash, _gpio, _i2c, _irq, _pio, _pwm, _spi, _timer, _uart, pico_multicore, pico_time, …) | 0 |
| `PICO_DEBUG_PIN_BASE` / `PICO_DEBUG_PIN_COUNT` | GPIO debug output pins | 19 / 3 |

### 1.13 C++, runtime init, misc

| Define | Meaning | Default |
|---|---|---|
| `PICO_CXX_DISABLE_ALLOCATION_OVERRIDES` | Keep SDK from overriding new/delete | 0 |
| `PICO_CXX_THREAD_SAFE_STATIC_INIT` | Locks for C++ static init | 1 with pico_multicore |
| `PICO_CMSIS_RENAME_EXCEPTIONS` | isr_nmi → NMI_Handler etc. | 1 |
| `PICO_RUNTIME_NO_INIT_*` / `PICO_RUNTIME_SKIP_INIT_*` | Omit/skip runtime_init steps (clocks, resets, mutex, spin locks, alarm pool, psram, stack guard, …) | 0 (platform-dependent, e.g. bootrom reset skipped on RP2040) |
| `PICO_NO_FPGA_CHECK` / `PICO_NO_SIM_CHECK` | Remove FPGA/SIM platform checks (size) | 1 / 1 |
| `PICO_USE_GPIO_COPROCESSOR` | Use RP2350 GPIO coprocessor | 1 |
| `PICO_PIO_USE_GPIO_BASE` | Support >32 PIO pins | when supported & >32 pins |
| `PICO_AUTO_DETECT_PSRAM` (+ `_CS`, `_CS_SKIP_*`, `_SIZE`, defaults `PICO_DEFAULT_PSRAM_ID` 0x5D, `PICO_PSRAM_MAX_FREQ` 133 MHz, `PICO_PSRAM_CS_PIN/SIZE_BYTES`) | PSRAM presence/size/CS detection & params | 0 / board header |
| `PICO_RP2040_B0/B1/B2_SUPPORTED`, `PICO_RP2350_A2_SUPPORTED` | Include per-revision workarounds | 1 |
| `PICO_INCLUDE_RTC_DATETIME` | datetime_t type (RP2040 RTC) | 1 on RP2040 |
| `PICO_PHEAP_MAX_ENTRIES` | Pairing-heap size | 255 |
| `PICO_RAND_ENTROPY_SRC_TRNG/ROSC/TIME/BUS_PERF_COUNTER` (+ SEED_ variants, RAM_HASH range) | pico_rand entropy sources | TRNG if available; else ROSC/perf-counter/time |
| `PICO_COLORED_STATUS_LED_*` (WS2812_FREQ 800000, RESET_DELAY_US 50) and `PICO_STATUS_LED_*` | single/multi-color status LED API | derived from LED pins |
| `BLOCK_DEVICE_DEFAULT_PARTITION_ID` / `CYW43_FIRMWARE_PARTITION_ID` | Partition IDs (ASCII "blockdev" / "wififirm") | 0x626C6F636B646576 / 0x776966696669726d |
| CYW43 group (`CYW43_DEFAULT_PIN_WL_*` SPI/CS/REG_ON/HOST_WAKE pins, `CYW43_PIO_CLOCK_DIV_INT` 2, `CYW43_TASK_PRIORITY` idle+4, `CYW43_TASK_STACK_SIZE` 1024 words, `CYW43_LWIP_DEFAULT`, `CYW43_PIN_WL_DYNAMIC`) | CYW43 wireless chip wiring/tasks | board header / listed values |

## 2. CMake variables (Chapter 7, Table 38)

| Variable | Meaning | Typical value / default |
|---|---|---|
| `PICO_BOARD` | Board to build for → `<board>.h` included everywhere; may come from env | `pico` (rp2040) or `pico2` (rp2350) |
| `PICO_PLATFORM` | Target platform: `rp2040`, `rp2350` (→ default `rp2350-arm-s`), `rp2350-arm-s`, `rp2350-riscv`, `host` | derived from PICO_BOARD or env; default `rp2040` |
| `PICO_BOARD_HEADER_DIRS` / `PICO_BOARD_CMAKE_DIRS` | Semicolon-separated dirs to search for `<PICO_BOARD>.h` / `<PICO_BOARD>.cmake` | set for custom boards |
| `PICO_DEFAULT_PLATFORM` / `PICO_DEFAULT_RP2350_PLATFORM` | Fallbacks | `rp2040` / `rp2350-arm-s` |
| `PICO_DEFAULT_BOARD_<platform>` | Default board per platform (`_rp2040` pico, `_rp2350` pico2, `_host` none) | pico/pico2 |
| `PICO_COMPILER` | Compiler family; auto-detected GCC vs clang since SDK 2.3.0 | `pico_arm_gcc`, `pico_arm_clang`, `pico_riscv_gcc`, … |
| `PICO_GCC_TRIPLE` | GCC triples tried when finding compiler | `arm-none-eabi`; RISC-V: `riscv32-unknown-elf;riscv32-corev-elf` |
| `PICO_TOOLCHAIN_PATH` | Root of toolchain install | unset → search PATH |
| `PICO_TOOLCHAIN_DIR` | Where toolchain CMake files live | `<sdk>/preload/toolchains` |
| `PICO_CLIB` | C library: `newlib` / `picolibc` / `llvm_libc` | auto-detected from compiler |
| `PICO_HARD_FLOAT_ABI` | Hard-float ABI (FPU-register args), RP2350 Arm only (SDK 2.3.0+) | 0 |
| `PICO_CXX_ENABLE_EXCEPTIONS` / `PICO_CXX_ENABLE_RTTI` / `PICO_CXX_ENABLE_CXA_ATEXIT` | C++ features | 0 / 0 / 0 |
| `PICO_DEFAULT_BINARY_TYPE` | Default binary type | `default` (flash/XIP) |
| `PICO_NO_FLASH` / `PICO_COPY_TO_RAM` | Legacy global equivalents of no_flash / copy_to_ram | 0 / 0 |
| `PICO_DEBUG_INFO_IN_RELEASE` | Keep debug info in release builds (gdb-able) | 1 |
| `PICO_DEOPTIMIZED_DEBUG` | `-O0` in debug builds | 0 |
| `PICO_NO_GC_SECTIONS` | Disable -ffunction/data-sections + --gc-sections | 0 |
| `PICO_NO_CMSE` / `PICO_NO_STRICT_ALIGN` | Disable CMSE / RISC-V `-mstrict-align` | 0 / 0 |
| `PICO_DEFAULT_FLOAT_IMPL` | `pico` (fastest) / `pico_vfp` / `pico_dcp` (RP2350) / `compiler` / `none` | `pico` |
| `PICO_DEFAULT_DOUBLE_IMPL` | `pico` / `pico_dcp` (RP2350 double coprocessor) / `compiler` / `none` | `pico` |
| `PICO_DEFAULT_DIVIDER_IMPL` | `pico` / `hardware` (RP2040 hw divider) / `compiler` | `pico` |
| `PICO_DEFAULT_PRINTF_IMPL` | `pico` (compact) / `compiler` (libc printf) | `pico` |
| `PICO_DEFAULT_THREAD_LOCAL_IMPL` | `per_thread` / `global` / `none` | `per_thread` |
| `PICO_DEFAULT_BOOT_STAGE2` / `PICO_DEFAULT_BOOT_STAGE2_FILE` | Default boot2 target / file (per-board override) | `compile_time_choice` / — |
| `PICO_STDIO_UART` / `PICO_STDIO_USB` / `PICO_STDIO_SEMIHOSTING` / `PICO_STDIO_RTT` | Global default stdio enables for all targets | 1 / 0 / 0 / 0 |
| `PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS` | Global CDC connect wait | 0 |
| `PICO_DEFAULT_PIOASM_OUTPUT_FORMAT` | pioasm output for pico_generate_pio_header | `c-sdk` |
| `PICO_SDK_PATH` / `PICO_TINYUSB_PATH` / `PICO_LWIP_PATH` / `PICO_MBEDTLS_PATH` / `PICO_BTSTACK_PATH` / `PICO_CYW43_DRIVER_PATH` | SDK & bundled-lib locations (overridable to own copies) | `<PICO_SDK_PATH>` / `<sdk>/lib/<lib>` |
| `PICO_BARE_METAL` | Exclude everything but base headers | 0 |
| `PICO_NO_PICOTOOL` | Drop picotool: no UF2, signing, hashing, copro disassembly | 0 |
| `PICO_NO_UF2` | Disable UF2 output | 0 |
| `PICO_CONFIG_HEADER_FILES` (+ `PICO_HOST_`, `PICO_RP2040_`, `PICO_RP2350_ARM_S_`, `PICO_RP2350_RISCV_` variants) | Extra headers included from `pico/config.h` (all or per-platform TUs) | — |
| `PICO_ALLOW_EXAMPLE_KEYS` | Silence warning on default signing/encryption keys | 0 |
| `PICO_USE_DEFAULT_MAX_PAGE_SIZE` | Don't shrink linker max page to 4096 | 0 |
| `PICO_NO_TARGET_NAME` | Skip defining PICO_TARGET_NAME | 0 |

## 3. Platform & board configuration

- `PICO_BOARD=my_board` makes the SDK include `my_board.h` from every SDK header; boards live at
  `<sdk>/src/boards/include/boards/<boardname>.h` (default: `boards/pico.h`).
- Custom board: put `myboard.h` in a directory listed in `PICO_BOARD_HEADER_DIRS` (semicolon-separated, env or CMake);
  a matching `<board>.cmake` found via `PICO_BOARD_CMAKE_DIRS` can set CMake-level board config.
- Board headers must be **preprocessor-only** (also included by assembler) and use `#ifndef` guards so build overrides work.
  Special directives inside them: `pico_board_cmake_set(PICO_PLATFORM, rp2040)` (forced) and
  `pico_board_cmake_set_default(VAR, value)` (default, overridable — pico.h uses it for `PICO_FLASH_SIZE_BYTES`).
- Platform resolution order (first unspecified wins the default):
  1. Neither set → `PICO_PLATFORM = PICO_DEFAULT_PLATFORM` (= `rp2040`).
  2. `PICO_PLATFORM` set, no board → `PICO_BOARD` = `pico` (rp2040) / `pico2` (rp2350-arm-s or rp2350-riscv).
  3. `PICO_BOARD` set, no platform → board header may set `PICO_PLATFORM`. `rp2350` is a valid value and is
     always replaced by `PICO_DEFAULT_RP2350_PLATFORM` (default `rp2350-arm-s`), so RISC-V users set
     `PICO_DEFAULT_RP2350_PLATFORM=rp2350-riscv` (or the board header does).
- Both `PICO_PLATFORM` and `PICO_BOARD` are **latched** when supplied via the environment at first CMake
  configure; later reconfigures in the same build dir ignore new env values.
- Build with a custom board: `mkdir myboard_build && cd myboard_build && cmake -DPICO_BOARD=myboard ..`.
- Convention: board headers only set hardware-determined values (pins, flash size, clocks); app behavior
  belongs in the app's CMakeLists or another header.

## 4. Compiler & toolchain configuration

- Supported targets: Cortex-M0+ (RP2040), Cortex-M33 + Hazard3 RISC-V (RP2350); compilers: GCC and LLVM/clang on Arm.
- `PICO_COMPILER` values: `pico_arm_gcc`, `pico_arm_cortex_m0plus_gcc`, `pico_arm_cortex_m33_gcc`,
  `pico_arm_clang`, `pico_arm_cortex_m0plus_clang`, `pico_arm_cortex_m33_clang`, `pico_riscv_gcc`
  (picks best extensions), `pico_riscv_gcc_zcb_zcmp` (legacy alias). Since SDK 2.3.0 the SDK auto-detects
  GCC vs clang found on PATH / `PICO_TOOLCHAIN_PATH` — usually no need to set it.
- Search order: `PICO_COMPILER` → `PICO_GCC_TRIPLE` → `PICO_TOOLCHAIN_PATH` (else system PATH).
- `PICO_CLIB` auto-detects `newlib` / `picolibc` / `llvm_libc`; set it first to force.
- `PICO_HARD_FLOAT_ABI=1`: hard-float ABI on RP2350 Arm (M33) only.
- Optimization/debug: `PICO_DEBUG_INFO_IN_RELEASE=1` (default) keeps debug info in release;
  `PICO_DEOPTIMIZED_DEBUG=1` disables optimization in debug; `PICO_NO_GC_SECTIONS=1` disables section GC;
  `PICO_NO_PICOTOOL=1` disables picotool-based post-processing. No GDB-specific variables are documented on
  these pages; debug-info inclusion is what governs release-build debugging.

## 5. Binary type configuration (Section 7.4)

How executables are laid out in memory. Default = all code+data in flash, executed in place (XIP), writable
data copied to RAM at startup.

| Type | Storage | Execution | Notes |
|---|---|---|---|
| `default` | flash | from flash (XIP) | normal flash binary |
| `no_flash` | none (SRAM only) | from SRAM | must be reloaded via UF2/debugger after every reboot |
| `copy_to_ram` | flash | copied to RAM first, run from RAM | bigger RAM use, uniform speed |
| `blocked_ram` | flash | XIP | RP2040 only; uses non-striped SRAM |

- Global equivalents: `PICO_NO_FLASH=1` ≡ no_flash; `PICO_COPY_TO_RAM=1` ≡ copy_to_ram;
  `PICO_USE_BLOCKED_RAM=1` ≡ blocked_ram; per-target override: `pico_set_binary_type(target TYPE)`.
- The pages here document only these four types (plus `PICO_DEFAULT_BINARY_TYPE=default`); `ram`/`nu_flash`
  variants are not covered in this slice.

## 6. CMake build functions (Chapter 8)

### 6.1 Boot stage 2
| Function | Purpose |
|---|---|
| `pico_define_boot_stage2(NAME SOURCES)` | Define a boot2 target; first source name w/o extension becomes the binary-info name |
| `pico_clone_default_boot_stage2(NAME)` | Clone the default boot2 target (derived from PICO_BOARD) |

### 6.2 Binary info
| Function | Purpose |
|---|---|
| `pico_set_program_name(TARGET name)` | program name in binary info |
| `pico_set_program_description(TARGET description)` | description |
| `pico_set_program_version(TARGET version)` | version string |
| `pico_set_program_url(TARGET url)` | URL |

Passed as compile command-line args — quotes/newlines are better done with `bi_decl` in code.

### 6.3 Standard link / binary type
| Function | Purpose |
|---|---|
| `pico_set_binary_type(TARGET TYPE)` | `default`/`no_flash`/`copy_to_ram`/`blocked_ram` |
| `pico_set_linker_script(TARGET LDSCRIPT)` | Full path to custom linker script |
| `pico_set_linker_script_var(TARGET NAME VALUE)` | Set a variable used by the linker script |
| `pico_add_linker_script_override_path(TARGET PATH [FILES <files…>] [GLOB_FILES])` | Shadow default linker-script includes with custom `.incl` files (custom files included first) |
| `pico_check_linker_script(LDSCRIPT)` | Warn + enable workarounds for scripts incompatible with this SDK version |
| `pico_add_link_depend(TARGET dependency)` | Add link-time dependency |
| `pico_add_memmap_link_depends(TARGET TYPE)` | Link deps for a binary type |
| `pico_include_in_generated_section(TARGET SECTION FILE)` | INCLUDE a fragment in a generated linker-script section (internal; users should override `section_extra_<SECTION>.incl` via override path) |
| `pico_override_flash_size(TARGET FLASH_SIZE)` | Override flash size for target |
| `pico_override_psram_size(TARGET PSRAM_SIZE)` | Override PSRAM size for target |
| `pico_set_compile_definition(TARGET DEFINE VALUE)` | Like target_compile_definitions but: same value re-set = no-op, different value = fatal error |
| `pico_set_not_in_flash_placement(TARGET MEMORY)` / `pico_set_time_critical_placement(TARGET MEMORY)` | Route `__not_in_flash` / `time_critical_func` into e.g. `xip_ram`, `scratch_x`, `scratch_y` |
| `pico_use_xip_cache_as_ram(TARGET)` | Enable `__in_xip_ram` data (sets `PICO_USE_XIP_CACHE_AS_RAM=1`; never for flash binaries) |

### 6.4 Stdio
| Function | Purpose |
|---|---|
| `pico_enable_stdio_uart(TARGET ENABLED)` | UART stdio for target |
| `pico_enable_stdio_usb(TARGET ENABLED)` | USB CDC stdio for target |
| `pico_enable_stdio_semihosting(TARGET ENABLED)` | Semihosting stdio |
| `pico_enable_stdio_rtt(TARGET ENABLED)` | SEGGER RTT stdio |

### 6.5 PIO, runtime, low power
| Function | Purpose |
|---|---|
| `pico_generate_pio_header(TARGET PIO_FILES… [OUTPUT_FORMAT <format>] [OUTPUT_DIR <dir>])` | Run pioasm, generate `<file>.pio.h`, add to build (format default `c-sdk`) |
| `pico_minimize_runtime(TARGET [INCLUDE …] [EXCLUDE …])` | Trim runtime components. Items: `DEFAULT_ALARM_POOL`, `PRINTF`, `PRINTF_MINIMAL`, `PRINTF_FLOAT`, `PRINTF_EXPONENTIAL`, `PRINTF_LONG_LONG`, `PRINTF_PTRDIFF_T`, `FLOAT`, `DOUBLE`, `FPGA_CHECK`, `PANIC`, `AUTO_INIT_MUTEX`, `CRT0_FAR_CALLS`, `THREAD_LOCAL`, `MULTICORE_LOCKOUT_BEFORE_CORE1_STARTED` |
| `pico_set_persistent_data_loc(TARGET PERSISTENT_DATA_LOC)` | Persistent-data address (e.g. `0x20040000`) or region (`xip_ram`); also sets heap loc/limit |

### 6.6 Networking stacks
| Function | Purpose |
|---|---|
| `pico_btstack_make_gatt_header(TARGET_LIB TARGET_TYPE GATT_FILE)` | GATT header from BTstack .gatt file |
| `pico_configure_ip4_address(TARGET_LIB TARGET_TYPE DEF_NAME IP_ADDRESS_STR)` | Set `CYW43_DEFAULT_IP_STA/AP_ADDRESS`, `_GATEWAY`, `_MASK`, `_DNS` compile definitions |
| `pico_use_wifi_firmware_partition(TARGET [NO_EMBEDDED_PT])` | CYW43 firmware from partition `0x776966696669726d` instead of embedded blob; emits extra `_wifi_firmware.uf2` (regular + TBYB); `NO_EMBEDDED_PT` skips embedding the partition table |
| `pico_set_lwip_httpd_content(TARGET_LIB TARGET_TYPE HTTPD_FILES…)` | Compile httpd content into `pico_fsdata.inc` |

### 6.7 Outputs, signing, packaging
| Function | Purpose |
|---|---|
| `pico_add_extra_outputs(TARGET)` | The standard post-build step: picotool processing + disassembly, hex, bin, map, UF2 outputs |
| `pico_add_bin_output(TARGET)` / `pico_add_hex_output(TARGET)` / `pico_add_dis_output(TARGET)` | Individual .bin/.hex/.dis outputs |
| `pico_add_uf2_output(TARGET)` | UF2 via picotool; call after all properties are set |
| `pico_set_uf2_family(TARGET FAMILY)` | UF2 family ID |
| `pico_package_uf2_output(TARGET [PACKADDR])` | Package UF2 written to PACKADDR (default start of flash); pairs with no_flash binaries — bootrom copies to SRAM; implies load map |
| `pico_ensure_load_map(TARGET)` | Add load map so bootrom knows where to load from |
| `pico_load_map_clear_sram(TARGET)` | Load-map entry clearing all SRAM before load |
| `pico_sign_binary(TARGET [SIGFILE])` | Sign with PEM signature; sets `PICOTOOL_SIGN_OUTPUT`, `PICOTOOL_SIGFILE`, defaults `.otp.json` output; SIGFILE optional if property set in scope |
| `pico_hash_binary(TARGET)` | Add binary hash |
| `pico_encrypt_binary(TARGET AESFILE IVFILE [SIGFILE <file>] [EMBED] [MBEDTLS] [OTP_KEY_PAGE <page>] [NO_CLEAR])` | AES-encrypt + sign; AESFILE = 128 B key-share or 32 B key; IVFILE = 16 B salted IV; `EMBED` embeds a decryption stage; `MBEDTLS` faster but side-channel/vulnerable decryption stage; `OTP_KEY_PAGE` key location in OTP |
| `pico_embed_pt_in_binary(TARGET PTFILE)` | Build partition table from JSON and embed in block loop |
| `pico_set_binary_version(TARGET [MAJOR v] [MINOR v] [ROLLBACK v] [ROWS rows…])` | Version/rollback items in metadata block |
| `pico_set_otp_key_output_file(TARGET OTPFILE)` | Write public-key hash etc. to OTP JSON |

Note: `pico_use_fit_firmware_partition` does not appear on these pages; the partition-related functions here are
`pico_embed_pt_in_binary` and `pico_use_wifi_firmware_partition`.

## 7. Binary information (Chapter 10, brief)

Machine-readable metadata (name, description, version, build date, url, features, build attributes, fixed pins,
addresses) read by `picotool info`. C code: `#include "pico/binary_info.h"`, then
`bi_decl(bi_program_description("…"))` unconditionally, or
`bi_decl_if_func_used(bi_2pins_with_func(RX, TX, GPIO_FUNC_UART))` so the info is stripped with `--gc-sections`
if the enclosing function isn't linked. Key macros: `bi_program_name/description/version_string/build_date_string/url/feature/build_attribute`,
`bi_binary_end`, `bi_1..5pins_with_func`, `bi_pin_range_with_func`, `bi_pin_mask_with_name(s)`,
`bi_1..4pins_with_names`. `PICO_NO_BINARY_INFO=1` removes it all. `pico_set_program_*` CMake calls feed the
same fields via the command line.

## 8. Canonical CMakeLists.txt pattern

```cmake
cmake_minimum_required(VERSION 3.13)

# initialize the SDK (pico_sdk_import.cmake comes from the SDK external/ dir)
include(pico_sdk_import.cmake)

project(my_project C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)

pico_sdk_init()

add_executable(hello hello.c)

target_link_libraries(hello pico_stdlib)

# optional configuration
target_compile_definitions(hello PRIVATE
    PICO_STACK_SIZE=4096
    PICO_DEFAULT_LED_PIN=25
)
pico_set_program_name(hello "hello")
pico_set_program_version(hello "0.1")
pico_set_program_description(hello "canonical SDK app")
pico_set_binary_type(hello default)          # default | no_flash | copy_to_ram | blocked_ram
pico_enable_stdio_uart(hello 1)
pico_enable_stdio_usb(hello 0)
# pico_generate_pio_header(hello ${CMAKE_CURRENT_LIST_DIR}/blink.pio)

pico_add_extra_outputs(hello)                # .uf2/.hex/.bin/.dis/.map via picotool
```
