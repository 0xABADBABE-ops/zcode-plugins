# Appendices digest — Pico-series C/C++ SDK book (printed pp. 660–827)

Source slice: `knowledge/slices/pp660-827.txt`. This slice starts at Appendix A; chapters 9/10 themselves are NOT in this slice — only their practical surface (CMake listings + `bi_decl` usage in Appendix A, plus board-config facts scattered through Appendix C release notes) is covered here.

## Embedded binary info (10.x) — as evidenced in this slice

Every Appendix A example embeds binary info so `picotool` can describe the binary:
- **CMake side**: `add_executable(...)` + `target_link_libraries(<t> pico_stdlib [hardware_uart|hardware_i2c|hardware_spi|hardware_adc|hardware_pio|onewire_library])` + `pico_add_extra_outputs(<t>)` (UF2/BIN/HEX/MAP) + `example_auto_set_url(<t>)` (pico-examples helper that sets the program URL from the git repo; the comment "# add url via pico_set_program_url" marks where a hand-rolled project would call `pico_set_program_url()` directly).
- **stdio selection in CMake**: `pico_enable_stdio_usb(<t> 1)` and `pico_enable_stdio_uart(<t> 1)` — e.g. LCD-TTL example enables both (USB for stdio, uart1 for the backpack).
- **`bi_decl(...)` forms used in the examples**:
  - `bi_program_description("...")` — human-readable program description (picotool info).
  - `bi_program_name("...")` — explicit program name.
  - `bi_1pin_with_name(ADC_PIN, "ADC input pin")`, `bi_1pin_with_name(PICO_DEFAULT_SPI_CSN_PIN, "SPI CS")` — named pin (no function).
  - `bi_1pin_with_func(UART_TX_PIN, UART_FUNCSEL_NUM(UART_ID, UART_TX_PIN))` — pin with GPIO function.
  - `bi_2pins_with_func(SDA, SCL, GPIO_FUNC_I2C)` / `bi_3pins_with_func(RX, TX, SCK, GPIO_FUNC_SPI)` / `bi_4pins_with_func(RX, TX, SCK, CSN, GPIO_FUNC_SPI)` — pin groups.
- The 2.x SDK splits this into `pico_standard_binary_info` (new lib, split out of `pico_standard_link`, included by default; adds the "common" binary info items). `pico_binary_info` supports >32 GPIOs via `PICO_BINARY_INFO_USE_PINS_64=1` (defaulted per-board); `bi_Xpins_with_names()` handle unordered pin lists (fixed in 2.1.0).

## Board configuration (ch 9) — facts present in this slice

- `PICO_BOARD=<name>` selects a board header; 2.0+ board headers may set `PICO_PLATFORM` themselves (most boards are exclusively RP2040 or RP2350). Generic `rp2350` maps to `PICO_DEFAULT_RP2350_PLATFORM` (env/CMake).
- Board headers define `PICO_DEFAULT_*` pins (UART, SPI, I2C, WS2812, LED). Missing defaults are allowed: SDK compiles but warns, and examples `#ifdef`/`#warning` around `spi_default`, `PICO_DEFAULT_SPI_*`, `i2c_default`, `PICO_DEFAULT_LED_PIN`.
- `PICO_BOARD_HEADER_DIRS` points at custom headers; since 1.5.1 it honors the latest env value.
- `PICO_FLASH_SIZE_BYTES` and `PICO_CYW43_SUPPORTED` can be set in CMake and correctly affect compiled code (2.1.0). Since 2.0, `PICO_BOARD=pico_w` needs no special CMake board file — CYW43 Wi-Fi support is declared in the board header.
- 2.2.0 reworked board-header→CMake plumbing: prefer `pico_cmake_set(var, value)` / `pico_cmake_set_default(var, value)` over the old `// pico_cmake_set var = value` comment form (comments caused confusion). 2.3.0 also searches nested (included) board headers for `pico_board_cmake_set()`.
- Clock-related board defines: `XOSC_HZ`/`XOSC_KHZ`, `SYS_CLK_HZ/KHZ/MHZ`, `USB_CLK_*`, `PLL_SYS_REFDIV`/`PLL_USB_REFDIV` (2.0 deprecated `PLL_COMMON_REFDIV`), `PLL_SYS_VCO_FREQ_HZ` + `PLL_SYS_POSTDIV1/2` (KHZ variants pre-2.0), `PICO_PLL_VCO_MIN/MAX_FREQ_HZ`. 2.1.1: `SYS_CLK_MHZ=200` legal on RP2040 (vreg auto-raised), `PICO_USE_FASTEST_SUPPORTED_CLOCK=1`.
- 2.3.0 board defines for PSRAM: `PICO_PSRAM_CS_PIN`, `PICO_PSRAM_SIZE_BYTES`, `PICO_AUTO_DETECT_PSRAM_SIZE`; CYW43 side-band pins: `CYW43_WL_GPIO_LED_PIN`/`_VBUS_PIN`/`_SMPS_PIN` (2.2.0).

## Appendix A topics

