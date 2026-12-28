# Pico SDK Hardware APIs, part 1: adc, base, boot_lock, claim, clocks, divider (book pp. 86–123)

Source: Raspberry Pi Pico-series C/C++ SDK book, §5.1.1–5.1.6. All functions listed live in `hardware/<lib>` headers
(e.g. `#include "hardware/adc.h"`). Everything below is per the printed docs; extraction artifacts normalized.

## hardware_adc

### Purpose / when to reach for it
Single on-chip SAR ADC shared by all analog inputs. Blocking one-shot reads, free-running mode, FIFO + IRQ/DMA streaming.

### Key API
```c
void adc_init(void);                                   // init ADC HW (enables clock etc.)
static void adc_gpio_init(uint gpio);                  // GPIO 26-29 (or 40-47): disables all digital functions (high-Z, no pulls)
static void adc_select_input(uint input);              // mux select
static uint adc_get_selected_input(void);              // current channel
static uint16_t adc_read(void);                        // single conversion; BLOCKS until done
static void adc_run(bool run);                         // free-running sampling mode on/off
static void adc_set_clkdiv(float clkdiv);              // sample period = (1 + div) cycles; 0 = back-to-back
static void adc_set_round_robin(uint input_mask);      // bitmask of inputs to cycle through; 0 disables
static void adc_set_temp_sensor_enabled(bool enable);  // power temp sensor on/off
static void adc_fifo_setup(bool en, bool dreq_en, uint16_t dreq_thresh, bool err_in_fifo, bool byte_shift);
static bool adc_fifo_is_empty(void);
static uint8_t adc_fifo_get_level(void);               // entries currently in FIFO
static uint16_t adc_fifo_get(void);                    // pop one result (no wait)
static uint16_t adc_fifo_get_blocking(void);           // blocks until data present
static void adc_fifo_drain(void);                      // waits for in-flight conversion, discards results
static void adc_irq_set_enabled(bool enabled);         // ADC IRQ (threshold = dreq_thresh)
```

### Constants / conversions that matter
- ADC is 12-bit → raw range 0..4095. Voltage conversion: `const float conversion_factor = 3.3f / (1 << 12);` (assumes ADC_VREF = 3.3 V).
- Max rate: 500 kS/s, clocked from an independent 48 MHz clock (clk_adc, default from USB PLL).
- Temperature sensor: `T = 27 - (ADC_Voltage - 0.706)/0.001721` °C (approximate).
- ENOB: RP2040 8.7 bit, RP2350 9.2 bit.

### Input map
- RP2040 / RP2350A (QFN-60): inputs 0–3 = GPIO 26–29; input 4 = temp sensor.
- RP2350B (QFN-80): inputs 0–7 = GPIO 40–47; input 8 = temp sensor. (`adc_gpio_init` doc says 40–48 inclusive; the mux description says GPIO 40–47 — treat 40–47 as the usable ADC inputs.)
- `adc_set_round_robin` mask: 0..0x1f (RP2040/QFN-60, bits 0–4 incl. temp sensor) vs 0..0xff (QFN-80, bits 0–7 + temp on bit 8… doc text says "0..0xff" for GPIO 40–47 plus temp).

### Gotchas
- FIFO is 8 samples deep; if full, new results are silently DROPPED.
- `adc_fifo_setup(err_in_fifo=true)` puts the per-sample error flag in bit 15 (so readings get an extra high bit).
- `byte_shift=true` shifts FIFO contents to 1 byte per sample so DMA can target byte buffers.
- `adc_set_clkdiv`: any period < 96 cycles is clamped to 96 (one conversion takes 96 clk_adc cycles).
- Round robin advances to the *next* input after each read starting from the selected one.
- `adc_read()` blocks; in free-running mode prefer FIFO/IRQ/DMA instead.
- Pattern: call `adc_init()` once, `adc_gpio_init(gpio)` per pin (must, to kill digital functions), then `adc_select_input()`.

## hardware_base

### Purpose / when to reach for it
Low-level MMIO register types and atomic set/clear/xor helpers; included by default by every other hardware library.
You almost never include it explicitly, but you use `io_rw_32 *` and `hw_set_bits` everywhere.

