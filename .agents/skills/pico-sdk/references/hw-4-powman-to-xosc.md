# SDK Book digest 5.1 Hardware APIs — powman → xosc (printed pp. 280–368)

Slice boundaries: text begins mid-`hardware_powman` (at `powman_timer_set_ms`; earlier powman power-state/state-machine API is in the previous slice) and ends at the `hardware_xosc` section heading (5.1.36, bottom of p.368) — the xosc API pages fall into the next slice. `hardware_rtc` and `hardware_xip_cache` also appear in this range and are included.

## hardware_powman (RP2350) — tail of section only
### Purpose / when to reach for it
Powman owns a 64-bit timer that can run from chip power-down states (deep sleep / dormant). This slice covers only the timer time functions; `powman_timer_*` state, power states and sleep entry are in the prior slice.
### Key API
- `void powman_timer_set_ms(uint64_t time_ms)` — set current time in ms.
- `static void powman_timer_start(void)` / `static void powman_timer_stop(void)` — start/stop the powman timer.
- (fragment from prior slice: a parameter `xosc_freq_hz` — "specify a crystal frequency", part of powman timer clocking config.)
### Gotchas
- After `powman_timer_stop()`, the *next start resumes from the last SET time*, not the stopped time. To pause and resume from current time use `powman_timer_pause` (prior slice) instead of stop/start.

## hardware_psram (RP2350)
### Purpose / when to reach for it
Low-level QMI/PSRAM setup: detection, sizing, timing parameters, and placement macros for RP2350 boards with external PSRAM on CS1.
### Initialization priority (runtime_init), highest→lowest
1. `flash_devinfo` configured (e.g. via OTP) → init with its size and CS1 GPIO.
2. `PICO_AUTO_DETECT_PSRAM` → detect size and CS GPIO on CS1 (wiggles all available QMI CS1n GPIOs; skips GPIOs in `PICO_AUTO_DETECT_PSRAM_CS_SKIP_DEFAULTS`). If CS known (`PICO_PSRAM_CS_PIN`), set only `PICO_AUTO_DETECT_PSRAM_SIZE` to detect size alone (board-header pattern for variants with/without PSRAM, e.g. `adafruit_feather_rp2350`).
3. `PICO_PSRAM_SIZE_BYTES` + `PICO_PSRAM_CS_PIN` set → init with those values.
Only the auto-detect paths (incl. `PICO_AUTO_DETECT_PSRAM_SIZE`) verify PSRAM is actually present before using it.
### Key API
- `bool psram_is_available(void)`, `size_t psram_get_size(void)` — initialized? size in bytes (0 if none).
- `bool psram_check_address(void *addr)` — is this address within *available* PSRAM.
- `size_t psram_detect_size(void)` — reads chip ID; must set CS GPIO function first and configure CS in flash_devinfo.
- `size_t psram_detect_cs_and_size(uint8_t *cs_gpios, size_t num)` — tries each CS GPIO in turn, returns size on first hit, sets CS via flash_devinfo; 0 if none.
- `int psram_configure_params(uint32_t max_psram_freq, uint32_t max_select_ns, uint32_t min_deselect_ns)` — computes timing; returns `PICO_OK` or `PICO_ERROR_INVALID_ARG`; applies RP2350-E14 workaround when `PICO_RP2350_A2_SUPPORTED`.
- `int psram_set_params(uint32_t divisor, uint32_t rxdelay, uint32_t max_select, uint32_t min_deselect)` — explicit timing; `max_select` in multiples of 64 system clocks, `min_deselect` in system clock cycles (`ceil(divisor/2)` convention noted).
- `int psram_reinitialize(void)` — re-init with current params; calls `flash_start_xip` internally (resets your QSPI pad changes); `PICO_ERROR_PRECONDITION_NOT_MET` if size not in flash_devinfo or params unset.
- `size_t psram_eid_to_size(uint8_t kgd, uint8_t eid)` — weak override for non-standard PSRAM EID→size mapping.
- `psram_or_malloc(group, type, var, size)` — static `__uninitialized_psram` buffer used if `psram_check_address` passes, else `malloc`; **fails to compile if `PICO_PSRAM_SIZE_BYTES` unset**. `psram_or_free(var)` frees only if not in PSRAM.
### Configuration
- `PICO_AUTO_DETECT_PSRAM`, `PICO_AUTO_DETECT_PSRAM_SIZE`, `PICO_PSRAM_CS_PIN`, `PICO_PSRAM_SIZE_BYTES`, `PICO_AUTO_DETECT_PSRAM_CS_SKIP_DEFAULTS`, `PICO_RP2350_A2_SUPPORTED` (E14 workaround).
### Gotchas
- With variables in PSRAM, XIP is configured to **bus-fault on PSRAM accesses beyond detected size** — call `psram_check_address` before touching PSRAM when auto-detect is on.
- Unsafe with the other core executing from flash/PSRAM or with IRQ handlers/vector tables in flash: `psram_reinitialize`, `psram_detect_cs_and_size`, `psram_detect_size`. Use `pico_flash` `flash_safe_execute` (it also masks IRQs) or do your own synchronization.