| Topic | Bus | Key SDK APIs / patterns | Wiring notes |
|---|---|---|---|
| 7-segment LED | GPIO | `gpio_init/set_dir`, `gpio_set_outover(GPIO_OVERRIDE_INVERT)`, `gpio_set_mask/clr_mask` with `bits[digit] << FIRST_GPIO`, internal pull-up button (`gpio_pull_up`) | Segments on GP2..GP8, ~68Ω resistor/segment, common-anode → pull low to light; button GP9→GND |
| DHT-11/22/AM2302 | GPIO bit-bang (custom 1-wire-ish protocol) | `gpio_set_dir` toggle out/in, poll `gpio_get` with `sleep_us(1)` timing loop (MAX_TIMINGS 85), 5-byte checksum verify | Data on GP15 + 10kΩ pull-up to VCC; one reading per ~2 s; pin 3 unused |
| 16x2 LCD (Adafruit TTL backpack) | UART (uart1) | `uart_init` 9600, `uart_write_blocking`; all commands prefixed 0xFE (`lcd_write`); splash saved to backpack EEPROM; RGB backlight via `sin` rainbow | Backpack RX on GP8, VCC 3.3V (or VBUS 5V for brightness — then no other connections, logic levels change); 5V display is brighter |
| Analog microphone (ICS-40180) | ADC | `adc_init`, `adc_gpio_init(GP26)`, `adc_select_input(0)`, `adc_read()`, convert `raw * 3.3/4095` (12-bit); companion Python plot script | AOUT→GP26/ADC0; op-amp adds 0.5*Vcc bias; never feed analog >3.3V into ADC; ADC_VREF on pin 35; ENOB 8.7 bits |
| BME280 temp/hum/press | SPI (spi0, 0.5 MHz) | `spi_init`, `spi_read_blocking(spi_default, 0, buf, len)`, MSB-first regs; `READ_BIT 0x80`; read compensation params (0x88, 0xE1) at startup, Bosch compensation routines; CS active-low driven high before init | MISO→GP16, CS→GP17, SCK→GP18, MOSI→GP19; 3.3V only (level shifter for 5V boards); chip ID reg 0xD0 = 0x60 |
| MPU9250 accel/gyro | SPI (spi0) | Same SPI register pattern, polling; INT pin optional | SPI0 default pins; raw data only, needs calibration |
| MPU6050 accel/gyro | I2C (i2c0) | `i2c_write_blocking(addr, {reg}, 1, true)` (nostop=true keeps bus) then `i2c_read_blocking`; auto-incrementing regs: accel 0x3B, gyro 0x43, temp 0x41; wake via 0x6B=0x00 | Default addr 0x68; SDA GP4 / SCL GP5; most boards tolerate 3.3–5V |
| 16x2 LCD1602 + I2C adapter (PCF8574) | I2C (i2c0) | i2c register/write pattern to backpack | SDA GP4/SCL GP5; 5V displays need level shifters on SDA/SCL; works dim at 3.3V |
| BMP280 temp/press | I2C (i2c0) | Normal mode (continuous measure/standby cycle); compensation dig params like BME280 | SDA GP4/SCL GP5; max supply 3.6V (breakouts usually regulated); 0x76/0x77 addr |
| LIS3DH accel+temp | I2C (i2c0) | CTRL_REG4 ODR/FS bits, BDU=1, TEMP_CFG_REG ADC_EN=1; temp via ADC3; ±2g, 4 mg sensitivity | Adafruit board VIN/GND/SDA/SCL; no offset elimination in hardware |
| MCP9808 temp | I2C (i2c0) | Set upper/lower/critical limit registers; alert flags checked each read; CONFIG register alerts | Powered from VSYS; 1 s polling |
| MMA8451 accel | I2C (i2c0) | Range/precision tradeoff registers; offset-correction registers | Powered from VSYS |
| MPL3115A2 altimeter | I2C (i2c0) + INT1 | FIFO mode: 32-sample FIFO overflow → interrupt → read & average; bit-math for 12-bit signed 8.4 fixed-point values | INT1 on a GPIO; 1.6–3.6V supply; does on-board compensation (unlike BMP family) |
| SSD1306 OLED 128x32/64 | I2C (i2c0, 400 kHz) | Command set: control byte per transfer after slave addr (0x3C); horizontal addressing mode; single 512-byte framebuffer (128 cols x 4/8 pages, 1 byte = 8 rows transposed); scrolling/invert/contrast cmds; optional RESET pin | SDA GP4/SCL GP5; set `SSD1306_HEIGHT` 32 or 64 |
| PA1010D GPS | I2C (i2c0) | Write config commands, read NMEA `$GPRMC` sentence, comma-split parser (time, lat/lon, speed, course, date...) | Needs outdoor sky view; ~15 s first fix |
| PCF8523 RTC | I2C (i2c0) | Register read/write for time | Adafruit board; 4 jumpers |
| DS18B20 1-Wire (multi-sensor) | PIO + GPIO | `onewire_library` (pico-examples): `pio_can_add_program`/`pio_add_program`/`pio_sm_init` style; ROM commands (`ow_rom.h`), DS18B20 function codes; library generates bus timings in PIO | DQ on GP15 with ~4 kΩ pull-up to 3V3(OUT); VDD→3V3, GND→GND; several sensors share the bus |
| SPI master ↔ slave (2× Pico) | SPI | Master: `spi_init(spi_default, 1 MHz)` + 4× `gpio_set_function(..., GPIO_FUNC_SPI)`; Slave: additionally `spi_set_slave(spi_default, true)`; both use `spi_write_read_blocking` full-duplex loops | MOSI 25↔21, SCLK 24↔24, GND 23↔23, CS 22↔22, MISO 21↔25 (board pins DO0/DI0/SCK0/CS0); share power; missing slave ⇒ master reads 0x00, missing master ⇒ slave idles |