### Key API
```c
static __force_inline void hw_set_bits(io_rw_32 *addr, uint32_t mask);    // atomic OR bits to 1
static __force_inline void hw_clear_bits(io_rw_32 *addr, uint32_t mask);  // atomic AND-clear to 0
static __force_inline void hw_xor_bits(io_rw_32 *addr, uint32_t mask);    // atomic flip
static __force_inline void hw_write_masked(io_rw_32 *addr, uint32_t values, uint32_t write_mask); // masked field write
```
Struct-level aliases: given `dma_hw_t *dma_hw`, use `hw_set_alias(x)`, `hw_clear_alias(x)`, `hw_xor_alias(x)` to get an
atomic alias of the whole struct, e.g. `hw_set_alias(dma_hw)->inte1 = 0x80;` sets only bit 7 of INTE1.

### Types
Register typedef = `io_` + access + width: access ∈ {`ro_` read-only, `rw_` read-write, `wo_` write-only}, width ∈ {`8`,`16`,`32`}.
E.g. `io_rw_32 *some_reg` — always used as a pointer; `io_wo_` cannot actually be enforced via C.

### Gotchas
- RP2 hardware aliases each register so bit set/clear/xor are single atomic bus ops → safe across both cores without locks.
- `hw_write_masked` is safe for concurrent writes to *different* bits of a register, but concurrent access to the *same* bits is still unsafe.

## hardware_boot_lock

### Purpose / when to reach for it
Helpers for locking/unlocking hardware boot locks (RP2350 boot-stage locks). This slice contains only the section
heading — no API details were covered on pp. 86–123. Consult the datasheet or a later slice before using.

## hardware_claim

### Purpose / when to reach for it
Multi-core-safe, cooperative bit-set management of hardware resources. Usually called by higher-level claim APIs
(PIO SM claims, PWM slice claims, etc.); use directly when you keep your own resource bitmaps or want a global init mutex.

### Key API
```c
void hw_claim_or_assert(uint8_t *bits, uint bit_index, const char *message); // claim; PANICS if already claimed
int  hw_claim_unused_from_range(uint8_t *bits, bool required, uint bit_lsb, uint bit_msb, const char *message);
     // atomically claim a free bit in [bit_lsb, bit_msb]; returns index, or -1 if none free and required==false
bool hw_is_claimed(const uint8_t *bits, uint bit_index);  // point-in-time check only
void hw_claim_clear(uint8_t *bits, uint bit_index);       // unclaim
uint32_t hw_claim_lock(void);    // acquire global runtime mutex; returns token
void hw_claim_unlock(uint32_t token); // release; MUST be same core as the lock()
```

### Gotchas
- `bits` is an array of bytes, 8 resources per byte; bit_index is a global index into that array.
- Panic `message` may contain one printf `%d` for the bit index.
- `hw_claim_lock()` uses a spin lock internally: it DISABLES INTERRUPTS on the calling core, and DEADLOCKS if that core already holds it. Do not nest; do not call from an ISR if the ISR's core might already hold it.
- All `hw_claim_*` resource calls take the lock automatically; `hw_claim_lock()` is exposed for guarding your own init code.

## hardware_clocks

### Purpose / when to reach for it
Configure the clock tree: clk_sys/clk_ref/clk_peri/clk_usb/clk_adc/clk_rtc(RP2040)/clk_hstx(RP2350)/clk_gpout0-3,
PLL-based sys clock changes, GPOUT clock outputs, frequency measurement, resus.

### Key API
```c
bool clock_configure(clock_handle_t clock, uint32_t src, uint32_t auxsrc, uint32_t src_freq, uint32_t freq);
     // picks divider to reach exact-or-next-higher achievable freq (<= src_freq); returns false if freq > src_freq
bool clock_configure_mhz(clock_handle_t clock, uint32_t src, uint32_t auxsrc, uint32_t src_freq_mhz, uint32_t freq_mhz);
     // 1 MHz accuracy only, but avoids 64-bit division → smaller code
void clock_configure_undivided(clock_handle_t clock, uint32_t src, uint32_t auxsrc, uint32_t src_freq);
void clock_configure_int_divider(clock_handle_t clock, uint32_t src, uint32_t auxsrc, uint32_t src_freq, uint32_t int_divider);
void clock_stop(clock_handle_t clock);
uint32_t clock_get_hz(clock_handle_t clock);          // tracked freq in Hz (software-tracked, not measured)
void clock_set_reported_hz(clock_handle_t clock, uint hz); // lie to clock_get_hz without touching HW
uint32_t frequency_count_khz(uint src);               // measure via FC0 freq counter, ±1 kHz
static float frequency_count_mhz(uint src);
void clocks_enable_resus(resus_callback_t cb);        // auto-restart clk_sys if it dies; calls cb on event
void clock_gpio_init(uint gpio, uint src, float div); // clock output on GPOUT pin
void clock_gpio_init_int_frac16(uint gpio, uint src, uint32_t div_int, uint16_t div_frac16);
static void clock_gpio_init_int_frac8(uint gpio, uint src, uint32_t div_int, uint8_t div_frac8);
bool clock_configure_gpin(clock_handle_t clock, uint gpio, uint32_t src_freq, uint32_t freq); // clock FROM GPIO input
void set_sys_clock_48mhz(void);                       // clk_sys & clk_peri to 48 MHz
void set_sys_clock_pll(uint32_t vco_freq, uint post_div1, uint post_div2);
bool check_sys_clock_hz(uint32_t freq_hz, uint *vco_freq_out, uint *post_div1_out, uint *post_div2_out);
bool check_sys_clock_khz(uint32_t freq_khz, uint *vco_freq_out, uint *post_div1_out, uint *post_div2_out);
static bool set_sys_clock_hz(uint32_t freq_hz, bool required);   // asserts if required && unattainable
static bool set_sys_clock_khz(uint32_t freq_khz, bool required);
static clock_handle_t gpio_to_gpout_clock_handle(uint gpio, clock_handle_t default_clk_handle);
```
Macro `GPIO_TO_GPOUT_CLOCK_HANDLE`: compile-time GPIO→GPOUT mapping, no parameter checking.
`typedef void(* resus_callback_t)(void);`