## hardware_pwm
### Purpose / when to reach for it
Hardware PWM generation and frequency/duty-cycle measurement. RP2040: 8 slices; RP2350: 12. Two channels (A/B) per slice → 16/24 outputs; **any** GPIO can be PWM.
### Model
Free-running counter compared against CC value; default counts 0→wrap(TOP) then wraps to 0; period = wrap+1 counts. Phase-correct mode counts down after TOP (frequency halved).
### Frequency math
- Trailing edge: `f_pwm = clk_sys / (div × (wrap + 1))`; phase-correct halves it.
- Divider: float `1.0 ≤ div < 256` (8-bit integer + 4-bit fraction: `div = div_int + div_frac4/16`).
- Example: wrap=3 → period 4 cycles (0..3); CC=1 → 25% duty on A, CC=3 → 75% on B.
### Key API — config object path
- `static pwm_config pwm_get_default_config(void)` — free-running at clk_sys, no phase-correct, wrap 0xffff, standard polarity.
- `static void pwm_config_set_phase_correct(pwm_config *c, bool phase_correct)`
- `static void pwm_config_set_clkdiv(pwm_config *c, float div)` / `pwm_config_set_clkdiv_int(c, uint32_t div_int)` (≥1, <256) / `pwm_config_set_clkdiv_int_frac4(c, uint32_t div_int, uint8_t div_frac4)` (8:4)
- `static void pwm_config_set_clkdiv_mode(pwm_config *c, enum pwm_clkdiv_mode mode)`
- `static void pwm_config_set_output_polarity(pwm_config *c, bool a, bool b)`
- `static void pwm_config_set_wrap(pwm_config *c, uint16_t wrap)`
- `static void pwm_init(uint slice_num, pwm_config *c, bool start)`
### Key API — runtime
- Lookup: `static uint pwm_gpio_to_slice_num(uint gpio)`, `static uint pwm_gpio_to_channel(uint gpio)`, macros `PWM_GPIO_SLICE_NUM(gpio)`, `PWM_DREQ_NUM(slice_num)` (DMA pacing), `PWM_DEFAULT_IRQ_NUM()`.
- `static void pwm_set_wrap(uint slice_num, uint16_t wrap)` (TOP), `pwm_set_chan_level(slice, chan, uint16_t level)` (chan: 0=A, 1=B; `PWM_CHAN_A/B`), `pwm_set_both_levels(slice, level_a, level_b)`, `pwm_set_gpio_level(gpio, uint16_t level)`.
- Counter: `pwm_get_counter(slice)->uint16_t`, `pwm_set_counter(slice, uint16_t c)`, `pwm_advance_count(slice)`, `pwm_retard_count(slice)` (single-count phase nudge; PH_ADV/PH_DEC work even while disabled).
- Divider/mode/polarity: `pwm_set_clkdiv(slice, float divider)` (1.f ≤ v < 256.f), `pwm_set_clkdiv_int_frac4(slice, uint8_t div_int, uint8_t div_frac4)`, `pwm_set_clkdiv_mode`, `pwm_set_phase_correct`, `pwm_set_output_polarity(slice, bool a, bool b)`.
- Enable: `pwm_set_enabled(slice, bool)`, `pwm_set_mask_enabled(uint32_t mask)` (bit n = slice n).
- IRQ: `pwm_set_irq_enabled(slice, enabled)` (default IRQ), `pwm_set_irq0_enabled`, `pwm_irqn_set_slice_enabled(uint irq_index, slice, enabled)`, `pwm_set_irq_mask_enabled(uint32_t slice_mask, enabled)`, `pwm_set_irq0_mask_enabled`, `pwm_irqn_set_slice_mask_enabled(irq_index, slice_mask, enabled)`; status `pwm_get_irq_status_mask()` / `pwm_get_irq0_status_mask()` / `pwm_irqn_get_status_mask(irq_index)`; clear `pwm_clear_irq(slice)`; force `pwm_force_irq(slice)` / `pwm_force_irq0` / `pwm_irqn_force(irq_index, slice)`.
- DMA: `static uint pwm_get_dreq(uint slice_num)`.
### Constants/enums
- `enum pwm_clkdiv_mode { PWM_DIV_FREE_RUNNING=0, PWM_DIV_B_HIGH=1, PWM_DIV_B_RISING=2, PWM_DIV_B_FALLING=3 }` — divider gated by / advanced by B-pin level or edges (input frequency measurement).
- IRQ naming: RP2040 has one `PWM_IRQ_WRAP`; RP2350 has `PWM_IRQ_WRAP_0` + `PWM_IRQ_WRAP_1` (`PWM_DEFAULT_IRQ_NUM()` → `PWM_IRQ_WRAP0`; `irq_index` is 0 or 1).
### Gotchas
- **CC registers are double-buffered**: while running, a write latches only at next wrap (phase-correct: next time counter reaches 0); immediate if slice stopped.
- **Wrap/TOP is also double-buffered**: takes effect *after* the next wrap — set TOP before enabling, or account for one stale period.
- GPIOs differing by 16 map to the **same slice+channel** — they fight over one CC register.
- Disabling a slice halts the counter; pins keep their last level. To force low when halted: set CC=0 while enabled, then disable once pins are low; or use GPIO output overrides; or run one cycle with TOP=0/CC=0 (CC=1 forces high).
- `phase_correct` halves output frequency; divider applies to B-pin events in non-free-running clkdiv modes.