Cross-cutting patterns: all I2C/SPI/ADC examples declare pins via `bi_decl` for picotool; guard with `#ifdef spi_default/i2c_default` + `#warning` for boards lacking defaults; Pico GPIO is 3.3 V only — level-shift 5 V peripherals; examples link `pico_stdlib` + one `hardware_*` lib.

## Appendix B — building the SDK API docs

```sh
git clone https://github.com/raspberrypi/pico-sdk.git --branch master
cd pico-sdk && git submodule update --init
sudo apt install doxygen
mkdir build && cd build
cmake -DPICO_EXAMPLES_PATH=../../pico-examples -DPICO_NO_PICOTOOL=1 \
      -DPICO_SDK_TESTS_ENABLED=0 -DPICO_PLATFORM=combined-docs ..
make docs
# output: pico-sdk/build/docs/doxygen/html
```
- `combined-docs` = both RP2040 + RP2350 docs; for one platform only use `-DPICO_PLATFORM=rp2040` or `rp2350` **in a fresh build dir**.
- Since SDK 2.0: the `docs` target builds docs specific to your `PICO_PLATFORM`; `combined-docs` exists just for doc builds.

## Appendix C — SDK release history

**1.0.0 (20 Jan 2021)** — Initial release.

**1.0.1 (01 Feb 2021)** — `pico_get_unique_id()`; all 4 DMA pacing timers exposed; ninja build fix; boot_stage2→app entry change (vector table at 0x10000100) requiring linker-script porting for users with cloned linker scripts.

**1.1.0 (05 Mar 2021)** — Board headers for Adafruit/Pimoroni/SparkFun (`adafruit_feather_rp2040`, `pimoroni_tiny2040`, `sparkfun_thingplus`, etc.); default SPI/I2C pin defines + WS2812 pin; `pico_bootsel_via_double_reset`; 1200-baud USB-CDC reset to BOOTSEL; picotool reset interface. *Incompat.*: `PICO_DEFAULT_UART_*` now undefined (not -1) when absent; broken `multicore_sleep_core1()` removed (use `multicore_reset_core1`).

**1.1.1 (01 Apr 2021)** — Bug fixes; board header can choose boot_stage2. **1.1.2 (07 Apr 2021)** — boot_stage2 selection fixes.

**1.2.0 (03 Jun 2021)** — TinyUSB 0.8.0→0.10.1 (submodule now tracks upstream; USB code may need changes); CMSIS core headers via `cmsis_core` (+`PICO_CMSIS_RENAME_EXCEPTIONS`); new boards (arduino_nano_rp2040_connect, pimoroni_picolipo_4mb/16mb); recursive mutexes; `mutex_enter_timeout_us`, DMA/PIO IRQ config APIs, new `hardware_exception` lib, `clock_get_hz()` returns achieved freq, `spi_init()` returns baud, GPIO hysteresis/slew/drive-strength APIs; RTOS interop groundwork (`PICO_DIVIDER_DISABLE_INTERRUPTS`, `pico/lock_core.h` injection points); boot_stage2 for AT25SF128A; substantive CMake changes (hand-rolled builds must update flags). Fixed backwards `PICO_LOWEST/HIGHEST_IRQ_PRIORITY`.

**1.3.0 (02 Nov 2021)** — TinyUSB 0.12.0 (+`suppress_tinyusb_warnings()`); 9 new boards (waveshare, pimoroni plasma/interstate75, etc.); `hardware_structs` now **generated from SVD** with `_REG_` doc comments (was hand-coded); *behavioral*: **recursive mutex support split out of `mutex_` into `recursive_mutex_` type/functions** (undoing 1.2.0 perf regression; compat via `PICO_MUTEX_ENABLE_SDK120_COMPATIBILITY=1`, slated for removal); `pico/platform.h` includable from assembler; `-Wl,max-page-size=4096`; DMA timers claim API (`dma_timer_set_fraction`); `*_get_dreq()` for i2c/spi/pwm/uart DMA; `watchdog_enable_caused_reboot()`; `puts_raw()/putchar_raw()`, `stdio_usb_connected()`, `PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS`; new `pico_usb_reset_interface` lib; `PICO_RP2040=1` defined; OUTPUT_NAME respected for .bin/.hex/.uf2; pioasm precedence fixes.