### Clock numbers (clock_num_t)
- RP2040: clk_gpout0..3=0..3, clk_ref=4, clk_sys=5, clk_peri=6, clk_usb=7, clk_adc=8, clk_rtc=9.
- RP2350: clk_gpout0..3=0..3, clk_ref=4, clk_sys=5, clk_peri=6, **clk_hstx=7**, clk_usb=8, clk_adc=9; **no clk_rtc**.
- `NUM_CLOCK_DESTINATIONS` enum `clock_dest_num_t` exists per-chip (RP2350 list is much larger: PIO0-2, TIMER0/1, TRNG, SHA256, POWMAN, OTP, HSTX, GLITCH_DETECTOR, SRAM0-9…).

### Source-selection rules
- clk_ref main sources: ROSC, Auxiliary, XOSC (+ LPOSC on RP2350). clk_sys main sources: Auxiliary or clk_ref.
- Everything else (gpout, ref-aux, sys-aux, peri, usb, adc, rtc) uses an AUXSRC value from the
  `CLOCKS_CLK_*_CTRL_AUXSRC_VALUE_*` / `CLOCKS_CLK_GPOUTx_CTRL_AUXSRC_VALUE_*` enums; allowed aux sources depend on the
  clock (e.g. clk_rtc exists only on RP2040; clk_hstx only on RP2350; LPOSC only on RP2350 gpout).
- The `src`/`auxsrc` parameters of `clock_configure` accept 0 when unused.

### Divisor limits (important)
- RP2040: divisor is exactly 1.0, or 2.0→16777216.0 in steps of 1/256 (no 1<x<2 fractional).
- RP2350: 1.0→65536.0 in steps of 1/65536.
- GPOUT div_int range: 1..2^24-1 on RP2040, 1..2^16-1 on RP2350; frac16 = 0..65535 (/65536), frac8 = 0..255 (/256).

### GPOUT / GPIN pin maps
- GPOUT outputs: RP2040 GPIOs 21, 23, 24, 25 → GPOUT0-3. RP2350 GPIOs 13, 15, 21, 23, 24, 25; GPIO 13 & 21 → GPOUT0,
  GPIO 15 & 23 → GPOUT1, GPIO 24 & 25 → GPOUT2-3.
- GPIN inputs (for `clock_configure_gpin`): GPIO 20 and 22.

### Pattern: drop clk_sys to 48 MHz
```c
clock_configure(clk_sys, CLOCKS_CLK_SYS_CTRL_SRC_VALUE_CLKSRC_CLK_SYS_AUX,
                CLOCKS_CLK_SYS_CTRL_AUXSRC_VALUE_CLKSRC_PLL_USB, 48 * MHZ, 48 * MHZ);
pll_deinit(pll_sys);                       // sys PLL no longer needed
clock_configure(clk_peri, 0, CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS, 48 * MHZ, 48 * MHZ);
stdio_init_all();                          // re-init UART: clk_peri changed
```
Measuring: `frequency_count_khz(CLOCKS_FC0_SRC_VALUE_CLK_SYS)` etc.; can't measure clk_ref/xosc (it's the counter's reference).