## hardware_rcp (RP2350)
Inline functions and assembly macros for the **Redundancy Coprocessor**. No further API documented in this slice (one-line section).

## hardware_resets
### Purpose / when to reach for it
Peripheral reset control for everything not boot-critical: hold a block in reset, bring it out, wait for completion.
### Key API
- `static __force_inline void reset_block_mask(uint32_t bits)` / `unreset_block_mask(uint32_t bits)` / `unreset_block_mask_wait_blocking(uint32_t bits)` — bitmask form (bit n = `1u << RESET_<BLOCK>`).
- `static void reset_block_num(reset_num_t)`, `unreset_block_num`, `unreset_block_num_wait_blocking`, `reset_unreset_block_num_wait_blocking` — enum form (reset + unreset + wait combo).
### Constants — `reset_num_t` (per-chip enum; bit indices differ!)
- RP2040: `RESET_ADC=0, BUSCTRL=1, DMA=2, I2C0=3, I2C1=4, IO_BANK0=5, IO_QSPI=6, JTAG=7, PADS_BANK0=8, PADS_QSPI=9, PIO0=10, PIO1=11, PLL_SYS=12, PLL_USB=13, PWM=14, RTC=15, SPI0=16, SPI1=17, SYSCFG=18, SYSINFO=19, TBMAN=20, TIMER=21, UART0=22, UART1=23, USBCTRL=24`.
- RP2350: `ADC=0, BUSCTRL=1, DMA=2, HSTX=3, I2C0=4, I2C1=5, IO_BANK0=6, IO_QSPI=7, JTAG=8, PADS_BANK0=9, PADS_QSPI=10, PIO0=11, PIO1=12, PIO2=13, PLL_SYS=14, PLL_USB=15, PWM=16, SHA256=17, SPI0=18, SPI1=19, SYSCFG=20, SYSINFO=21, TBMAN=22, TIMER0=23, TIMER1=24, TRNG=25, UART0=26, UART1=27, USBCTRL=28`.
### Gotchas
- **Never hardcode bit numbers** — every block above I2C0 shifts between chips; use `RESET_*` enum values. RP2350 gains HSTX/SHA256/TRNG/PIO2/Timer1, loses RTC; RP2040 has one `RESET_TIMER`, RP2350 has `TIMER0/TIMER1`.
- After unreset, use the `_wait_blocking` variants before touching block registers.

## hardware_riscv (RP2350)
Accessors for standard RISC-V hardware (mainly **CSRs**). No function detail in this slice.

## hardware_riscv_platform_timer (RP2350)
### Purpose / when to reach for it
Standard RISC-V `mtime`/`mtimecmp` platform timer. Memory-mapped peripheral external to the cores — usable from **Arm cores too**.
### Key API
- `static void riscv_timer_set_enabled(bool enabled)` — enables/disables *counting only*.
- `static void riscv_timer_set_fullspeed(bool fullspeed)` — true: increment at sys clock; false: at tick-generator (ticks block) rate.
- `static uint64_t riscv_timer_get_mtime(void)` / `static void riscv_timer_set_mtime(uint64_t mtime)`
- `static uint64_t riscv_timer_get_mtimecmp(void)` / `static void riscv_timer_set_mtimecmp(uint64_t mtimecmp)` — per-core compare value; IRQ asserts when 64-bit `mtime ≥ mtimecmp` (note: docs also phrase it as mtimecmp/mtimecmph greater-than mtime/mtimeh).
### Gotchas
- `riscv_timer_set_mtime` only when the timer is **disabled**; `mtime` is **not core-local** — a write on one core is visible to the other.
- `get_mtimecmp` is interrupt-safe *only if* timer IRQ handlers only ever increase mtimecmp; otherwise disable timer IRQs first.
- Enabling/disabling the timer does **not** gate interrupts — they assert unconditionally whenever the compare condition holds.