**1.3.1 (18 May 2022)** — 12 new boards (`pimoroni_badger2040`, `seeed_xiao_rp2040`, `solderparty_rp2040_stamp`, ...; renamed `garatronic_pybstick26_rp2040`); RP2040-E13 (dma_channel_abort) docs + RP2040-E14 workaround in elf2uf2 (UF2 padding); shared-IRQ re-add fix; `pwm_config_set_clkdiv_int_frac()`, `busy_wait_at_least_cycles()`; GCC 11 support; CRLF ok in pioasm.

**1.4.0 (30 Jun 2022)** — **Pico W wireless**: `cyw43_driver` + lwIP submodules; lwIP libs (`pico_lwip_core/core4/core6/netif/sixlowpan/ppp/api/snmp/http/makefsdata/iperf/smtp/sntp/mdns/netbios/tftp/mbedtls`); four `pico_cyw43_arch*` variants (`lwip_poll`, `lwip_threadsafe_background`, `lwip_sys_freertos` (needs `FREERTOS_KERNEL_PATH`), `none`); Pico W LED is on the Wi-Fi chip (`cyw43_arch_gpio_put`) and `PICO_DEFAULT_LED_PIN` doesn't exist on pico_w. GPIO "raw" IRQ handlers (`gpio_add_raw_irq_handler[_masked][_with_order_priority]`); user IRQ claim API (26–31); `sem_try_acquire`; stderr supported; zero `getchar_timeout_us` honored; stdio_usb IRQ-driven background; `get_core_num()` moved to `pico/platform.h`; `realloc()` multicore-safe; min PLL 400→750 MHz (`PICO_PLL_VCO_MIN_FREQ_MHZ` override); GCC 12.

**1.5.0 (11 Feb 2023)** — **New libs**: `pico_async_context` (poll / threadsafe_background / freertos; callbacks on one core), `pico_i2c_slave` (callback event API), `pico_mbedtls`, `pico_rand` (`get_rand_32/64/128`). `pico_cyw43_arch` rewritten on async_context (source-compatible); `cyw43_arch_wifi_connect_*` return `PICO_OK/PICO_ERROR_*`, keep retrying, BSSID variants; cyw43_driver split into `cyw43_driver`/`cyw43_driver_picow`/`pico_cyw43_driver`. newlib syscalls implemented (`gettimeofday`, `times`, `std::chrono`; all weak); `PICO_STDIO_DEADLOCK_TIMEOUT_MS`, chars-available callbacks, USB descriptor overrides; DMA sniffer APIs; TinyUSB 0.15.0 (+`TUD_OPT_RP2040_USB_DEVICE_UFRAME_FIX=1` errata E15 workaround); **Bluetooth BETA** (BTstack: `pico_btstack_ble/classic/sbc_encoder/sbc_decoder/bnep_lwip[_sys_freertos]`, `pico_btstack_run_loop_async_context/flash_bank/cyw43`, `pico_btstack_make_gatt_header`); `<nvic.h>` struct; `xxx_headers` CMake variants for every lib; spaces in SDK path; switch PICO_BOARD in existing build dir; pick up preinstalled elf2uf2/pioasm.

**1.5.1 (14 Jun 2023)** — **Bluetooth official**; `pico_flash` lib (`flash_safe_execute`, `flash_safe_execute_core_init` — required on the other core when using multicore); 1-Wire-friendly boards; DMA `dma_channel_cleanup()`; SPI config funcs now disable SPI while reconfiguring; `PICO_CLOCK_AJDUST_PERI_CLOCK_WITH_SYS_CLOCK` (sic) — peri clock can follow sys clock; non-standard crystals via `XOSC_KHZ`, `PLL_COMMON_REFDIV`, `PLL_SYS/USB_VCO_FREQ_KHZ` + POSTDIVs; unified asm syntax + `pico_default_asm[_volatile]()`; experimental Clang (`-DPICO_COMPILER=pico_arm_clang`, LLVM 14.0.0 only); BT flash bank multicore-safe, BT MAC = Wi-Fi MAC+1.

