# SDK 5.2 High Level APIs digest (pp. 369–480): pico_aon_timer … pico_util

Source: Pico-series C/C++ SDK book, ch. 5.2 (printed pp. 369–480). All signatures as printed; normalized from PDF extraction.

---

## pico_aon_timer
### Purpose
"Always-on" timer abstraction that keeps running across low-power states. Uses **RTC on RP2040**, **Powman timer on RP2350**. Supports linear time (`struct timespec`) and calendar time (`struct tm`) variants.

### Key API
- `bool aon_timer_start(const struct timespec *ts)` / `bool aon_timer_start_calendar(const struct tm *tm)` — start with given time as "now".
- `void aon_timer_start_with_timeofday(void)` — start from `gettimeofday()` result.
- `void aon_timer_stop(void)`
- `bool aon_timer_set_time(const struct timespec *ts)` / `aon_timer_set_time_calendar(const struct tm *tm)`
- `bool aon_timer_get_time(struct timespec *ts)` / `aon_timer_get_time_calendar(struct tm *tm)` — false if internal conversion failed.
- `absolute_time_t aon_timer_get_absolute_time(void)` — AON time as SDK absolute time.
- `void aon_timer_get_resolution(struct timespec *ts)`
- `static absolute_time_t aon_timer_make_timeout_time_ms(uint32_t ms)` — timeout relative to **AON timer** time, not system time.
- `aon_timer_alarm_handler_t aon_timer_enable_alarm(const struct timespec *ts, aon_timer_alarm_handler_t handler, bool wakeup_from_low_power)` — and `..._calendar` variant. Returns the **old handler** (or NULL) on success, or `PICO_ERROR_INVALID_ARG` if time conversion failed. `handler` may be NULL when `wakeup_from_low_power == true`.
- `void aon_timer_disable_alarm(void)`, `bool aon_timer_is_running(void)`
- Macro `AON_TIMER_IRQ_NUM()` — compile-time IRQ number of the backing hardware (no parameter checking).

### Gotchas
- **RP2040**: the *non*-calendar methods (`aon_timer_start/start_with_timeofday/set_time/get_time/enable_alarm`) convert linear time via `pico_localtime_r`, which by default pulls in newlib `localtime_r` (large binary size). `pico_localtime_r` is weak — override it, or prefer the `_calendar()` variants on RP2040.
- **RP2350**: the `_calendar` methods convert via `pico_mktime` (weak, pulls in newlib `mktime`). Prefer non-calendar variants on RP2350.
- Past alarms: **RP2350 fires if alarm time is in the past; RP2040 does NOT fire.**
- Use with DORMANT wake via `wakeup_from_low_power`.

---

## pico_async_context
### Purpose
A logically single-threaded context for doing work and responding to async events — the correct way to service non-reentrant third-party libraries (e.g. cyw43/LWIP, status LED on Pico W). Guarantees: (1) single logical thread — workers never run concurrently; (2) workers always called from the same core (IRQ affinity).

Two worker mechanisms:
- **when_pending workers** (`async_when_pending_worker_t`) — run whenever flagged pending; NOT auto-removed when run. `async_context_set_work_pending()` may be called **from any context including IRQs** to flag work.
- **at_time workers** (`async_at_time_worker_t`, struct `async_work_on_timeout`) — run once at/after a time, automatically removed just before running.
- Pending when_pending workers run **before** at_time workers.