## hardware_rosc
### Purpose / when to reach for it
On-chip ring oscillator: chip boots from ROSC (bootrom/flash XIP initially run from it); switch to crystal ASAP for accuracy. Also used for sleep/dormant and low-power schemes.
### Key API
- `void rosc_disable(void)` — disable ROSC.
- `void rosc_set_dormant(void)` — stop oscillation until an async wake IRQ.
- `void rosc_restart(void)` — re-enable after sleep/dormant (call at end of sleep period, e.g. in the ISR) so cores can wake.
- `uint rosc_measure_freq_khz(void)` — measures ROSC via clk_ref; accurate only if clk_ref comes from an accurate source (e.g. XOSC).
- `static void rosc_write(io_rw_32 *addr, uint32_t value)` — ROSC register write helper.
### Gotchas
- Dormant mode **never restarts if no IRQ is configured before entering** (wake sources: RTC, external clock input, or GPIO level). Stop PLLs before dormant.
- `rosc_write` deliberately does *not* check/assert the BADWRITE flag because RP2040-E10 makes BADWRITE unreliable.
- No ROSC entropy/random-byte functions in this slice (they live in the earlier ROSC pages).

## hardware_rtc (RP2040 hardware RTC; in-slice)
### Purpose / when to reach for it
Human-readable wall clock (not epoch) with alarm matching on field values. Seven fields in `datetime_t`: year (12-bit), month (4-bit), day (5-bit), dotw (3-bit, 0=Sunday), hour (5-bit), min (6-bit), sec (6-bit).
### Key API
- `void rtc_init(void)`; `bool rtc_set_datetime(const datetime_t *t)`; `bool rtc_get_datetime(datetime_t *t)` (false if not running); `bool rtc_running(void)`.
- `void rtc_set_alarm(const datetime_t *t, rtc_callback_t user_callback)` — any field set to **-1 is a wildcard** (not matched).
- `void rtc_enable_alarm(void)` / `rtc_disable_alarm(void)`.
- `bool rtc_run_from_external_source(uint32_t src_hz, uint gpio_pin)` — clock RTC from GPIO (only **GP20 or GP22**); false if source not running or unsupported freq.
- `typedef void(*rtc_callback_t)(void)`.
### Gotchas
- `clk_sys` is >2000× faster than `clk_rtc`: after `rtc_set_datetime`, a subsequent `rtc_get_datetime` may return stale values for up to **3 RTC cycles (64 µs at default clocks)** — `sleep_us(64)` before reading.
- Alarm is a one-shot callback mechanism; pair with `rtc_enable_alarm`/`rtc_disable_alarm`.

## hardware_spi
### Purpose / when to reach for it
Two identical PL022/PrimeCell SSP instances (`spi0`, `spi1`) — Motorola SPI / Microwire / TI synchronous serial, master or slave.
### Key API
- `uint spi_init(spi_inst_t *spi, uint baudrate)` — known state + enable; **returns actual baudrate** (nearest achievable; no exact guarantee). `spi_deinit(spi)` disables.
- `uint spi_set_baudrate(spi, uint baudrate)` / `uint spi_get_baudrate(const spi)` — actual rate returned.
- `static void spi_set_format(spi, uint data_bits, spi_cpol_t cpol, spi_cpha_t cpha, spi_order_t order)` — `data_bits` **4..16**; `order` must be `SPI_MSB_FIRST` (PL022 supports nothing else).
- `static void spi_set_slave(spi, bool slave)` — default from `spi_init` is master.
- Poll flags: `static bool spi_is_writable(const spi)`, `spi_is_readable(const spi)`, `spi_is_busy(const spi)`.
- `int spi_write_blocking(spi, const uint8_t *src, size_t len)`; `int spi_read_blocking(spi, uint8_t repeated_tx_data, uint8_t *dst, size_t len)`; `int spi_write_read_blocking(spi, const uint8_t *src, uint8_t *dst, size_t len)` — return count written/read.
- 16-bit twins: `spi_write16_blocking`, `spi_read16_blocking(spi, uint16_t repeated_tx_data, ...)`, `spi_write16_read16_blocking` (len in halfwords, both buffers equal length).
- `static uint spi_get_dreq(spi, bool is_tx)`; macros `SPI_NUM`, `SPI_INSTANCE(num)`, `SPI_IS_INSTANCE`, `SPI_DREQ_NUM(spi, is_tx)`, `SPI_RESET_NUM(spi)`.
### Constants/enums
- `enum spi_cpha_t {SPI_CPHA_0=0, SPI_CPHA_1=1}`; `enum spi_cpol_t {SPI_CPOL_0=0, SPI_CPOL_1=1}`; `enum spi_order_t {SPI_LSB_FIRST=0, SPI_MSB_FIRST=1}`.
### Gotchas
- Blocking calls have **no timeout** — fine because transfer rate is known.
- 16-bit variants **only work if format was set to 16 data bits**; otherwise they silently move 8 bits per element.
- `repeated_tx_data` matters for some devices (SD cards expect `0xff` during reads).
- Baudrate is `clk_sys`-derived prescaler; doc notes requested rate should be ≥2 Mbps-capable depending on clock settings — always use the *returned* rate.