**2.0.0 (08 Aug 2024) — MAJOR: RP2350 + RISC-V + security**
- **Platforms**: `rp2350-arm-s` (Arm Secure), `rp2350-riscv` join `rp2040` (default) and `host`; `PICO_BOARD` can set `PICO_PLATFORM`; generic `rp2350` → `PICO_DEFAULT_RP2350_PLATFORM`. No Arm Non-Secure-under-Secure support yet. **Delete and recreate all build dirs when upgrading.**
- **Security / code signing**: RP2350 bootrom supports signed images + related security features; SDK builds signed images in CMake; only applies to security-locked chips; image hashing for integrity available regardless.
- **~37 new boards** (pico2, pimoroni/tiny2350 & pico_plus2, sparkfun promicro_rp2350, 4D Systems gen4_*, switchscience, etc.).
- **New libraries**: `hardware_boot_lock`, `hardware_dcp` (Arm double-coprocessor), `hardware_hazard3` (RISC-V ext), `hardware_powman`, `hardware_rcp`, `hardware_riscv_platform_timer`, `hardware_sha256`, `hardware_ticks` (RP2040 gets watchdog-backed TICK_WATCHDOG), `pico_aon_timer` (RTC on RP2040 / powman on RP2350), `pico_atomic` (C11 atomics; spinlock on RP2040, CPU atomics on RP2350), `pico_boot_lock` (bootrom resource locks, `PICO_BOOTROM_LOCKING_ENABLED`), `pico_clib_interface` (newlib full; picolibc & llvm-libc preview), `pico_crt0` (early startup + linker scripts; flash size from board header; **new linker scripts incl. required "embedded block" for RP2350 boot; `__HeapLimit` = end of RAM**), `pico_cxx_options`, `pico_platform_compiler/panic/sections` (split from pico_platform), `pico_runtime_init` (per-initializer `PICO_RUNTIME_INIT_FOO` / `runtime_init_foo()` / `PICO_RUNTIME_SKIP_INIT_FOO` / `PICO_RUNTIME_NO_INIT_FOO`), `pico_sha256`, `pico_standard_binary_info`.
- **Library changes**: all hardware libs support RP2350B >32 GPIOs (+ `*64()` gpio/irq mask variants, `gpio_get_all64/put_all64`); GPIO coprocessor used on Arm RP2350 (`PICO_USE_GPIO_COPROCESSOR`); `PARAM_ASSERTIONS_ENABLED_<LIB>` renamed to `PARAM_ASSERTIONS_ENABLED_HARDWARE_<LIB>` (old names still work); `clock_index`→`clock_num_t`/`clock_handle_t`; `gpio_function`→`gpio_function_t`; `NUM_TIMERS`→`NUM_ALARMS`; RP2350 sys clock default 150 MHz; `set_sys_clock_hz()`; RP2350 has **no SIO hardware divider** (software `hardware_divider`); PIO: `PICO_PIO_VERSION`, `pio_claim_free_sm_and_add_program[_for_gpio_range]()`, per-instance `*_NUM()/`*_INSTANCE()` macros; PWM gains 2 IRQs (`pwm_set_irq0/1_enabled`, `pwm_irqn_*`); hardware_rtc **RP2040 only** (RP2350 lacks RTC; use `pico_aon_timer`/powman); spinlocks → `hardware_sync_spin_lock`, and RP2350 uses **software spin locks by default** due to errata RP2350-E2 (`PICO_USE_SW_SPIN_LOCKS=0` to revert); alarm pools rewritten (linked list, lower overhead); **`fire_if_past` now always fires asynchronously** (no sync call); Segger RTT stdio; `stdio_flush()`; TinyUSB 0.17.0-WIP (`bsp/board.h`→`board_api.h` with redirect); lwIP 2.2.0; mbedtls 2.28.8 (+RP2350 hw SHA256 via `MBEDTLS_SHA256_ALT`); BTstack 1.6.1; cyw43 WPA3 (`CYW43_AUTH_WPA3_*`); pioasm supports full RP2350 PIO instruction set; **FreeRTOS**: use raspberrypi/FreeRTOS-Kernel (RP2040 + RP2350 Arm NTZ + RISC-V; SMP & non-SMP; `configNUMBER_OF_CORES` replaces `configNUM_CORES`; fixed rare RP2040 deadlock — don't disable `configSUPPORT_PICO_SYNC_INTEROP`).
- **Backwards incompatibilities (2.0.0)**:
  - CMake libs renamed: `boot_picobin`→`boot_picobin_headers`, `boot_picoboot`→`boot_picoboot_headers`, `boot_uf2`→`boot_uf2_headers`, `pico_base`→`pico_base_headers`.
  - `pico/error.h`: `PICO_ERROR_GENERIC` = -1, `PICO_ERROR_TIMEOUT` = -2 (**swapped**).
  - `pico/stdlib.h` no longer declares `set_sys_clock_*` — include `hardware/clocks.h`.
  - `clock_index` and `gpio_function` enums removed (use `clock_num_t`, `gpio_function_t`).
  - `NUM_TIMERS` renamed `NUM_ALARMS`; `check_timeout_fn` signature gained a param; `alarm_pool_add_alarm_at_force_in_context` == `alarm_pool_add_alarm_at` now.
  - Custom linker scripts must be updated (embedded block; `__HeapLimit` semantics).
  - **Major CMake changes** — hand-rolled non-CMake builds need extensive rework; all SDK headers are now "system" includes; PICO_* vars from environment are latched after first configure (re-running cmake won't pick up env changes); **elf2uf2 replaced by picotool** (built as part of build if absent); Bazel build supported (community).
- Divmod result type `divmod_result_t`; float/double: RP2350 uses VFP (float) and DCP (double) with fast funcs (`fdiv_fast`, `sqrt_fast`, etc.).

**2.1.0 (25 Nov 2024) — Pico 2 W**
- New boards incl. `pico2_w`, `adafruit_feather_rp2350`, `pimoroni_pico_plus2_w_rp2350`, `sparkfun_thingplus_rp2350`; RP2350 A0/A1 silicon dropped.
- **clkdiv API renames** (old names kept): `*_set_clkdiv_int_frac` → `*_set_clkdiv_int_frac8` (int part now uint32); **float clkdiv rounding changed** from truncation to round-nearest (`PICO_CLKDIV_ROUND_NEAREST=0` to restore; per-lib overrides `PICO_ADC/PIO/PWM/CLOCK_GPIO_CLKDIV_ROUND_NEAREST`); `clock_gpio_init_int_frac16()` for RP2350 16-bit frac; typo fixed `PICO_CLOCK_AJDUST_`→`PICO_CLOCK_ADJUST_` (old supported); `interp_add_accumulater`→`interp_add_accumulator` (old supported).
- New libs: `boot_bootrom_headers`, `hardware_xip_cache` (invalidate RP2040; invalidate/clean/pin RP2350).
- `i2c_read/write_burst_blocking`; `pio_sm_set_pins64` etc.; `timer_hardware_alarm_get_irq_num` (2.0 name was wrong); `aon_timer_*_calendar` variants (preferred on RP2040); `datetime_to_tm`/`tm_to_datetime`, weak `pico_localtime_r`/`pico_mktime`; bootrom wrappers use `flash_safe_execute`; TinyUSB 0.17.0; `.hex` output restored (lost in 2.0.0); boot_stage2 reproducible; Bazel on Pi OS + Wi-Fi preview; new examples (bi_ptr-configurable blink, i2c burst slave, picow_http_client(+verify), universal binaries).

**2.1.1 (18 Feb 2025)**
- ~20 new boards (mostly Waveshare RP2350, sparkfun_iotnode_lorawan_rp2350). `PICO_XOSC_STARTUP_DELAY_MULTIPLIER` default 1→**6** (6 ms crystal stabilization). **RP2040 certified at 200 MHz** at ≥1.15 V vreg — set `SYS_CLK_MHZ=200` (voltage auto-raised) or `PICO_USE_FASTEST_SUPPORTED_CLOCK=1`.
- `irq_has_handler()`, `enable/disable_interrupts()`, `multicore_lockout_victim_deinit()`, `pico_sha256_cleanup()`, `rom_data_lookup_inline()`, `SYS_CLK_VREG_VOLTAGE_AUTO_ADJUST`; pico_float pico_dcp variant now uses `-msoft-float`; UART stdio CDC buffer size overrides; TinyUSB 0.18.0; BTstack 1.6.2 (license covers Pico 2 W/WH/RM2); **FreeRTOS RP2350 support upstreamed** to FreeRTOS/FreeRTOS-Kernel (use main branch + submodules; update `FreeRTOS_Kernel_import.cmake`); GCC 14 + LLVM 19; multiple .pio files in `pico_generate_pio_header()`; examples: picow_mqtt_client, uart_pio_dma, dev_multi_cdc.

**2.2.0 (29 Jul 2025)**
- New boards (~14): `adafruit_fruit_jam`, `olimex_rp2350_xl/xxl`, `sparkfun_xrp_controller`, `weact_studio_rp2350b_core`, `wiznet_w5100s_evb_pico2`, ...
- **Encrypted (self-decrypting) binaries** via `pico_encrypt_binary` in CMake: embedded bootloader decrypts app into SRAM; choose hardened (side-channel resistant) or faster Mbed TLS stage. **Breaking**: `pico_encrypt_binary` now *requires* IVFILE in addition to AESFILE (older call → CMake error). Warning added when using the provided example encryption keys.
- **Wi-Fi firmware partitioning** (`pico_use_wifi_firmware_partition`): Wi-Fi blob as a separate UF2 on RP2350 boards (Pico 2 W) — smaller main UF2, blob not re-flashed every upload.
- **New lib `pico_status_led`**: `status_led_init/deinit/supported/set_state/get_state` (handles Pico W/2 W LED-behind-WiFi-chip), `colored_status_led_*` (WS2812), `status_led_via_colored_state()`; no-op on host.
- DMA: RP2350 address-update modes surfaced (`channel_config_set_read/write_address_update_type`; `channel_config_set_*_increment` now also clear the increment_by_two/decrement mode bit), `dma_encode_transfer_count*` helpers; docs clarify 4-bit mode / 28-bit count on RP2350 vs 32-bit on RP2040.
- IRQ: `PICO_MINIMAL_STORED_VECTOR_TABLE`, `PICO_NUM_IRQ_HANDLERS` (size savings); M33 exception stubs (weak); interrupts re-enabled at runtime init. `flash_start_xip()` for no_flash binaries; flash funcs preserve QSPI pad state. `watchdog_get_time_remaining_ms()` fixed (was returning µs). aon_timer DST bug (±1 h) fixed.
- `pico_bootrom`: `rom_pick_ab_partition_during_update` (**dev name `rom_pick_ab_update_partition` dropped — no back-compat**).
- BTstack flash storage moved back one sector (last sector reserved for RP2350-E10 workaround). cyw43-driver 1.1.0 (**breaks GCC 6/7 — use newer compiler for Wi-Fi/BT**); lwIP 2.2.1; **Mbed TLS 3.6.1**.
- `PICO_RUNTIME_SKIP_POST_CLOCK_RESETS` renamed `PICO_RUNTIME_SKIP_INIT_POST_CLOCK_RESETS` (**backwards-incompatible**). pico_crt0: `PICO_CRT0_NEAR_CALLS`, `PICO_CRT0_NO_RESET_SECTION`, `PICO_CRT0_INCLUDE_PICOBIN_VECTOR_TABLE/ENTRY_POINT_ITEM`, `PICO_CRT0_ALLOCATE_SPACERS` (.stack/.heap allocatable by default). stdio_usb co-existence with app-driven TinyUSB (`PICO_STDIO_USB_ENABLE_IRQ_BACKGROUND_TASK/_ENABLE_TINYUSB_INIT/_USE_DEFAULT_DESCRIPTORS`, `stdio_usb_call_chars_available_callback`).
- CMake: `pico_ensure_load_map` (picotool seal adds LOAD_MAP even unsigned), `pico_check_linker_script()` warning, `pico_package_uf2_output` 2nd arg optional, Ninja cleans BIN/UF2/DIS/HEX properly; GCC 15, Clang 20.1; Bazel 8.1.0 + PICO_TINYUSB_CONFIG.
- Examples: hello_encrypted[_mbedtls], uart_boot, partition_info, hello_freertos_static_allocation, picow_ota_update, status_blink/color_blink; renamed `hello_freertos1/2`→`hello_freertos_one_core/two_cores`.

**2.3.0 (03 Jul 2026)**
- New boards: `debug_probe`, `raspberry_pi_pi500_rp2040`, vcc-gnd yd-rp2040 variants, waveshare_rp2350_pizero, weact cores...; many boards updated to declare PSRAM constants; `seeed_xiao_rp2350` flash corrected 4 MB→2 MB.
- **XIP cache as SRAM (RP2350)**: `pico_use_xip_cache_as_ram()` + `__in_xip_ram` attribute + `pico_set_time_critical_placement()`/`pico_set_not_in_flash_placement()`.
- **Linker script modularisation**: section_*.incl files, `pico_add_linker_script_override_path()`, `pico_set_linker_script_var()`; linker files are build dependencies now. *Bazel breaking*: `PICO_DEFAULT_LINKER_SCRIPT` targets moved pico_crt0→pico_standard_link.
- **New libraries**: `hardware_psram` (auto-init from OTP/board defines; `psram_check_address`, `psram_or_malloc/psram_or_free`); `pico_low_power` (Sleep/Dormant/RP2350 Pstate; `low_power_sleep_for_ms`, `low_power_dormant_for_ms`, `low_power_pstate_for_ms`; GPIO low-leakage excludes; `__persistent_data()`); `pico_thread_local` (per_thread default / global / none; FreeRTOS via `configUSE_PICOLIBC_TLS=1`); `pico_usb_reset` (split from stdio_usb; defines renamed `PICO_STDIO_USB_ENABLE_RESET_*`→`PICO_ENABLE_USB_RESET_*` with aliases).
- `clock_configure_mhz()` (avoids 64-bit div code); `PICO_ALWAYS_INCLUDE_FLASH_ID_FUNCTIONS` (MAC generation in no_flash binaries); `PICO_MAX_SHARED_IRQ_HANDLERS` default 4→6 with stdio_usb; `spi_get_instance()`; RP2350-E30 workaround in `rom_reboot` (delay 0→1 ms); `PICO_BOOTROM_WORKAROUND_RP2350_A2_ACTIVITY_LED_BUG`; float/double fixups (saturation of float2fix etc.; `PICO_FLOAT_HAS_*`/`PICO_DOUBLE_HAS_*` feature macros); **C++ static init now thread/multicore/IRQ-safe** (`PICO_CXX_THREAD_SAFE_STATIC_INIT`, default 1 with pico_multicore); `queue_init` returns bool; pico_status_led WS2812 reset-delay handling (`PICO_COLORED_STATUS_LED_RESET_DELAY_US` default 50 µs, alarm-based throttling); `PICO_SYNC_RP2350_SPINLOCK_WORKAROUND` (spin-lock SEV breaking WFE sleeps).
- BTstack 1.6.2→1.8.2 (LE security defaults tightened: 16-byte min key, Secure Connections Only, SSP auto-accept off; LE Audio, HCI Core 6.2). Mbed TLS 3.6.2→3.6.6 (CVE-2026-25833/25834/25835 fixes; entropy now /dev/random).
- CMake: GCC 15 + LLVM 21; `gcc-riscv32-pico-elf` preferred RISC-V toolchain (`-mcpu=hazard3-rp2350`); **hard-float ABI** on RP2350 via `PICO_HARD_FLOAT_ABI=1`; auto-detect GCC-vs-Clang and newlib-vs-picolibc (no more `PICO_COMPILER`/`PICO_CLIB` needed); `--specs=nosys.specs` removed; **`PICO_DEFAULT_XXX_IMPL` now expect bare suffix** (custom non-prefixed lib names must be renamed); GCC 6 builds fixed.
- pioasm: constexpr C++ output, richer JSON (+schema), `--version`. Examples: big low_power section, bluetooth/ tree (renamed from pico_w/bt, `picow_bt_example_` prefix dropped), INA2xx power monitors, gps_uart, ssd1309_spi, picow_ntp_system_time, picow_router_solicit.

**2.3.1 (04 Sep 2026)** (latest in book)
- New boards: `adafruit_metro_rp2350`, `cytron_motion_2350_pro`, `pimoroni_badger2350/presto/tufty2040/tufty2350/yukon/tinyfx...`, `waveshare_core2350b`, etc.
- **pico_time/alarm-pool race bugs re-vetted end-to-end** (recurring theme across releases); RP2350 busy-wait-instead-of-sleep sync fixes; FreeRTOS interop tests extended (some races traced to the FreeRTOS ports themselves).
- **Rename**: `PICO_SPIN_LOCK_UNLOCK_CAUSES_SEV` → `PICO_EXCLUSIVE_ACCESS_SETS_OWN_EVENT`; new `PICO_SYNC_EXCLUSIVE_ACCESS_EVENT_WORKAROUND`; RTOS defines `PICO_TIME_USE_SLEEP_NOTIFIER`, `LOCK_INTERNAL_SPIN_UNLOCK_WITH_NOTIFY_WAKES_ALL` (defaults changed: SDK now generates extra wakeups unless RTOS declares full wake contract).
- `irq_is_pending()`; `PICO_XOSC_FREQ_RANGE_MAX`; async_context freertos SMP init pinned to caller core; `cyw43_arch_deinit→init` under FreeRTOS fixed.
- **`__time_critical_func` no longer implicitly `__no_inline`** (2.3.0 added it, reverted in 2.3.1 as it changed timing for nested time-critical calls); use `__no_inline_time_critical_func` instead. `PICO_PLATFORM_STRING` set by build.
- BTstack bumped past 1.8.2 (fixes cyw43 sync-transport regression; CTKD key-reversal fix). TinyUSB NOT updated here (planned 2.3.2; latest upstream usable via `PICO_TINYUSB_PATH`).
- Build: GCC 15.3.1, Arm Toolchain 22.1.0; fixed 40 KiB RAM library pull for some build types; `.got` sections emitted; `-ftls-model=local-exec` by default; `-mstrict-align` on RISC-V (`PICO_NO_STRICT_ALIGN=1` to disable); `PICO_HARD_FLOAT_ABI=1` on RP2040 now warns (not errors); Bazel brought to CMake parity.

**Documentation release history** (book changelog): initial 21 Jan 2021; periodic typos; 03 Mar 2023 (1.5.0), 14 Jun 2023 (1.5.1 + BT docs); 02 Feb 2024 (Pi 5); 02 May 2024 (API level docs); 15 Oct / 25 Nov / 05 Dec 2024 (2.0/2.1 + Pico 2 W); 20 Feb 2025 (2.1.1 + 200 MHz); 29 Jul 2025 (2.2.0 + CMake function docs + signed/encrypted binaries + pioasm IRQ flags); 03 Jul 2026 (2.3.0); 10 Sep 2026 (2.3.1).

## Upgrade landmines (quick index)

1. **2.0.0**: delete build dirs; lib renames (`pico_base`→`pico_base_headers`, `boot_*`→`boot_*_headers`); `PICO_ERROR_GENERIC`/`PICO_ERROR_TIMEOUT` values swapped (-1/-2); `set_sys_clock_*` out of `pico/stdlib.h`; `clock_index`/`gpio_function`/`NUM_TIMERS` enums gone; linker scripts changed (embedded block); elf2uf2→picotool; environment PICO_* latched after first configure.
2. **1.3.0**: recursive-mutex API split (`PICO_MUTEX_ENABLE_SDK120_COMPATIBILITY=1` temp shim).
3. **2.1.0**: clkdiv rounding now nearest (opt out via `PICO_CLKDIV_ROUND_NEAREST=0`); clkdiv names gain `8`/`4` suffixes (old names kept).
4. **2.2.0**: `pico_encrypt_binary` needs IVFILE; `PICO_RUNTIME_SKIP_POST_CLOCK_RESETS` renamed; cyw43-driver 1.1.0 needs GCC ≥8; `rom_pick_ab_update_partition` dev name dropped.
5. **2.3.0**: `PICO_RUNTIME_SKIP_INIT_POST_CLOCK_RESETS` (from 2.2); `PICO_DEFAULT_XXX_IMPL` bare-suffix values; Bazel linker-script target move.
6. **2.3.1**: `PICO_SPIN_LOCK_UNLOCK_CAUSES_SEV` renamed; `__time_critical_func` inline behavior reverted; `PICO_CXX_THREAD_SAFE_STATIC_INIT` may change static-init timing (multicore-safe now).
7. **1.4.0**: Pico W LED not a plain GPIO (`cyw43_arch_gpio_put`); min PLL 750 MHz (override to 400).
8. **1.1.0**: `PICO_DEFAULT_UART_*` undefined-instead-of--1; `multicore_sleep_core1()` removed.