### Key API (all inline/static unless noted)
- `bool async_context_add_at_time_worker(async_context_t*, worker)` — fires per `worker->next_time`; **false if already present**.
- `bool async_context_add_at_time_worker_at(ctx, worker, absolute_time_t at)` / `..._in_ms(ctx, worker, uint32_t ms)`
- `bool async_context_remove_at_time_worker(ctx, worker)` — false if not present.
- `bool async_context_add_when_pending_worker(ctx, worker)` / `bool ..._remove_when_pending_worker(ctx, worker)`
- `void async_context_set_work_pending(ctx, worker)` — IRQ-safe flag.
- `void async_context_poll(ctx)` — user-required for polled ctx; no-op for the other two.
- `void async_context_wait_until(ctx, absolute_time_t)` — async-callback-safe sleep (threadsafe variants only).
- `void async_context_wait_for_work_until(ctx, absolute_time_t)` / `..._wait_for_work_ms(ctx, uint32_t)` — block until work needed or deadline; **must NOT be called from a worker callback** (poll loop only).
- `uint async_context_core_num(const async_context_t*)`
- `void async_context_deinit(async_context_t*)` — user cleans up worker resources; non-polled contexts guarantee no callback in flight after return.
- Locking (nestable, internal count): `async_context_acquire_lock_blocking(ctx)`, `async_context_release_lock(ctx)` (on outermost release, skipped work may run inline if on the context's core), `async_context_lock_check(ctx)` (asserts not owner).
- `uint32_t async_context_execute_sync(ctx, uint32_t (*func)(void *param), void *param)` — run on the context's core with worker guarantees. **Do NOT call while holding the lock.**

### Threading model per implementation
| variant | execution | thread-safe? | poll() |
|---|---|---|---|
| `async_context_poll` | user's polling loop, one core | **No** | required; use `wait_for_work_until` to avoid spinning |
| `async_context_threadsafe_background` | low-priority IRQ; may also run inline after other ctx use on same core | Yes, either core | no-op |
| `async_context_freertos` | dedicated FreeRTOS task; may also run inline after ctx use on same core | Yes, any task/core | no-op |

### Init/deinit
- `bool async_context_poll_init_with_defaults(async_context_poll_t *self)`
- `bool async_context_threadsafe_background_init(async_context_threadsafe_background_t *self, async_context_threadsafe_background_config_t *config)`; `..._default_config(void)` returns a copy to tweak; `..._init_with_defaults(self)` static.
- `bool async_context_freertos_init(async_context_freertos_t *self, async_context_freertos_config_t *config)`; same default_config / init_with_defaults pattern.
- Multiple independent contexts per app are allowed.

### Gotchas
- **threadsafe_background: workers MUST be IRQ-safe** (called from low-priority IRQ).
- Add/remove/set-pending APIs are threadsafe for lockable contexts (not poll), callable from workers or non-IRQ contexts.
- Worker callbacks run under the context lock.

```c
static async_when_pending_worker_t worker = { .do_work = my_work };
async_context_add_when_pending_worker(ctx, &worker);
// from IRQ: async_context_set_work_pending(ctx, &worker);
```

---

## pico_bootsel_via_double_reset
### Purpose
Optional library: injects code before `main()` that detects two resets in quick succession and enters the USB ROM bootloader (BOOTSEL). Requires the library always be linked.

## pico_fix
### Purpose
Misc device-specific workarounds. Documented function: `void rp2040_usb_device_enumeration_fix(void)` — brute-force workaround for RP2040 USB device enumeration issue; **call it from the bus-reset IRQ handler**. (RP2040-only.)

---

## pico_flash
### Purpose
High-level flash API: run code with IRQs disabled and the other core guaranteed not to be executing/reading flash (XIP off). Core problem: flash cannot be written/erased in XIP mode and system cannot read flash outside XIP.

### Key API
- `int flash_safe_execute(void (*func)(void *), void *param, uint32_t enter_exit_timeout_ms)` — return codes: `PICO_OK` (func was called); `PICO_ERROR_TIMEOUT` (**func may have been called**); `PICO_ERROR_NOT_PERMITTED` (func NOT called); `PICO_ERROR_INSUFFICIENT_RESOURCES` (func NOT called). `enter_exit_timeout_ms` applies to each of enter/exit phases.
- `bool flash_safe_execute_core_init(void)` — makes this core lockout-able. **Required when core 1 launched via multicore_launch_core1; not needed for FreeRTOS SMP.** Returns true; no deinit needed on failure.
- `bool flash_safe_execute_core_deinit(void)`
- `flash_safety_helper_t *get_flash_safety_helper(void)` — override point (strong definition) for custom inter-core coordination.

### Configuration
- `PICO_FLASH_ASSERT_ON_UNSAFE=1` — assert in debug instead of returning NOT_PERMITTED.
- `PICO_FLASH_ASSUME_CORE0_SAFE=1` / `PICO_FLASH_ASSUME_CORE1_SAFE=1` — declare a core never uses flash.

### Gotchas — conditions where safety is NOT guaranteed (func is refused):
1. FreeRTOS SMP with `configNUMBER_OF_CORES=1` (FreeRTOS still uses pico_multicore).
2. FreeRTOS non-SMP + pico_multicore.
3. pico_multicore launched without `flash_safe_execute_core_init()` on the other core.

---

## pico_i2c_slave
### Purpose
Interrupt-driven I2C **slave** helper: configures slave mode and hooks the I2C IRQ, dispatching enumerated events to a user handler. Example app: `slave_mem_i2c` in pico-examples.

### Key API
- `void i2c_slave_init(i2c_inst_t *i2c, uint8_t address, i2c_slave_handler_t handler)` — 7-bit address; handler runs **from the I2C ISR on the core where init was called**.
- `void i2c_slave_deinit(i2c_inst_t *i2c)` — restore master mode.
- `typedef void (*i2c_slave_handler_t)(i2c_inst_t *i2c, i2c_slave_event_t event)`

### Constants/enums
`enum i2c_slave_event_t { I2C_SLAVE_RECEIVE, I2C_SLAVE_REQUEST, I2C_SLAVE_FINISH }`
- `I2C_SLAVE_RECEIVE` — data from master available; read Rx FIFO.
- `I2C_SLAVE_REQUEST` — master requesting data; write Tx FIFO.
- `I2C_SLAVE_FINISH` — Stop or Restart; prepare next transfer.

### Gotchas
- Handler must return quickly — **under ~25 µs at 400 kb/s**. No blocking.
- Non-blocking byte budget per event: write up to `i2c_get_write_available()` bytes; read up to `i2c_get_read_available()` bytes. Split large transfers across events.

```c
void handler(i2c_inst_t *i2c, i2c_slave_event_t event) {
    switch (event) {
    case I2C_SLAVE_RECEIVE: i2c_read_raw_blocking(i2c, &rx, 1); break;
    case I2C_SLAVE_REQUEST: i2c_write_raw_blocking(i2c, &tx, 1); break;
    case I2C_SLAVE_FINISH: break; /* reset mem pointer etc */
    }
}
```

---

## pico_low_power
### Purpose
Sleep / dormant / Pstate APIs (lowest power = Pstate). **Pstate is RP2350-only**; RP2040 supports sleep + dormant only. RP2040 dormant-with-AON-timer needs an external clock for the RTC.

### Modes
- **Sleep**: selected clocks keep running (SLEEP_EN regs); wake by any interrupt whose clock stays enabled; APIs keep stdio clocks (and USB clocks under tinyusb) enabled.
- **Dormant**: XOSC and ROSC stopped until external event; USB disabled before, re-enabled after; wake only via AON timer alarm or GPIO IRQ set with `gpio_set_dormant_irq_enabled`; all other IRQs disabled.
- **Pstate (RP2350)**: some power domains off (non-retaining SRAM); wake only via AON timer or GPIO wakeup via `powman_enable_gpio_wakeup`; **program restarts from the start**, optionally running `resume_func` during runtime init; all non-persistent data overwritten by crt0. Persist vars with `__persistent_data`; place via CMake `pico_set_persistent_data_loc` (XIP_SRAM or main SRAM). **Overwrites the last 2 powman scratch registers** (others untouched).

### Key API (all return int: 0 success, non-zero error, unless noted)
- Sleep: `low_power_sleep_until_irq(const clock_dest_bitset_t *keep_enabled)`; `low_power_sleep_until_timer(timer_hw_t *timer, absolute_time_t until, keep_enabled, bool exclusive)`; `low_power_sleep_until_default_timer(until, keep_enabled, exclusive)` static; `low_power_sleep_until_aon_timer(until, keep_enabled, exclusive)`; `low_power_sleep_until_gpio_pin_state(uint gpio_pin, bool edge, bool high, keep_enabled, exclusive)`; static `low_power_sleep_for_us(timer, uint64_t us, keep_enabled, exclusive)`, `low_power_sleep_for_ms(uint32_t ms, keep_enabled, exclusive)`.
- Dormant: `low_power_dormant_until_aon_timer(absolute_time_t until, dormant_clock_source_t dormant_clock_source, keep_enabled)`; `low_power_dormant_until_gpio_pin_state(gpio_pin, edge, high, dormant_clock_source, keep_enabled)`; static `low_power_dormant_for_ms(ms, dormant_clock_source, keep_enabled)`.
- Pstate: `low_power_pstate_until_aon_timer(until, pstate_bitset_t *pstate, low_power_pstate_resume_func resume_func)`; `low_power_pstate_until_gpio_pin_state(gpio_pin, edge, high, pstate, resume_func)`; static `low_power_pstate_for_ms(ms, pstate, resume_func)`; `pstate_bitset_t *low_power_persistent_pstate_get(pstate_bitset_t*)` — minimum Pstate keeping persistent data. `pstate == NULL` means the persistent-data Pstate.
- `int low_power_set_external_clock_source(uint src_hz, uint gpio_pin)` — **RP2040 only**; required for RP2040 dormant via AON timer.
- `void low_power_set_pins_low_leakage_exclude_mask(uint32_t exclude_mask)` (+`_64` variant) — disables pulls/inputs/outputs for lowest leakage; excluded pins untouched.
- static `low_power_start_aon_timer(void)` / `low_power_start_aon_timer_at_time_ms(uint64_t ms)` — start AON timer at system time / given ms (restarts if already running in the latter).
- `exclusive == true` → only the timer/GPIO interrupt is listened for.

### Clock sources & measured power
- `DORMANT_CLOCK_SOURCE_RTC` (RP2040): everything switched to ROSC except `clk_rtc` from XOSC (XOSC not stopped). Lowest-power GPIO-wake choice is `DORMANT_CLOCK_SOURCE_ROSC` (GPIO IRQ needs no clock).
- RP2350 requires `DORMANT_CLOCK_SOURCE_LPOSC` (`clk_ref` from LPOSC, `clk_sys` from ROSC while dormant); missing/invalid external clock → `PICO_ERROR_PRECONDITION_NOT_MET`.
- Measured: Sleep Pico 7.3 mA / Pico 2 5.9 mA; Dormant Pico 0.95 mA vs **Pico 2 3.3 mA** (RP2350 higher because it keeps `clk_ref` running from LPOSC for the timer; RP2040 runs only `clk_rtc` from XOSC); Pstate 0.08–0.25 mA.

---

## pico_multicore
### Purpose
Run code on / interact with core 1. Modules: **fifo**, **doorbell**, **lockout**.

### Core launch
- `void multicore_reset_core1(void)` — reset core 1 for relaunch; **core 0 only**.
- `void multicore_launch_core1(void (*entry)(void))` — default core1 stack (below core 0's stack); core 1 shares core 0's vector table. Core 1 must already be reset (system reset or `multicore_reset_core1`).
- `void multicore_launch_core1_with_stack(void (*entry)(void), uint32_t *stack_bottom, size_t stack_size_bytes)` — `stack_bottom` = **lowest address**; size must be a multiple of 4.
- `void multicore_launch_core1_raw(void (*entry)(void), uint32_t *sp, uint32_t vector_table)` — explicit SP + vector table; **no stack guard even with USE_STACK_GUARDS**.

Canonical handshake: core1 pushes `FLAG_VALUE`, core0 pops then pushes back (`multicore_fifo_push_blocking`/`pop_blocking`).

### fifo
Two 32-bit FIFOs, one per direction. Depth: **8 entries RP2040, 4 entries RP2350**. FIFOs are precious: used by SDK (core1 launch, lockout) and usually reserved by RTOSes (FreeRTOS SMP) — prefer `queue` for data transfer.
- `void multicore_fifo_push_blocking(uint32_t)` / `uint32_t multicore_fifo_pop_blocking(void)` (+ `_inline` variants)
- `bool multicore_fifo_push_timeout_us(uint32_t data, uint64_t timeout_us)` / `bool multicore_fifo_pop_timeout_us(uint64_t timeout_us, uint32_t *out)` — false on timeout.
- `bool multicore_fifo_rvalid(void)` (RX non-empty), `bool multicore_fifo_wready(void)` (TX has room)
- `void multicore_fifo_drain(void)` — discard read FIFO.
- `void multicore_fifo_clear_irq(void)` — **only clears ROE/WOF interrupts; VLD requires a pop/drain to clear.**
- `uint32_t multicore_fifo_get_status(void)` bits: 3 ROE (read when empty, sticky, read ignored), 2 WOF (write when full, sticky, write ignored), 1 RDY (TX not full), 0 VLD (RX valid).
- Macro `SIO_FIFO_IRQ_NUM(core)`: **RP2040 has separate IRQs `SIO_IRQ_PROC0`/`SIO_IRQ_PROC1`; RP2350 shares `SIO_IRQ_PROC`** with different SIO output routed per core. Compile-time, unchecked.

### doorbell
Core can raise IRQs on itself or the other core (RP2350-era API).
- `void multicore_doorbell_claim(uint doorbell_num, uint core_mask)` — cooperative; hard-asserts if already claimed. `core_mask`: 0b01 core0, 0b10 core1, 0b11 both.
- `int multicore_doorbell_claim_unused(uint core_mask, bool required)` — returns doorbell number, or `PICO_ERROR_INSUFFICIENT_RESOURCES` if none free and `required == false` (panics if true).
- `void multicore_doorbell_unclaim(uint doorbell_num, uint core_mask)`
- static: `multicore_doorbell_set_other_core` / `clear_other_core` / `set_current_core` / `clear_current_core` / `is_set_current_core` / `is_set_other_core(uint doorbell_num)`
- Macro `DOORBELL_IRQ_NUM(doorbell_num)`.

### lockout
Force the other core to pause in a known state (victim runs a tight loop **from RAM with interrupts disabled**) — the mechanism behind flash-safe execution.
- Victim side: `void multicore_lockout_victim_init(void)` — hooks the intercore FIFO IRQ → **FIFO can no longer be used for anything else**; `multicore_lockout_victim_deinit(void)` unhooks it; `bool multicore_lockout_victim_is_initialized(uint core_num)` — **state persists across core resets** (except `multicore_reset_core1`), so re-init after resetting a previously initialized core.
- Locker side: `void multicore_lockout_start_blocking(void)`; `bool multicore_lockout_start_timeout_us(uint64_t timeout_us)` — true if victim locked out in time; `multicore_lockout_end_blocking(void)`; `bool multicore_lockout_end_timeout_us(uint64_t timeout_us)` — true = victim will leave lockout (end only blocks for the lockout mutex, doesn't wait for victim exit). **start_ functions are not nestable; must pair with end_.**
- `bool multicore_lockout_ready(void)` — safe to start from this core?
- Default leniency: `multicore_lockout_start_` succeeds on core 0 even if core 1 not launched/reset. Disable with `PICO_MULTICORE_LOCKOUT_BEFORE_CORE1_STARTED=0`. Never launch core 1 while core 0 is inside a lockout.

---

## pico_rand
### Purpose
Runtime random numbers: multiple entropy sources hashed into a 128-bit software PRNG state.

### Key API
- `void get_rand_128(rng_128_t *rand128)`, `uint64_t get_rand_64(void)`, `uint32_t get_rand_32(void)` — safe from either core or IRQ, but **may block a few µs waiting on entropy**.
- `typedef struct rng_128 rng_128_t`.

### Configuration (entropy/seed source defines)
Runtime mixing: `PICO_RAND_ENTROPY_SRC_ROSC` (needs ROSC running and CPU not clocked from ROSC; `PICO_RAND_ROSC_BIT_SAMPLE_COUNT` bits per mix; rate capped by `PICO_RAND_MIN_ROSC_BIT_SAMPLE_TIME_US`, default 10 µs ≈ 100 kbit/s), `PICO_RAND_ENTROPY_SRC_TIME` (64-bit µs timer), `PICO_RAND_ENTROPY_SRC_BUS_PERF_COUNTER`.
Seeding (first request): `PICO_RAND_SEED_ENTROPY_SRC_ROSC` (64 bits), `..._TIME`, `..._BOARD_ID` (via `pico_get_unique_board_id`), `..._RAM_HASH` (default: last 1 K of RAM — usually core 0 stack; undefined at power-up).
Performance: **seed ≈ 1 ms once; subsequent numbers 10–20 µs.** All entropy is hashed before application to PRNG state.

---

## pico_sha256 (RP2350 only)
### Purpose
Hardware-accelerated SHA-256 (RP2350). Single-user hardware: only one calculation at a time; start acquires an internal lock.

### Key API
- `int pico_sha256_try_start(pico_sha256_state_t *state, enum sha256_endianness endianness, bool use_dma)` — immediate `PICO_OK` or error if hardware busy.
- `int pico_sha256_start_blocking_until(state, endianness, use_dma, absolute_time_t until)` — wait up to `until`.
- `static int pico_sha256_start_blocking(state, endianness, use_dma)` — wait forever.
- `void pico_sha256_update(state, const uint8_t *data, size_t data_size_bytes)` — repeatable. **With DMA it may return before the copy completes: `data` must stay valid/unchanged until the next update or finish**, else the hash is corrupt.
- `void pico_sha256_update_blocking(state, data, size)` — returns only once data is no longer needed (safe to free/change).
- `void pico_sha256_finish(pico_sha256_state_t *state, sha256_result_t *out)` — finalizes and frees hardware.
- `void pico_sha256_cleanup(state)` — releases the internal hardware lock if held.

### Constants
`SHA256_BIG_ENDIAN` / `SHA256_LITTLE_ENDIAN` (data in and out); `SHA256_RESULT_BYTES`; `sha256_result_t` has `.bytes[]`.

```c
pico_sha256_state_t state;
if (pico_sha256_try_start(&state, SHA256_BIG_ENDIAN, true) == PICO_OK) {
    sha256_result_t result;
    pico_sha256_update(&state, some_data, sizeof some_data);
    pico_sha256_finish(&state, &result); // result.bytes[i], i < SHA256_RESULT_BYTES
}
```

---

## pico_status_led
### Purpose
Board-agnostic access to on-board LEDs (`PICO_DEFAULT_LED_PIN`, `CYW43_WL_GPIO_LED_PIN`, `PICO_DEFAULT_WS2812_PIN`). Single-color via `status_led_*`, colored (WS2812) via `colored_status_led_*`; on Pico W/2 W the single-color LED hangs off the WiFi chip → needs an async_context.

### Key API
- `bool status_led_init(void)` — may create its own async_context; **only one async_context per app may talk to the WiFi chip**, so if you already have one (e.g. from `cyw43_arch_init`) call `bool status_led_init_with_context(struct async_context *context)` instead. Must be called before any other status_led function.
- `void status_led_deinit(void)`
- `static bool status_led_set_state(bool)` / `status_led_get_state(void)` — false if unsupported.
- `static bool status_led_supported(void)`, `static bool status_led_via_colored_status_led(void)`
- Colored: `bool colored_status_led_set_state(bool)`, `colored_status_led_get_state(void)`, `bool colored_status_led_set_on_with_color(uint32_t color /*0xWWRRGGBB*/)`, `uint32_t colored_status_led_get_on_color(void)`, `static bool colored_status_led_supported(void)`. All no-op/false without `PICO_DEFAULT_WS2812_PIN`.
- Macros: `PICO_COLORED_STATUS_LED_COLOR_FROM_RGB(r,g,b) (((r)<<16)|((g)<<8)|(b))`, `PICO_COLORED_STATUS_LED_COLOR_FROM_WRGB(w,r,g,b)` (white ignored if unsupported).

### Configuration
`PICO_STATUS_LED_AVAILABLE=0` / `PICO_COLORED_STATUS_LED_AVAILABLE=0` disable use; `PICO_STATUS_LED_VIA_COLORED_STATUS_LED` routes single-color API to the colored LED.

---

## pico_stdlib
### Purpose
Aggregation for typical executables: `hardware_divider`, `hardware_gpio`, `hardware_uart`, `pico_runtime`, `pico_platform`, `pico_stdio`, `pico_time`, `pico_util`.
- `void setup_default_uart(void)` — UART 0, TX GPIO 0, RX GPIO 1, 115200; initializes stdin/stdout over UART if `pico_stdio_uart` linked. Configurable: `PICO_DEFAULT_UART_INSTANCE`, `PICO_DEFAULT_UART_BAUD_RATE`, `PICO_DEFAULT_UART_TX_PIN`, `PICO_DEFAULT_UART_RX_PIN`.

---

## pico_sync
### Purpose
Synchronization primitives. Module split: `critical_section`, `lock_core`, `mutex`, `sem`.

### critical_section — cross-core AND IRQ-safe, short-lived
Non-reentrant. Spin lock excludes the other core; interrupts disabled on calling core while held → **keep the held region as short as possible**.
- `typedef struct __packed_aligned critical_section critical_section_t`
- `void critical_section_init(critical_section_t*)` — system-assigned spin lock number; `critical_section_init_with_lock_num(crit_sec, uint lock_num)` — **required if you nest critical sections** (different lock numbers).
- `static void critical_section_enter_blocking(crit_sec)` / `static void critical_section_exit(crit_sec)` (__force_inline)
- `void critical_section_deinit(crit_sec)` — only frees lock assigned by `critical_section_init` (not for `..._with_lock_num`).
- `static bool critical_section_is_initialized(crit_sec)`

### lock_core — base primitive internals
`lock_core_t` holds a spin lock protecting only the primitive's internal state — **never still held on return from any primitive function**. Blocking = unlock spin lock then WFE; notify = unlock then SEV (overridable for RTOS):
- `lock_internal_spin_unlock_with_wait(lock, save)` → `spin_unlock(...), __wfe()`
- `lock_internal_spin_unlock_with_notify(lock, save)` → `spin_unlock(...), __sev()`
- `lock_internal_spin_unlock_with_best_effort_wait_or_timeout(lock, save, until)` → returns true if timeout reached
- `lock_internal_spin_unlock_maybe_notify(lock, save, others_may_proceed)` — propagation helper when notify can't be guaranteed to wake all earlier waiters.
- `LOCK_INTERNAL_SPIN_UNLOCK_WITH_NOTIFY_WAKES_ALL = 1` by default (SDK SEV/WFE); **FreeRTOS port overrides consume a shared event-group bit (xClearOnExit), so each notify wakes exactly one waiter** — the SDK compensates with extra notifications unless you redefine to 1.
- `sync_internal_yield_until_before(until)` — no-op by default; RTOS hook to yield until just before a deadline.
- `lock_owner_id_t` = `int8_t` (default: core number); `LOCK_INVALID_OWNER_ID` = -1; `lock_get_caller_owner_id()` = `get_core_num()`.
- `void lock_init(lock_core_t *core, uint lock_num)` — lock_num need not be globally unique (only contention risk).

### mutex — cross-core, may run long, NOT IRQ-safe for blocking calls
Owner is the acquiring core (plain SDK). `mutex_t` is **non-recursive — re-entering deadlocks**; `recursive_mutex_t` supports nesting with extra overhead. Blocking `mutex_*` from an IRQ is a bad idea; `mutex_try_enter`/`recursive_mutex_try_enter` are OK from IRQ if skipping is acceptable.
- Init: `void mutex_init(mutex_t*)`, `void recursive_mutex_init(recursive_mutex_t*)`; static: `auto_init_mutex(name)` / `auto_init_recursive_mutex(name)` (`.mutex_array` section, runtime-init).
- Enter: `mutex_enter_blocking(mtx)`; `bool mutex_try_enter(mtx, uint32_t *owner_out)`; `bool mutex_try_enter_block_until(mtx, absolute_time_t)` (immediate false if owned **by the caller**); `bool mutex_enter_block_until(mtx, absolute_time_t)`; `bool mutex_enter_timeout_ms(mtx, uint32_t)` / `..._timeout_us(...)`; recursive variants mirror all of these (and return true if caller already owns).
- Exit: `mutex_exit(mtx)` / `recursive_mutex_exit(mtx)`; `static bool mutex_is_initialized(mtx)`.
- `PICO_MUTEX_ENABLE_SDK120_COMPATIBILITY=1` lets plain mutex act recursive (legacy, will be removed).
Rule of thumb: mutex for long-held cross-core data; critical_section when IRQs also touch the data.

### sem
- `typedef struct semaphore semaphore_t`; `void sem_init(sem, int16_t initial_permits, int16_t max_permits)`.
- `int sem_available(sem)`; `bool sem_release(sem)` — true if permits increased; **capped at max_permits** though release may be called any number of times; `void sem_reset(sem, int16_t permits)`.
- Acquire: `sem_acquire_blocking(sem)`; `bool sem_try_acquire(sem)`; `bool sem_acquire_timeout_ms/us(sem, uint32_t)`; `bool sem_acquire_block_until(sem, absolute_time_t)` — all true = acquired.
- From IRQ, prefer only releasing (never blocking-acquiring).

---

## pico_time
### Purpose
Timestamps, sleeping, timed callbacks on top of the hardware timer. **The hardware timer must stay untouched and monotonically increasing at 1 µs/tick** — all SDK timeouts/sleeps depend on it.

### timestamp
- `typedef uint64_t absolute_time_t` — µs since boot; opaque (compile-checked) only with `PICO_OPAQUE_ABSOLUTE_TIME_T=1` (SDK ≥2.0 default is plain uint64_t).
- `static absolute_time_t get_absolute_time(void)`; conversions `to_us_since_boot(t)`, `update_us_since_boot(t*, uint64_t)` (`us_since_boot` must fit signed 64-bit), `from_us_since_boot(uint64_t)`, `to_ms_since_boot(t)` → uint32_t, `to_ms_64_since_boot(t)` → uint64_t.
- Arithmetic: `delayed_by_us(t, uint64_t)`, `delayed_by_ms(t, uint32_t)`, `make_timeout_time_us(uint64_t)`, `make_timeout_time_ms(uint32_t)`, `absolute_time_diff_us(from, to)` → int64_t (**watch overflow diffing against `at_the_end_of_time`**), `absolute_time_min(a, b)`.
- Sentinels: `at_the_end_of_time` = `0x7fffffff_ffffffff` µs (not max; avoids signed overflow; ~300k years), `nil_time`; checks `is_at_the_end_of_time(t)`, `is_nil_time(t)`.

### sleep
`void sleep_until(absolute_time_t target)`, `void sleep_us(uint64_t us)`, `void sleep_ms(uint32_t ms)` — lower-power WFE sleeps; **do not call from an IRQ handler**. They need the default alarm pool: if `PICO_TIME_DEFAULT_ALARM_POOL_DISABLED=1` or the pool is full, they degrade to **busy waits**. `busy_wait_*` equivalents may return slightly earlier after the target.
- `bool best_effort_wfe_or_timeout(absolute_time_t timeout_timestamp)` — true when the timeout is reached; returns immediately (busy loop) when the pool is disabled/full. Always use inside a loop checking an event/condition; processor events are shared.

### alarm (IRQ callbacks)
Alarm pools: each pool backs onto one of the four hardware `timer_alarm`s → **max 4 pools**. Callbacks run **from the timer_alarm IRQ on the core the pool was created on** (except when firing before/during the add call, unless `force_in_context`). Keep callbacks short.
- Types: `typedef int32_t alarm_id_t` (`<0` = error, `>0` = id, `0` = time passed and `fire_if_past == false`); `typedef int64_t (*alarm_callback_t)(alarm_id_t id, void *user_data)` — **return `<0` to reschedule that many µs from the previously scheduled fire time; `>0` to reschedule that many µs from now; `0` to stop**.
- Pool: `alarm_pool_t *alarm_pool_create(uint timer_alarm_num, uint max_timers)` (hard-asserts if `timer_alarm_num` claimed) / `alarm_pool_create_with_unused_hardware_alarm(uint max_timers)` (asserts if nothing free); `uint alarm_pool_timer_alarm_num(pool)`; `uint alarm_pool_core_num(pool)`; `void alarm_pool_destroy(pool)` — **must be called from the creating core**.
- Add: `alarm_id_t alarm_pool_add_alarm_at(pool, absolute_time_t time, alarm_callback_t, void*, bool fire_if_past)`; static `alarm_pool_add_alarm_in_us(pool, uint64_t us, ...)` / `..._in_ms(pool, uint32_t ms, ...)`; `alarm_pool_add_alarm_at_force_in_context(pool, time, cb, user_data)` — guarantees callback runs on pool's core even if time already passed. All are safe to call from IRQs and either core.
- Cancel/query: `bool alarm_pool_cancel_alarm(pool, alarm_id_t)`; `int64_t alarm_pool_remaining_alarm_time_us(pool, id)` / `int32_t ..._ms` — `<0` if not in progress/passed; ms clamps to `INT32_MAX`.
- Default-pool shortcuts: `add_alarm_at`, `add_alarm_in_us`, `add_alarm_in_ms`, `cancel_alarm`, `remaining_alarm_time_*`; `alarm_pool_get_default(void)`; `void alarm_pool_init_default(void)`.

### Configuration
- `PICO_TIME_DEFAULT_ALARM_POOL_DISABLED` (default 0) — disabling removes default-pool methods from the API and makes sleeps/timeouts busy waits.
- `PICO_TIME_DEFAULT_ALARM_POOL_HARDWARE_ALARM_NUM 3` — timer alarm used by default pool (on core 0).
- `PICO_TIME_DEFAULT_ALARM_POOL_MAX_TIMERS 16` — bounded by `PICO_PHEAP_MAX_ENTRIES` (default 255), as are all pools' `max_timers`.
- Alarm IDs are eventually reused (implementation defers reuse by hundreds of IDs) — revalidate before cancelling stale IDs.

```c
bool cb(repeating_timer_t *rt) { /* ... */ return true; }   // true = keep repeating
repeating_timer_t rt;
add_repeating_timer_ms(-100, cb, NULL, &rt);  // negative: fixed 100 ms start-to-start
// positive delay = gap between callback END and next start; 0 treated as 1 us
cancel_repeating_timer(&rt);
```

### repeating_timer
- `typedef bool (*repeating_timer_callback_t)(repeating_timer_t *rt)` — return true to continue, false to stop. IRQ context.
- `bool alarm_pool_add_repeating_timer_us(alarm_pool_t *pool, int64_t delay_us, cb, void *user_data, repeating_timer_t *out)` — false if no alarm slots. Static `alarm_pool_add_repeating_timer_ms(pool, int32_t ms, ...)`, and default-pool `add_repeating_timer_us(int64_t delay_us, ...)` / `add_repeating_timer_ms(int32_t ms, ...)`.
- `bool cancel_repeating_timer(repeating_timer_t *timer)` — false if it didn't exist.
- **The caller-owned `repeating_timer_t *out` must outlive the timer — beware stack storage.**

---

## pico_unique_id
### Purpose
64-bit board unique ID, cached before main. RP2040: read from external NOR flash unique ID (RP2040 silicon itself has none; 1:1 flash↔chip association); `PICO_NO_FLASH` builds → all `0xEE`. **RP2350: read from OTP at boot.** Pre-main injection avoids the hardware_flash requirement to disable flash-resident IRQs at call time.

### Key API
- `void pico_get_unique_board_id(pico_unique_board_id_t *id_out)` — 64-bit ID.
- `void pico_get_unique_board_id_string(char *id_out, uint len)` — NUL-terminated hex; for full ID `len >= 2 * PICO_UNIQUE_BOARD_ID_SIZE_BYTES + 1`.
- `PICO_UNIQUE_BOARD_ID_INIT_PRIORITY` (default 1000, valid 101–65535, -1 = after all) — controls static-init order for C++ consumers.

---

## pico_usb_reset
### Purpose
Reset the RP chip over USB. **Included by default with `pico_stdio_usb` when not using TinyUSB directly.** For direct-TinyUSB projects: link `pico_usb_reset` + include `pico/usb_reset.h`; define `PICO_ENABLE_USB_RESET_VIA_VENDOR_INTERFACE=1`; add `TUD_RPI_RESET_DESCRIPTOR(ITF_NUM, STR_IDX)` (length `TUD_RPI_RESET_DESC_LEN`) to descriptors; merge `usb_reset_interface_driver` into an existing `usbd_app_driver_get_cb` or define `PICO_USB_RESET_INCLUDE_DEFAULT_APP_DRIVER_CB=1`; for Microsoft OS 2.0 descriptors add `RPI_RESET_MS_OS_20_DESCRIPTOR(ITF_NUM)` (length `RPI_RESET_MS_OS_20_DESC_LEN`) or define `PICO_USB_RESET_SUPPORT_MS_OS_20_DESCRIPTOR=1` + `PICO_USB_RESET_MS_OS_20_DESCRIPTOR_ITF=<ITF_NUM>`.

---

## pico_util
### Purpose
Data structures and utilities: `datetime`, `fixed_bitset`, `pheap`, `queue`.

### datetime
- `struct tm *pico_localtime_r(const time_t *time, struct tm *tm)` and `time_t pico_mktime(struct tm *tm)` — call the C library versions by default but are **weak**: override to save binary size. These are the conversion functions `pico_aon_timer` leans on.

### fixed_bitset
Compile-time-sized bitset.
- `typedef fixed_bitset_type(N) my_bitset_t;` — layout: `uint16_t size; uint16_t word_size; uint32_t words[(N + 31) / 32];`
- `fixed_bitset_init(ptr, type, N, fill)` macro (asserts sizeof matches `fixed_bitset_sizeof_for(N)`; memset words to 0xff/0); `fixed_bitset_with_fill(type, N, fill)` expression returning an initialized bitset.
- Ops (mostly static inline, return the bitset): `fixed_bitset_set/clear/flip(bitset, uint bit_index)`, `fixed_bitset_get(const, idx)` → bool, `..._set_all/clear_all`, `fixed_bitset_flip_all`, `fixed_bitset_is_empty` → bool, `fixed_bitset_equal(const, const)` → bool, `fixed_bitset_read_word/write_word(bitset, uint word_num, [uint32_t value])`, `fixed_bitset_size` / `fixed_bitset_word_size`.

### pheap (pairing heap)
Stores only node linkage — **user keeps a companion array** indexed by `pheap_node_id_t` and supplies the comparator. **Not concurrent-safe**; external protection required. `max_nodes` is bounded by `PICO_PHEAP_MAX_ENTRIES` (default 255 — IDs are one byte). Returned IDs from removals may be reused → copy companion data before further heap ops.
- `typedef bool (*pheap_comparator)(void *user_data, pheap_node_id_t a, pheap_node_id_t b)` — true if `a < b`; ordering must be stable call-to-call.
- `pheap_t *ph_create(uint max_nodes, pheap_comparator, void *user_data)` (C-heap alloc); static alternative: `PHEAP_DEFINE_STATIC(name, _max_nodes)` then `ph_post_alloc_init(heap, max_nodes, comparator, user_data)`.
- `static pheap_node_id_t ph_new_node(heap)` — **0 if full**; `static pheap_node_id_t ph_insert_node(heap, id)` — returns new head id; `static pheap_node_id_t ph_peek_head(heap)`; `pheap_node_id_t ph_remove_head(heap, bool free)` (free=false keeps id allocatable for reinsertion); `static pheap_node_id_t ph_remove_and_free_head(heap)`; `bool ph_remove_and_free_node(heap, id)` (arbitrary node, costlier); `static bool ph_contains_node(heap, id)` (inserted vs merely allocated); `static void ph_free_node(heap, id)`; `void ph_clear(heap)`; `void ph_destroy(heap)` (only for `ph_create` heaps); `void ph_dump(heap, dump_key_cb, user_data)`.

### queue (multi-core + IRQ safe; values are copied in)
- `static bool queue_init(queue_t *q, uint element_size, uint element_count)` — false on alloc failure; allocates (possibly shared) spin lock. `bool queue_init_with_spinlock(q, element_size, element_count, uint spinlock_num)` for sharing a spinlock.
- Non-blocking (IRQ-safe, prefer in IRQ): `bool queue_try_add(q, const void *data)`, `bool queue_try_remove(q, void *data)`, `bool queue_try_peek(q, void *data)` — false when full/empty.
- Blocking: `queue_add_blocking(q, const void *data)` (blocks while full), `queue_remove_blocking(q, void *data)` and `queue_peek_blocking(q, void *data)` (block while empty; `data` may be NULL to discard/ignore).
- Inspection: `static uint queue_get_level(q)` (safe), `queue_get_level_unsafe(q)` (**no spinlock — wrong under concurrency unless externally locked**), `queue_is_empty`/`queue_is_full` (interrupt + multicore safe), `void queue_free(q)` (frees internal storage, not the `queue_t` itself).

---

## Cross-cutting rules (recap)
- **Time units**: absolute_time_t and FIFO/sha/rand timeouts are µs; sleep_ms / make_timeout_time_ms / repeating timer *_ms variants are ms. alarm `remaining_*_ms` clamps to INT32_MAX.
- **Blocking vs IRQ**: `sleep_*` and blocking mutex/queue/FIFO ops must not run in IRQs; alarm + repeating_timer callbacks, i2c slave handler, and async_context threadsafe_background workers are IRQ contexts.
- **Default alarm pool** backs low-power sleeps and timeouts; disabling or filling it silently degrades them to busy waits.
- **RP2040-only**: `rp2040_usb_device_enumeration_fix`, RTC-backed AON timer, `low_power_set_external_clock_source`, `DORMANT_CLOCK_SOURCE_RTC`, separate SIO FIFO IRQs per core, flash unique ID.
- **RP2350-only**: pico_sha256, Pstate mode, doorbells, `DORMANT_CLOCK_SOURCE_LPOSC`, OTP-based unique ID, powman AON timer, shared SIO_IRQ_PROC.
- **Flash writes**: use `flash_safe_execute` (+ `flash_safe_execute_core_init()` on multicore-launched core 1) or multicore lockout.