## hardware_sha256 (RP2350)
### Purpose / when to reach for it
Hardware SHA-256 accelerator. Configure → start → feed 64-byte blocks → read 32-byte digest.
### Key API
- `#define SHA256_RESULT_BYTES 32`; `enum sha256_endianness {SHA256_LITTLE_ENDIAN, SHA256_BIG_ENDIAN}`.
- `static void sha256_set_dma_size(uint size_in_bytes)` — 1, 2 or 4 bytes only; set **before triggering a DMA channel** (controls transfers per block).
- `static void sha256_set_bswap(bool swap)` — byte-swap 32-bit words (algorithm wants big-endian, bus is little-endian); **default true**.
- `static void sha256_start(void)` — init for a new hash.
- `static bool sha256_is_ready(void)` / `static void sha256_wait_ready_blocking(void)` — accept-more-data gate.
- Data entry: `static volatile void *sha256_get_write_addr(void)` (write data here) or `sha256_put_word(uint32_t)` / `sha256_put_byte(uint8_t)`.
- `static bool sha256_is_sum_valid(void)` / `static void sha256_wait_valid_blocking(void)` — digest of current block done.
- `void sha256_get_result(sha256_result_t *out, enum sha256_endianness endianness)`.
- `static bool sha256_err_not_ready(void)` / `static void sha256_err_not_ready_clear(void)` — error state (writing too early) and recovery (resets hardware).
### Gotchas
- Hardware requires **64 bytes written in one go** (a full block); writing before ready sets the not-ready error and the hash must be restarted.
- Check `sha256_is_sum_valid` before `sha256_get_result` — result invalid until the current block's digest completes.

## hardware_sync
### Purpose / when to reach for it
32 hardware spin locks, boot locks, interrupt enable/disable, and barrier/event instructions for dual-core mutual exclusion.
### Spin lock number map
- 0–13: reserved, exclusive SDK/library use (each has its own `PICO_SPINLOCK_ID`).
- 14,15: `PICO_SPINLOCK_ID_OS1`/`OS2` — reserved for an OS co-existing with the SDK.
- 16–23: `PICO_SPINLOCK_ID_STRIPED_FIRST..LAST` — round-robin via `uint next_striped_spin_lock_num(void)`; **shared, non-exclusive** — contract: brief hold, IRQs off (default via `spin_lock_blocking`), never nested with other locks.
- 24–31: `PICO_SPINLOCK_ID_CLAIM_FREE_FIRST..LAST` — exclusive, runtime claim via `int spin_lock_claim_unused(bool required)` (panics if `required` and none free; else returns -1).
- RP2350 with `PICO_USE_SW_SPIN_LOCKS=0`: numbering shifts to dodge erratum RP2350-E2 — OS pair 18–19, striped 20–25, claimable 26–31; `PICO_SPINLOCK_ID_*` macros reflect it.
### Key API
- Instance: `static __force_inline spin_lock_t *spin_lock_instance(uint lock_num)`, `spin_lock_get_num(spin_lock_t*)`, `spin_lock_t *spin_lock_init(uint lock_num)` (initially unlocked), `void spin_locks_reset(void)`.
- Safe: `static __force_inline uint32_t spin_lock_blocking(spin_lock_t *lock)` — **disables IRQs**, returns saved state; `static __force_inline void spin_unlock(spin_lock_t *lock, uint32_t saved_irq)`.
- Unsafe: `spin_lock_unsafe_blocking`, `spin_unlock_unsafe`, `static bool is_spin_locked(spin_lock_t*)`.
- Claiming: `void spin_lock_claim(uint)`, `spin_lock_claim_mask(uint32_t)` (panic if already claimed), `spin_lock_unclaim(uint)`, `bool spin_lock_is_claimed(uint)`.
- Boot locks (same shape, `boot_lock_t` = `volatile uint32_t`): `boot_lock_instance/get_num/init/unsafe_blocking/try_lock_unsafe/unlock_unsafe/blocking/unlock(lock, saved_irq)/is_boot_locked/boot_locks_reset`. (`SW_SPIN_LOCK_TYPE` = `volatile uint8_t`.)
- Interrupts: `static __force_inline uint32_t save_and_disable_interrupts(void)`, `restore_interrupts(uint32_t status)`, `restore_interrupts_from_disabled(uint32_t status)` (only when currently disabled), `disable_interrupts()`, `enable_interrupts()`.
- Barriers/events: `__nop` (on RP2350 Arm forced to a 32-bit instruction to avoid dual-issue), `__sev`, `__wfe`, `__wfi`, `__dmb`, `__dsb`, `__isb`, `__mem_fence_acquire`, `__mem_fence_release`.
### Gotchas
- **No spin lock may be acquired re-entrantly** — not intrinsically safe between thread code and IRQ handlers; `spin_lock_blocking` masks IRQs to make the common case safe. Never hold one lock while acquiring another (deadlock).
- **RP2350-E2 erratum**: writes to new SIO registers at offset > +0x180 alias the spinlocks, releasing them spuriously; SDK default on RP2350 A2 implements the `hardware_sync_spin_lock` API with **atomic memory accesses** as workaround.