### Gotchas
- Not all frequencies are attainable; use `set_sys_clock_khz(freq, true)` or the SDK script
  `src/rp2_common/hardware_clocks/scripts/vcocalc.py` to get vco/post_div1/post_div2 for `set_sys_clock_pll`.
- After changing clk_sys/clk_peri, peripherals tuned to the old clock (UART baud, SPI, timers) must be reconfigured; `stdio_init_all()` re-init is the classic requirement.
- `clock_get_hz` returns the SDK's tracked value — after external clock games use `clock_set_reported_hz` or `frequency_count_khz`.
- resus only protects clk_sys; a stopped source PLL triggers it, and the callback lets you reconfigure clocks.

## hardware_divider

### Purpose / when to reach for it
Direct access to the per-core SIO 8-cycle signed/unsigned divide/modulo engine (RP2040 only). Use for async divides or
divides inside tight code paths; for everyday code just use C `/` and `%` — they're routed through `pico_divider`
which uses this hardware automatically.

### Hardware facts
- Per-core divider: write DIVIDEND/DIVISOR, results (DIV_QUOTIENT/DIV_REMAINDER) ready on the 9th cycle; DIV_CSR ready bit pollable.
- **RP2350 has NO hardware divider** — these functions are software-implemented there (same API, slower).

### Key API
```c
typedef uint64_t hw_divider_state_t;                     // saved divider state (quotient+remainder snapshot)
static divmod_result_t hw_divider_divmod_s32(int32_t a, int32_t b);  // signed divide, waits
static divmod_result_t hw_divider_divmod_u32(uint32_t a, uint32_t b); // unsigned divide, waits
static void hw_divider_divmod_s32_start(int32_t a, int32_t b);        // async start
static void hw_divider_divmod_u32_start(uint32_t a, uint32_t b);
static void hw_divider_wait_ready(void);                 // poll DIV_CSR ready bit
static divmod_result_t hw_divider_result_wait(void);     // waits; upper 32 bits = remainder, lower = quotient
static divmod_result_t hw_divider_result_nowait(void);   // UNSAFE: may read incomplete result
static int32_t  to_quotient_s32(divmod_result_t r);  static uint32_t to_quotient_u32(divmod_result_t r);
static int32_t  to_remainder_s32(divmod_result_t r); static uint32_t to_remainder_u32(divmod_result_t r);
static int32_t  hw_divider_s32_quotient_wait(void);  // quotient-only readers of a finished async divide
static int32_t  hw_divider_s32_remainder_wait(void); static uint32_t hw_divider_u32_quotient_wait(void);
static uint32_t hw_divider_u32_remainder_wait(void);
static uint32_t hw_divider_u32_quotient(uint32_t a, uint32_t b);   // one-shot quotient
static uint32_t hw_divider_u32_remainder(uint32_t a, uint32_t b);  // one-shot remainder
static int32_t  hw_divider_quotient_s32(int32_t a, int32_t b);
static int32_t  hw_divider_remainder_s32(int32_t a, int32_t b);
static void hw_divider_pause(void);                      // exact delay for async divide (== __div_pause())
static uint32_t hw_divider_u32_quotient_inlined(uint32_t a, uint32_t b);  // fully inlined, fastest
static uint32_t hw_divider_u32_remainder_inlined(uint32_t a, uint32_t b);
static int32_t  hw_divider_s32_quotient_inlined(int32_t a, int32_t b);
static int32_t  hw_divider_s32_remainder_inlined(int32_t a, int32_t b);
static void hw_divider_save_state(hw_divider_state_t *dest);      // waits for stability, then saves
static void hw_divider_restore_state(hw_divider_state_t *src);
```

### Result layout
`divmod_result_t` is 32p32 fixed point: most significant 32 bits = remainder, lower 32 bits = quotient; extract with
`to_quotient_*` / `to_remainder_*` rather than manual shifts.

### Gotchas
- These functions do NOT follow SDK conventions for saving/restoring divider state → **not generally safe to call from interrupt handlers** unless you `hw_divider_save_state()`/`hw_divider_restore_state()` around the divide.
- Async pattern: `*_start()`, do ≥8 cycles of other work, then `hw_divider_result_wait()` (or `hw_divider_pause()` before `result_nowait()`, or `hw_divider_wait_ready()`).
- C `/` on RP2040 uses the HW divider via pico_divider by default; the AEABI path involves a function call, so
  `hw_divider_s32_quotient_inlined()` is the max-performance option. Behavior of `/` can be changed at build time with
  CMake `pico_set_divider_implementation` (the one CMake knob documented in this range).