## hardware_ticks
### Purpose / when to reach for it
Tick generators feeding timers: RP2040 has **one** (inside the watchdog); RP2350 has a dedicated tick block feeding TIMER0, TIMER1, RISC-V platform timer, both Cortex-M33 timers, and the watchdog.
### Key API
- `void tick_start(tick_gen_num_t tick, uint cycles)` — `cycles` = clock cycles per tick; `void tick_stop(tick_gen_num_t tick)`; `bool tick_is_running(tick_gen_num_t tick)`.
- `enum tick_gen_num_rp2350 { TICK_PROC0=0, TICK_PROC1=1, TICK_TIMER0=2, TICK_TIMER1=3, TICK_WATCHDOG=4, TICK_RISCV=5, TICK_COUNT }`; RP2040: `{ TICK_WATCHDOG=0, TICK_COUNT }`.

## hardware_timer
### Purpose / when to reach for it
Low-level timer: 64-bit microsecond counter + 4 hardware alarms. RP2040: single 64-bit counter (1 µs tick from watchdog/clk_ref). RP2350: **two** timers, ticks from the tick block. Race-free latched two-stage 64-bit read. Higher-level APIs (`add_alarm_in_ms`, repeating timers, alarm pools) live in `pico_time`.
### Key API — time
- `static uint32_t timer_time_us_32(timer_hw_t*)` / `time_us_32(void)` — low 32 bits.
- `uint64_t timer_time_us_64(timer_hw_t*)` / `time_us_64(void)` — full 64-bit, monotonic from power-up, expected never to wrap.
- Busy waits: `busy_wait_us_32(uint32_t)`, `busy_wait_us(uint64_t)`, `busy_wait_ms(uint32_t)`, `busy_wait_until(absolute_time_t)` + `timer_*` instance variants (busy waits, unlike sleeps, keep running through IRQ-disabled regions).
- `static bool time_reached(absolute_time_t t)` / `timer_time_reached(timer, t)`.
### Key API — hardware alarms (4 per timer instance)
- Claiming: `void hardware_alarm_claim(uint alarm_num)` (asserts if already claimed), `int hardware_alarm_claim_unused(bool required)` (-1 if none, unless required → panic), `hardware_alarm_unclaim`, `hardware_alarm_is_claimed`; `timer_*` variants take `timer_hw_t*`.
- `void hardware_alarm_set_callback(uint alarm_num, hardware_alarm_callback_t callback)` — callback or NULL; `typedef void(*hardware_alarm_callback_t)(uint alarm_num)`; installs the IRQ handler **on the current core** if not already set (choose the core by calling from it first).
- `bool hardware_alarm_set_target(uint alarm_num, absolute_time_t t)` — replaces existing target; returns **true if target was "missed"** (in the past, or fired before a future timeout could be armed).
- `void hardware_alarm_cancel(uint alarm_num)`; `void hardware_alarm_force_irq(uint alarm_num)` (forces the callback from IRQ context; may coalesce with a real due callback).
- `static uint hardware_alarm_get_irq_num(uint alarm_num)`; macros `TIMER_ALARM_IRQ_NUM(timer, alarm_num)`, `TIMER_ALARM_NUM_FROM_IRQ(irq_num)`, `TIMER_NUM_FROM_IRQ(irq_num)`, `PICO_DEFAULT_TIMER` (0; RP2350 may be 0 or 1), `PICO_DEFAULT_TIMER_INSTANCE()`.
### Constants / limits
- Alarms match the **lower 32 bits** of the 64-bit µs counter → max lookahead **2^32 µs ≈ 4295 s ≈ 72 min**. Longer delays need the RTC/aon timer.
- `time_us_32` wraps every ~1 h 11 min 35 s.
### Gotchas
- Example callbacks (`add_alarm_in_ms`, `add_repeating_timer_ms`, `cancel_repeating_timer`) are `pico_time` API, not this library. Hardware-alarm callbacks fire in IRQ context on whichever core installed them; the 4 alarms are cooperative-claim resources shared with the SDK (pico_time uses the default alarm pool on them).

## hardware_uart
### Purpose / when to reach for it
Two ARM PL011-based UARTs (`uart0`, `uart1`). Only TX/RX/RTS/CTS wired — **no modem mode, no IrDA**.
### Key API
- Setup order: set pin functions **before** `uart_init` to avoid losing data; use `UART_FUNCSEL_NUM(uart0, 0)` (funcsel depends on pin):
  ```c
  gpio_set_function(0, UART_FUNCSEL_NUM(uart0, 0));
  gpio_set_function(1, UART_FUNCSEL_NUM(uart0, 1));
  uart_init(uart0, 115200);
  ```
- `uint uart_init(uart_inst_t *uart, uint baudrate)` — enables FIFOs always; default format **8 data bits, no parity, 1 stop**; returns actual baudrate (nearest achievable).
- `void uart_deinit(uart)`; `uint uart_set_baudrate(uart, uint baudrate)` — actual returned.
- `void uart_set_format(uart, uint data_bits, uint stop_bits, uart_parity_t parity)` — data_bits **5..8**, stop_bits **1..2**.
- `static void uart_set_hw_flow(uart, bool cts, bool rts)`; `void uart_set_fifo_enabled(uart, bool)`.
- `static void uart_set_irqs_enabled(uart, bool rx_has_data, bool tx_needs_data)` — install handler first.
- Poll: `static bool uart_is_writable(uart)` (TX FIFO space), `static bool uart_is_readable(uart)` (RX FIFO non-empty), `bool uart_is_readable_within_us(uart, uint32_t us)` (us=0 = instant check), `static void uart_tx_wait_blocking(uart)` (TX FIFO drained).
- Data: `static void uart_write_blocking(uart, const uint8_t *src, size_t len)`, `static void uart_read_blocking(uart, uint8_t *dst, size_t len)` (blocks until len bytes), `uart_putc`/`uart_putc_raw`, `uart_puts` (CR/LF conversion), `static char uart_getc(uart)` (blocks).
- `void uart_set_break(uart, bool en)` — TX held low; `void uart_set_translate_crlf(uart, bool translate)` — LF→CRLF on TX.
- `static uint uart_get_dreq_num(uart, bool is_tx)`, `static uint uart_get_reset_num(uart)`; macros `UART_NUM`, `UART_INSTANCE`, `UART_IS_INSTANCE`, `UART_DREQ_NUM(uart, is_tx)`, `UART_CLOCK_NUM(uart)`, `UART_FUNCSEL_NUM(uart, gpio)`, `UART_IRQ_NUM(uart)`, `UART_RESET_NUM(uart)`.
### Constants/enums
- `enum uart_parity_t { UART_PARITY_NONE, UART_PARITY_EVEN, UART_PARITY_ODD }`; opaque `uart_inst_t` (use `uart0`/`uart1`).
### Gotchas
- `uart_set_baudrate`, `uart_set_format`, `uart_set_fifo_enabled` each **pause the UART ~2 character periods**; RX data received in that window may be **dropped**; pending TX goes out in the *new* format. Call `uart_tx_wait_blocking()` first to flush old-format TX. **None may be called from an IRQ context** — disable the UART IRQ first.
- Disabling FIFOs **loses** any characters still in the TX FIFO.
- `uart_write_blocking` returns when bytes are in the TX buffer; wire transmission continues — use `uart_tx_wait_blocking()` before sleeping/deinit to guarantee the line is flushed.

## hardware_vreg
### Purpose / when to reach for it
Core voltage regulator control (overclocking headroom).
### Key API
- `void vreg_set_voltage(enum vreg_voltage voltage)`; `enum vreg_voltage vreg_get_voltage(void)`; `void vreg_disable_voltage_limit(void)` — permits voltages beyond `VREG_VOLTAGE_MAX` where the platform has them (e.g. RP2350).
### Gotchas
- Without `vreg_disable_voltage_limit()`, requesting a voltage above `VREG_VOLTAGE_MAX` silently clamps to the max. The `vreg_voltage` enum member values are not enumerated in this slice (list lives outside these pages).

## hardware_watchdog
### Purpose / when to reach for it
Countdown watchdog that restarts the chip when it hits zero; also `watchdog_reboot` for software-initiated resets with custom pc/sp.
### Key API
- `void watchdog_enable(uint32_t delay_ms, bool pause_on_debug)` — reload period in ms (with 1 MHz tick); pause_on_debug stops it while the debugger halts the core. Also writes a marker into watchdog scratch register 4 for `watchdog_enable_caused_reboot`.
- `void watchdog_update(void)` — reload the counter (call periodically).
- `void watchdog_disable(void)`.
- `void watchdog_reboot(uint32_t pc, uint32_t sp, uint32_t delay_ms)` — pc==0 → normal boot path; pc!=0 → jump there with `sp` after delay_ms.
- `void watchdog_start_tick(uint cycles)` — XOSC divider giving a 1 MHz tick (12 MHz XOSC → cycles=12). SDK default assumes **12 MHz XOSC**.
- Cause queries: `bool watchdog_caused_reboot(void)` (watchdog timeout or watchdog force since last power-on reset), `bool watchdog_enable_caused_reboot(void)` (stricter: the marker from `watchdog_enable` present).
- `uint32_t watchdog_get_time_remaining_us/ms(void)`.
### Constants / limits
- Max delay: **RP2040 8388 ms (~8.3 s, erratum RP2040-E1)**; **RP2350 16777 ms (~16.7 s)**. Same 8388 cap applies to `watchdog_reboot`'s delay_ms.
### Gotchas
- If `watchdog_start_tick` doesn't yield 1 MHz, `delay_ms` is not really milliseconds.
- `watchdog_enable`'s scratch-4 marker is **cleared** by any `watchdog_reboot` reset or bootrom reset (e.g. dragging a UF2 onto the RPI-RP2 drive) — so a forced reboot won't look like a watchdog timeout.
- `watchdog_get_time_remaining_*` on **RP2040 returns the last value set, not the remaining time** (hardware bug).

## hardware_xip_cache (bonus, in slice)
### Purpose / when to reach for it
XIP cache maintenance. Offsets are from 0 = first byte of flash — **subtract `XIP_BASE` from pointers** before calling.
### Key API
- `void xip_cache_invalidate_all(void)` / `xip_cache_invalidate_range(uintptr_t start_offset, uintptr_t size_bytes)`; `xip_cache_clean_all(void)` / `xip_cache_clean_range(...)`; RP2350-only `void xip_cache_pin_range(uintptr_t start_offset, uintptr_t size_bytes)`.
### Rules
- Range ops: `start_offset` cache-line aligned (`XIP_CACHE_LINE_SIZE`), `size_bytes` a multiple of it. RP2040 invalidate-range exception: 4-byte align/multiples.
- RP2040 supports **invalidate only** (clean is a no-op; `XIP_CACHE_IS_READ_ONLY`). RP2350 adds **clean** (write-back dirty lines) and **pin** (line stays resident until invalidated or re-pinned elsewhere; lines selected by address modulo `XIP_CACHE_SIZE`; enables cache-as-SRAM).
- Flash+PSRAM coherence pattern: `xip_cache_clean_all()` → erase+program flash → `xip_cache_invalidate_all()`.
### Gotchas
- Invalidate discards pending write data — clean first (relevant with write-through PSRAM; flash is write-behind so usually unneeded).
- On RP2350 (RP2350-E11 workaround) `xip_cache_clean_all()` also invalidates everything — prefer `xip_cache_clean_range()` to avoid the following misses.
- Prefer these over `flash_flush_cache()` for general maintenance (that one calls a ROM API with side effects, e.g. RP2040 QSPI GPIO cleanup); use `flash_flush_cache` inside ROM flash-API sequences.

## hardware_xosc
Section heading only in this slice ("Crystal Oscillator (XOSC) API", 5.1.36 begins at the bottom of p.368). API details (`xosc_init`, sleep/bypass helpers, `xosc_freq_hz`-style configuration — cf. the powman parameter fragment at the top of this slice) fall into the next slice (p.369 onward).
