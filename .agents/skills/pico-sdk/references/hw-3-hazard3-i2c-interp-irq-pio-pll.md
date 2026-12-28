# hardware_hazard3, hardware_i2c, hardware_interp, hardware_irq, hardware_pio, hardware_pll — SDK book pp.191–280

Source: `knowledge/slices/pp191-280.txt` (chapter 5.1 Hardware APIs, libraries 5.1.12–5.1.17; also tail of hardware_gpio `gpio_xor_mask*`, and start of hardware_powman/psram which are covered by other digests).

---

## hardware_hazard3 (RP2350 only)

### Purpose / when to reach for it
- Accessors for Hazard3-specific RISC-V CSRs and intrinsics for Hazard3 **custom instructions** — only relevant when `PICO_PLATFORM` selects the RISC-V (RP2350 Hazard3) cores.
- Feature/extension macros are set based on `PICO_PLATFORM` macros; the intrinsics are implemented per the feature macros in `hardware/hazard3/features.h`.
- When a relevant feature is not present, intrinsics **fall back on an RV32I equivalent if possible** — so code using them can remain portable across cores that lack the extension.

### Key API
- Documentation for this library in the book is a prose section only (intrinsics/asm macros); no function tables listed on these pages.

### Gotchas
- Guard use with the Hazard3 feature macros, not just `PICO_PLATFORM == rp2350` — individual extensions vary.
- Note: per hardware_irq docs, RP2350 IRQ priority handling on Hazard3 uses the same (inverted, ARM-style) ordering as ARM M33 — see the hardware_irq section below.

---

## hardware_i2c

### Purpose / when to reach for it
- Two-wire bus (SDA + SCL), 7-bit addressing, device as transmitter/receiver, controller as master or slave. The API toggles the R/W bit for you: **pass the 7-bit address raw** (do not pre-shift it).
- Each chip has 2 I2C controllers (`i2c0`, `i2c1`). Pins via GPIO muxing (datasheet table); each controller pin connects to exactly one GPIO.
- Controller does **NOT support High-speed or Ultra-fast mode** — fastest is **fast mode plus, up to 1000 kb/s**.
- Default mode after `i2c_init` is master; switch to slave with `i2c_set_slave_mode`.

### Key API
```c
uint  i2c_init(i2c_inst_t *i2c, uint baudrate);            // known state + enable; returns ACTUAL baudrate
void  i2c_deinit(i2c_inst_t *i2c);                         // disable; must re-init before reuse
uint  i2c_set_baudrate(i2c_inst_t *i2c, uint baudrate);    // returns actual rate; not always exact
void  i2c_set_slave_mode(i2c_inst_t *i2c, bool slave, uint8_t addr); // addr used when slave==true

// Master transfers (blocking)
int i2c_write_blocking(i2c_inst_t *i2c, uint8_t addr, const uint8_t *src, size_t len, bool nostop);
int i2c_read_blocking (i2c_inst_t *i2c, uint8_t addr, uint8_t *dst, size_t len, bool nostop);
// -> number of bytes, or PICO_ERROR_GENERIC (addr not ACKed / no device)
// nostop=true: no Stop issued; next transfer begins with a Restart (bus retained)

// Timeout variants
int i2c_write_blocking_until(i2c_inst_t *i2c, uint8_t addr, const uint8_t *src, size_t len, bool nostop, absolute_time_t until);
int i2c_read_blocking_until (i2c_inst_t *i2c, uint8_t addr, uint8_t *dst, size_t len, bool nostop, absolute_time_t until);
static int i2c_write_timeout_us(i2c_inst_t *i2c, uint8_t addr, const uint8_t *src, size_t len, bool nostop, uint timeout_us);
static int i2c_read_timeout_us (i2c_inst_t *i2c, uint8_t addr, uint8_t *dst, size_t len, bool nostop, uint timeout_us);
// -> PICO_ERROR_TIMEOUT additionally possible

// Burst: no stop AND no restart on next op — consecutive bytes without re-sending address/stop
int i2c_write_burst_blocking(i2c_inst_t *i2c, uint8_t addr, const uint8_t *src, size_t len);
int i2c_read_burst_blocking (i2c_inst_t *i2c, uint8_t addr, uint8_t *dst, size_t len);

// Raw FIFO (mainly slave mode; non-blocking, assume FIFO not full/empty)
static void   i2c_write_byte_raw(i2c_inst_t *i2c, uint8_t value);
static uint8_t i2c_read_byte_raw(i2c_inst_t *i2c);
static void   i2c_write_raw_blocking(i2c_inst_t *i2c, const uint8_t *src, size_t len);
static void   i2c_read_raw_blocking (i2c_inst_t *i2c, uint8_t *dst, size_t len);

// Non-blocking capacity probes
static size_t i2c_get_write_available(i2c_inst_t *i2c); // bytes writable w/o blocking (0 = none)
static size_t i2c_get_read_available (i2c_inst_t *i2c); // bytes readable w/o blocking

// Plumbing
static uint          i2c_get_index(i2c_inst_t *i2c);            // 0 or 1
static i2c_hw_t     *i2c_get_hw(i2c_inst_t *i2c);               // raw register struct
static i2c_inst_t   *i2c_get_instance(uint num);
static uint          i2c_get_dreq(i2c_inst_t *i2c, bool is_tx); // DMA pacing DREQ
```
Macros (compile-time, no param checking): `I2C_NUM(i2c)`, `I2C_INSTANCE(num)`, `I2C_IS_INSTANCE(i2c)`, `I2C_DREQ_NUM(i2c, is_tx)`, `I2C_RESET_NUM(i2c)`. Instances: `i2c0_inst`, `i2c1_inst` (usable identifiers e.g. `i2c0`/`i2c1`).

### Constants / types that matter
- Speeds: standard 100 kHz, fast 400 kHz, fast-mode-plus up to 1000 kb/s — **no HS/UF mode in hardware**.
- Errors: `PICO_ERROR_GENERIC` (NACK/no device), `PICO_ERROR_TIMEOUT`.
- Board config: `i2c_default`, `PICO_DEFAULT_I2C_SDA_PIN`, `PICO_DEFAULT_I2C_SCL_PIN`.
- Reserved addresses (bus scan should skip): `000 0xxx` and `111 1xxx` → `(addr & 0x78) == 0 || (addr & 0x78) == 0x78`.

### Configuration / typical setup
```c
i2c_init(i2c_default, 100 * 1000);
gpio_set_function(PICO_DEFAULT_I2C_SDA_PIN, GPIO_FUNC_I2C);
gpio_set_function(PICO_DEFAULT_I2C_SCL_PIN, GPIO_FUNC_I2C);
gpio_pull_up(PICO_DEFAULT_I2C_SDA_PIN);
gpio_pull_up(PICO_DEFAULT_I2C_SCL_PIN);
bi_decl(bi_2pins_with_func(PICO_DEFAULT_I2C_SDA_PIN, PICO_DEFAULT_I2C_SCL_PIN, GPIO_FUNC_I2C)); // picotool info
```

### Gotchas
- **Per-byte sub-timeout**: for `*_timeout_us` / `*_blocking_until`, an individual timeout of `total_timeout / len` is applied **per byte**. If the first (or any) byte stalls longer than that sub-timeout, the function returns `PICO_ERROR_TIMEOUT` early — a long transfer gets a tighter per-byte deadline than the total you asked for.
- `nostop=true` keeps the bus (next op uses Restart); burst variants force this behavior implicitly for back-to-back access.
- `i2c_write_raw_blocking`/`i2c_read_raw_blocking` bypass the address framing — designed for slave mode.
- Bus scan probe pattern: `i2c_read_blocking(i2c, addr, &rxdata, 1, false)` — `ret < 0` means absent.

---

## hardware_interp (Hardware Interpolator)

### Purpose / when to reach for it
- Each **core** has two interpolators (`INTERP0`, `INTERP1`); they fuse shift+mask+add into one cycle, freeing CPU cycles and registers in tight loops.
- SDK uses them heavily for audio; also good for quantization/dithering, table-lookup address generation, affine texture mapping, decompression, linear feedback. (See datasheet for HW detail.)

### Key API
```c
// Claims (cooperative ownership; claim panics if already claimed)
void interp_claim_lane(interp_hw_t *interp, uint lane);            // lane 0 or 1
void interp_claim_lane_mask(interp_hw_t *interp, uint lane_mask);  // only bits 0 and 1 valid
void interp_unclaim_lane(interp_hw_t *interp, uint lane);
void interp_unclaim_lane_mask(interp_hw_t *interp, uint lane_mask);
bool interp_lane_is_claimed(interp_hw_t *interp, uint lane);

// Registers
static void     interp_set_base(interp_hw_t *i, uint index, uint32_t val); // index 0, 1 or 2
static uint32_t interp_get_base(interp_hw_t *i, uint index);
static void     interp_set_base_both(interp_hw_t *i, uint32_t val); // low16->BASE0, high16->BASE1, sign-extended per-lane if SIGNED
static void     interp_set_accumulator(interp_hw_t *i, uint lane, uint32_t val);
static uint32_t interp_get_accumulator(interp_hw_t *i, uint lane);
static void     interp_add_accumulator(interp_hw_t *i, uint lane, uint32_t val); // atomic add

// Results: POP also writes lane results to BOTH accumulators (updates state); PEEK does not
static uint32_t interp_pop_lane_result (interp_hw_t *i, uint lane);
static uint32_t interp_peek_lane_result(interp_hw_t *i, uint lane);
static uint32_t interp_pop_full_result (interp_hw_t *i);
static uint32_t interp_peek_full_result(interp_hw_t *i);
static uint32_t interp_get_raw(interp_hw_t *i, uint lane); // raw shift+mask value; BASE0/BASE1 NOT added

// Force bits: ORed into bits 29:28 of the result presented to the CPU (no effect on internal datapath).
// Value range 0-3. Handy for building flash/SRAM pointer sequences (saves an OR/add).
static void interp_set_force_bits(interp_hw_t *i, uint lane, uint bits);

// Context save/restore (borrow an interpolator temporarily)
void interp_save(interp_hw_t *interp, interp_hw_save_t *saver);
void interp_restore(interp_hw_t *interp, interp_hw_save_t *saver);
```

### Lane config (`interp_config` module)
```c
static interp_config interp_default_config(void);
static void interp_config_set_shift       (interp_config *c, uint shift);          // bits accumulator shifted before masking
static void interp_config_set_mask        (interp_config *c, uint mask_lsb, uint mask_msb); // bits allowed through
static void interp_config_set_cross_input (interp_config *c, bool cross_input);    // other lane's ACCUM into this lane's shift+mask
static void interp_config_set_cross_result(interp_config *c, bool cross_result);   // other lane's RESULT into this lane's ACCUM on POP
static void interp_config_set_signed      (interp_config *c, bool _signed);        // sign-extend shifted/masked value before +BASE1
static void interp_config_set_add_raw     (interp_config *c, bool add_raw);        // bypass mask+shift for LANE0 result (FULL unaffected)
static void interp_config_set_blend       (interp_config *c, bool blend);
static void interp_config_set_clamp       (interp_config *c, bool clamp);          // INTERP1 only
static void interp_config_set_force_bits  (interp_config *c, uint bits);           // 0-3
static void interp_set_config(interp_hw_t *interp, uint lane, interp_config *config); // may panic on lane-invalid item
```

### Mode table (what each special mode does)
| Mode | Effect |
|---|---|
| `add_raw` | mask+shift bypassed for **LANE0** result; does not affect FULL result. Cross-input mux is *before* the bypass, so `cross_input` still applies. |
| `blend` | LANE1 result = linear interpolation between BASE0 and BASE1, controlled by the **8 LSBs of lane1 shift+mask value** (fraction 0..255/256ths). LANE0 result has **no BASE0 added** (yields only those 8 LSBs). FULL = BASE2 + lane0 shift+mask (no lane1 term). Lane1's SIGNED flag controls signed/unsigned interpolation. |
| `clamp` (INTERP1 only) | LANE0 result = shifted+masked ACCUM0 clamped to lower bound BASE0, upper bound BASE1; signedness per `LANE0_CTRL_SIGNED`. |
| `cross_input` | Other lane's accumulator feeds this lane's shift+mask hardware. |
| `cross_result` | Other lane's result feeds this lane's accumulator on POP. |
| `signed` | Shifted+masked accumulator sign-extended to 32 bits before adding BASE1; PEEK/POP lane results appear sign-extended. |

### Gotchas
- `interp_claim_lane` panics on double-claim; claim/restore lanes around library use (audio etc. claims lanes).
- `blend` requires lane-1 config and changes semantics of lane0/FULL — don't enable casually.
- Defaults from `interp_default_config()` are not "neutral for any program" — always set shift+mask explicitly.

---

## hardware_irq

### Purpose / when to reach for it
- Hardware interrupt handling: enable/disable, priority, handler registration (runtime), software/user IRQs. RP2040 = ARM NVIC, IRQ numbers 0–31 (only 0–25 wired; 26–31 tied to zero, usable as spare/user). RP2350 numbers 0–51 (see table).
- One NVIC per core; same lines routed to both, **except IO interrupts** (one per bank per core, fully independent).
- **All IRQ APIs affect the executing core only.** Do not enable the same shared IRQ number on both cores (races/starvation); disabling IRQs on one core does not disable them on the other.

### Key API
```c
typedef void (*irq_handler_t)(void);   // ARM EABI register-saving conventions apply

void irq_set_enabled(uint num, bool enabled);
bool irq_is_enabled(uint num);
void irq_set_mask_enabled(uint32_t mask, bool enabled);
void irq_set_mask_n_enabled(uint n, uint32_t mask, bool enabled); // n==0 -> IRQ 0..31, n==1 -> 32..63 (RP2350)
uint32_t irq_get_mask(void);
uint32_t irq_get_mask_n(uint n);

void irq_set_exclusive_handler(uint num, irq_handler_t handler); // asserts if ANY handler already installed
irq_handler_t irq_get_exclusive_handler(uint num);               // NULL if none or if shared handlers installed
void irq_add_shared_handler(uint num, irq_handler_t handler, uint8_t order_priority);
void irq_remove_handler(uint num, irq_handler_t handler);        // asserts if not installed; only call from user code or the handler itself
bool irq_has_handler(uint num);
bool irq_has_shared_handler(uint num);
irq_handler_t irq_get_vtable_handler(uint num);                  // current entry in executing core's VTOR table

void irq_set_priority(uint num, uint8_t hardware_priority);
uint irq_get_priority(uint num);

static void irq_clear(uint int_num);   // ONLY useful for software IRQs not connected to HW (e.g. RP2040 26-31); HW IRQ state is cleared via HW registers
void irq_set_pending(uint num);        // force pending (don't use for hardware-connected IRQs)

// User/spare IRQs — core-local, NOT for inter-core communication
void user_irq_claim(uint irq_num);                 // from FIRST_USER_IRQ up
int  user_irq_claim_unused(bool required);         // returns IRQ number, or -1 if !required and none free
void user_irq_unclaim(uint irq_num);               // customary to disable IRQ + remove handler first
```

### Handler registration rules (three ways)
1. **`irq_add_shared_handler`** — for multiplexed IRQs (GPIO bank, DMA, PIO). Each handler must check and clear its own hardware source. Handlers run in sequence ordered by `order_priority` (higher called first; ties undefined order). Asserts if an exclusive handler exists, or if `PICO_MAX_SHARED_IRQ_HANDLERS` (total across all IRQs on both cores) would be exceeded.
2. **`irq_set_exclusive_handler`** — single-source IRQs or when nothing else may share; asserts if any handler already installed.
3. **Static definition** (e.g. `void isr_dma_0()`) — makes it the handler at link time; cannot be changed at runtime, can cause link conflicts, no perf benefit. Generally avoid.

### Constants / priority rules that matter
- Priority: **numerically lower = higher priority**, range 0–255. All IRQ priorities initialized to `PICO_DEFAULT_IRQ_PRIORITY` (defaults **0x80**) by the SDK runtime.
- Only top **2 bits** significant on RP2040 Cortex-M0+; top **4 bits** on RP2350 (M33 or Hazard3). The API uses the same inverted ordering on RISC-V.
- **`order_priority` is the opposite convention**: higher value = called earlier (vs `irq_set_priority` where lower = more urgent). Use `PICO_SHARED_IRQ_HANDLER_DEFAULT_ORDER_PRIORITY` (middle of range) if unsure.

### Interrupt number tables (condensed)
- **RP2040** (`irq_num_rp2040`, typedef `irq_num_t`): `TIMER_IRQ_0..3`=0–3, `PWM_IRQ_WRAP`=4, `USBCTRL_IRQ`=5, `XIP_IRQ`=6, `PIO0_IRQ_0`=7, `PIO0_IRQ_1`=8, `PIO1_IRQ_0`=9, `PIO1_IRQ_1`=10, `DMA_IRQ_0`=11, `DMA_IRQ_1`=12, `IO_IRQ_BANK0`=13, `IO_IRQ_QSPI`=14, `SIO_IRQ_PROC0`=15, `SIO_IRQ_PROC1`=16, `CLOCKS_IRQ`=17, `SPI0_IRQ`=18, `SPI1_IRQ`=19, `UART0_IRQ`=20, `UART1_IRQ`=21, `ADC_IRQ_FIFO`=22, `I2C0_IRQ`=23, `I2C1_IRQ`=24, `RTC_IRQ`=25, `SPARE_IRQ_0..5`=26–31, `IRQ_COUNT`.
- **RP2350** (`irq_num_rp2350`): `TIMER0_IRQ_0..3`=0–3, `TIMER1_IRQ_0..3`=4–7, `PWM_IRQ_WRAP_0`=8, `PWM_IRQ_WRAP_1`=9, `DMA_IRQ_0..3`=10–13, `USBCTRL_IRQ`=14, `PIO0_IRQ_0`=15, `PIO0_IRQ_1`=16, `PIO1_IRQ_0`=17, `PIO1_IRQ_1`=18, `PIO2_IRQ_0`=19, `PIO2_IRQ_1`=20, `IO_IRQ_BANK0`=21, `IO_IRQ_BANK0_NS`=22, `IO_IRQ_QSPI`=23, `IO_IRQ_QSPI_NS`=24, `SIO_IRQ_FIFO`=25, `SIO_IRQ_BELL`=26, `SIO_IRQ_FIFO_NS`=27, `SIO_IRQ_BELL_NS`=28, `SIO_IRQ_MTIMECMP`=29, `CLOCKS_IRQ`=30, `SPI0_IRQ`=31, `SPI1_IRQ`=32, `UART0_IRQ`=33, `UART1_IRQ`=34, `ADC_IRQ_FIFO`=35, `I2C0_IRQ`=36, `I2C1_IRQ`=37, `OTP_IRQ`=38, `TRNG_IRQ`=39, `PROC0_IRQ_CTI`=40, `PROC1_IRQ_CTI`=41, `PLL_SYS_IRQ`=42, `PLL_USB_IRQ`=43, `POWMAN_IRQ_POW`=44, `POWMAN_IRQ_TIMER`=45, `SPARE_IRQ_0..5`=46–51, `IRQ_COUNT`.

### Gotchas
- If an enabled IRQ fires with **no handler installed, a breakpoint is hit with the IRQ number in register r0**.
- By default the SDK uses a **single shared vector table for both cores**; handlers are a linked list hanging off the VTOR entry, so installing a handler installs it for *both* cores. Rarely matters on RP2040 (never enable same IRQ on both), but bites for core-local IRQs: the spare IRQs, and on RP2350 the **SIO FIFO IRQ (one number for both cores**, vs two on RP2040). Pattern: install the handler once, branch on `get_core_num()` inside.
- Adding/removing/handling the same IRQ number in the same vector table from both cores concurrently is **not thread-safe**.
- `PICO_VTABLE_PER_CORE` exists but as of SDK 2.1.1 the user cannot set it and expect per-core vector tables to be managed for them (future SDK work).
- `irq_remove_handler` asserts if called from another IRQ context; a handler may remove itself.
- `irq_clear` is not the way to clear hardware IRQs — clear the peripheral's flag registers instead.

```c
// Pattern: shared multiplexed IRQ (PIO0_IRQ_0 example, RP2040 numbering)
static void pio0_irq0_handler(void) {
    if (pio_interrupt_get(pio0, 0)) { pio_interrupt_clear(pio0, 0); /* work */ }
    if (pio_interrupt_get(pio0, 1)) { pio_interrupt_clear(pio0, 1); /* work */ }
}
irq_set_exclusive_handler(PIO0_IRQ_0, pio0_irq0_handler);
irq_set_enabled(PIO0_IRQ_0, true);
```

---

## hardware_pio (Programmable I/O) — crown jewel

### Purpose / when to reach for it
- Deterministic, precisely-timed IO in dedicated state machines. **2 PIO blocks on RP2040, 3 on RP2350.** Each block: 4 SMs. Per SM: two 32-bit shift registers (either direction, any shift count), two 32-bit scratch regs (X/Y), **4x32-bit FIFO each direction (TX/RX), reconfigurable to 8x32 in one direction**, fractional clock divider (16 integer + 8 fractional bits), flexible GPIO mapping, DMA interface with sustained 1 word/clock throughput, IRQ flag set/clear/status.
- Care needed writing PIO code portable across RP2040/RP2350 — RP2350 PIO has extra features.

### Instruction memory / program store
- RP2040: **32 instructions per PIO** (JMP targets documented as absolute address 0–31; default wrap in the API is `wrap=31, wrap_target=0`).
- RP2350: instruction store is doubled to **64 per PIO** (datasheet; the API encoders on these pages still document the 0–31 range for the classic subset — check per-program portability).
- Programs are `pio_program_t` — the array of encoded instructions plus load metadata, **emitted by pioasm as `<program_name>_program`**; can be hand-assembled at runtime with `pio_instructions.h` helpers.

### Program loading API
```c
bool pio_can_add_program           (PIO pio, const pio_program_t *program);
bool pio_can_add_program_at_offset (PIO pio, const pio_program_t *program, uint offset);
int  pio_add_program               (PIO pio, const pio_program_t *program);            // -> offset, or negative (-1 PICO_ERROR_GENERIC legacy)
int  pio_add_program_at_offset     (PIO pio, const pio_program_t *program, uint offset);
void pio_remove_program            (PIO pio, const pio_program_t *program, uint loaded_offset);
void pio_clear_instruction_memory  (PIO pio);

// One-call helpers (find PIO + SM + load program)
bool pio_claim_free_sm_and_add_program(const pio_program_t *program, PIO *pio_out, uint *sm_out, uint *offset_out);
bool pio_claim_free_sm_and_add_program_for_gpio_range(const pio_program_t *program, PIO *pio_out, uint *sm_out, uint *offset_out,
                                                      uint gpio_start, uint gpio_count, bool set_gpio_base);
void pio_remove_program_and_unclaim_sm(const pio_program_t *program, PIO pio, uint sm, uint offset);
```
`..._for_gpio_range`: on RP2350B the PIO GPIO base must be 0 (pins 0–31) or 16 (pins 16–47); no PIO instance can touch both 0–15 and 32–47 at once. If no free SM on a PIO with the right base and an unused PIO exists, it is reconfigured (`pio_set_gpio_base`) when `set_gpio_base==true`; ignored when `PICO_PIO_USE_GPIO_BASE==0` (default except RP2350B). On RP2040/RP2350A: `gpio_start + gpio_count <= 32` required, `set_gpio_base` ignored.
```c
int pio_set_gpio_base(PIO pio, uint gpio_base); // 0 or 16 (RP2350); returns PICO_OK or error. Always 0 on RP2040.
static uint pio_get_gpio_base(PIO pio);
```
The method just flips the register — it does not protect in-use SMs from side effects.

### State machine lifecycle
```c
int  pio_sm_init(PIO pio, uint sm, uint initial_pc, const pio_sm_config *config); // config==NULL -> defaults
static void pio_sm_set_enabled(PIO pio, uint sm, bool enabled);
static void pio_set_sm_mask_enabled(PIO pio, uint32_t mask, bool enabled);       // disabled SM resumes where it left off
static void pio_sm_restart(PIO pio, uint sm);                 // see below
static void pio_restart_sm_mask(PIO pio, uint32_t mask);
static void pio_sm_clkdiv_restart(PIO pio, uint sm);          // divider phase accumulators -> 0
static void pio_clkdiv_restart_sm_mask(PIO pio, uint32_t mask);
static void pio_enable_sm_mask_in_sync(PIO pio, uint32_t mask); // enable + clkdiv-restart same cycle
```
`pio_sm_init` does: disable SM, clear FIFOs, apply config, reset internal state (shift counters), jump to `initial_pc`, leave disabled; it also calls the clkdiv restart.
`pio_sm_restart` clears: input/output shift **counters**, ISR contents, delay counter, waiting-on-IRQ state, any stalled instruction from `SMx_INSTR`/OUT/MOV EXEC, OUT_STICKY-asserted pin write. **Preserves**: enable/running state, program counter, OSR contents, X/Y. To re-aim the PC, follow with a JMP via `pio_sm_exec`.
The clock divider is **free-running** — disabling an SM does not halt it, so disable/re-enable of a synced SM does not lose sync.

### Claims
```c
void pio_sm_claim(PIO pio, uint sm);            // panics if already claimed
void pio_claim_sm_mask(PIO pio, uint sm_mask);
void pio_sm_unclaim(PIO pio, uint sm);
int  pio_claim_unused_sm(PIO pio, bool required); // -> SM index 0..3, or -1 if !required and none free
bool pio_sm_is_claimed(PIO pio, uint sm);
```

### FIFO / TX / RX
```c
static void     pio_sm_put(PIO pio, uint sm, uint32_t data);        // raw: on full, write ignored, TXOVER set in FDEBUG
static void     pio_sm_put_blocking(PIO pio, uint sm, uint32_t data);
static uint32_t pio_sm_get(PIO pio, uint sm);                       // raw: on empty, read ignored, RXUNDER set, data undefined
static uint32_t pio_sm_get_blocking(PIO pio, uint sm);
static bool     pio_sm_is_tx_fifo_full/empty(PIO pio, uint sm);
static bool     pio_sm_is_rx_fifo_full/empty(PIO pio, uint sm);
static uint     pio_sm_get_tx_fifo_level(PIO pio, uint sm);
static uint     pio_sm_get_rx_fifo_level(PIO pio, uint sm);
static void     pio_sm_clear_fifos(PIO pio, uint sm);               // both FIFOs, SM internal state UNDISTURBED
void            pio_sm_drain_tx_fifo(PIO pio, uint sm);             // executes PULLs until empty — DISTURBS OSR
```
FIFO join (`enum pio_fifo_join`, via `sm_config_set_fifo_join`): `PIO_FIFO_JOIN_NONE` (4 TX + 4 RX), `PIO_FIFO_JOIN_TX` (8 TX, RX off), `PIO_FIFO_JOIN_RX` (8 RX, TX off).

### Clock divider & frequency math
- Divider format: **16 integer bits : 8 fractional bits** (`div_frac8` in 1/256ths). `div = 1` = full speed; integer divisor `n` → SM advances 1 cycle in every `n`.
- **Formula: `f_SM = f_sys / div`, i.e. `div = clk_sys / target_freq`.**
```c
sm_config_set_clkdiv(&c, clk_sys / 2.0e6f);                 // 2 MHz SM clock from clk_sys
sm_config_set_clkdiv_int_frac8(&c, 4, 128);                 // 4.5
pio_sm_set_clkdiv(pio, sm, (float)clk_sys / baud_hz);
pio_sm_set_clkdiv_int_frac8(pio, sm, div_int, div_frac8);
```
- Gotcha: **for small integer divisors a fractional divider (e.g. 2.5) may introduce unacceptable jitter** — use case dependent.
- Default divider is 1.

### GPIO mapping & pin helpers
```c
static void pio_gpio_init(PIO pio, uint pin);   // funcsel + pad: clears output-disable, sets input-enable, (non-RP2040) removes pad isolation
static void pio_sm_set_out_pins     (PIO pio, uint sm, uint out_base, uint out_count);   // count 0-32
static void pio_sm_set_set_pins     (PIO pio, uint sm, uint set_base, uint set_count);   // count 0-5
static void pio_sm_set_in_pins      (PIO pio, uint sm, uint in_base);
static void pio_sm_set_sideset_pins (PIO pio, uint sm, uint sideset_base);
static void pio_sm_set_jmp_pin      (PIO pio, uint sm, uint pin);
static void pio_sm_set_wrap         (PIO pio, uint sm, uint wrap_target, uint wrap);
static uint8_t pio_sm_get_pc(PIO pio, uint sm);
static void pio_sm_exec            (PIO pio, uint sm, uint instr);      // executes INSTEAD of next instruction; later calls replace a still-running one
static bool pio_sm_is_exec_stalled (PIO pio, uint sm);
static void pio_sm_exec_wait_blocking(PIO pio, uint sm, uint instr);

// Convenience initial-state setters — reconfigure SM pins, exec SETs, restore. NOT for enabled SMs.
void pio_sm_set_pins(pio, sm, uint32_t values);            void pio_sm_set_pins64(pio, sm, uint64_t);
void pio_sm_set_pins_with_mask(pio, sm, uint32_t v, uint32_t m);  void pio_sm_set_pins_with_mask64(pio, sm, uint64_t, uint64_t);
void pio_sm_set_pindirs_with_mask(pio, sm, uint32_t dirs, uint32_t mask); void pio_sm_set_pindirs_with_mask64(...);
int  pio_sm_set_consecutive_pindirs(pio, sm, pins_base, pin_count, bool is_out); // -> PICO_OK or error
void pio_set_input_sync_bypass_with_mask(pio, uint32_t bypass_enables, uint32_t pin_mask); // + 64-bit variant; for very fast inputs
```
Pin numbering rules: RP2040 and RP2350A pins 0–31 always. **RP2350B**: 48 pins but each PIO sees 32 (base 0 or 16). The `pio_sm_` runtime methods always take **real pin numbers**; if `PICO_PIO_USE_GPIO_BASE != 1` bit 5 is ignored (RP2040-like behavior), if `== 1` the base is subtracted internally. Pin **masks** always use bit N = pin N (same rule, 32- or 64-bit masks).
`pio_gpio_init` note: PIO **inputs bypass the GPIO mux** — an input-only program doesn't strictly need the funcsel, but the pad still needs input enable; calling `pio_gpio_init` covers both input-only and in/out cases.

### SM configuration (`sm_config` module)
```c
static pio_sm_config pio_get_default_sm_config(void);
static void sm_config_set_out_pin_base (pio_sm_config *c, uint out_base);
static void sm_config_set_out_pin_count(pio_sm_config *c, uint out_count);   // 0-32
static void sm_config_set_out_pins     (pio_sm_config *c, uint out_base, uint out_count);
static void sm_config_set_set_pin_base / _set_pin_count (0-5) / _set_pins;
static void sm_config_set_in_pin_base  (pio_sm_config *c, uint in_base);
static void sm_config_set_in_pin_count (pio_sm_config *c, uint in_count);    // 1-32
static void sm_config_set_in_pins      (pio_sm_config *c, uint in_base);
static void sm_config_set_sideset_pin_base(pio_sm_config *c, uint sideset_base);
static void sm_config_set_sideset_pins (pio_sm_config *c, uint sideset_base); // legacy alias of ..._pin_base
static void sm_config_set_sideset(pio_sm_config *c, uint bit_count, bool optional, bool pindirs);
       // bit_count = bits STOLEN FROM DELAY FIELD (max 5); optional: top side-set bit = apply-or-not flag; pindirs: sideset sets directions
static void sm_config_set_clkdiv       (pio_sm_config *c, float div);
static void sm_config_set_clkdiv_int_frac8(pio_sm_config *c, uint32_t div_int, uint8_t div_frac8);
static void sm_config_set_wrap         (pio_sm_config *c, uint wrap_target, uint wrap);
static void sm_config_set_jmp_pin      (pio_sm_config *c, uint pin);
static void sm_config_set_in_shift     (pio_sm_config *c, bool shift_right, bool autopush, uint push_threshold);
static void sm_config_set_out_shift    (pio_sm_config *c, bool shift_right, bool autopull, uint pull_threshold);
static void sm_config_set_fifo_join    (pio_sm_config *c, enum pio_fifo_join join);
static void sm_config_set_out_special  (pio_sm_config *c, bool sticky, bool has_enable_pin, uint enable_bit_index);
static void sm_config_set_mov_status   (pio_sm_config *c, enum pio_mov_status_type status_sel, uint status_n);
static int  pio_sm_set_config(PIO pio, uint sm, const pio_sm_config *config); // PICO_OK or negative
```
`in_pin_count`: this many low bits are read via IN mapping, rest read as zero — **RP2040 cannot mask unused input pins: in_count must be 32 on RP2040**. RP2350 can.
`out_special`: `sticky` re-asserts the most recent OUT/SET pin values on subsequent cycles; `has_enable_pin` + `enable_bit_index` select a data bit as auxiliary OUT enable.
`mov_status`: `STATUS_TX_LESSTHAN` / `STATUS_RX_LESSTHAN` with bit-count `status_n` — source for `mov x, status` (FIFO-level feedback into the program).

**Defaults** from `pio_get_default_sm_config()`: clkdiv 1; Out pins base 0; Set pins 0; In pins 32 at base 0; sideset base 0, disabled; wrap=31 wrap_target=0; In shift right, autopush=false, threshold 32; Out shift right, autopull=false, threshold 32; jmp pin 0; out special none; mov status `STATUS_TX_LESSTHAN`, n=0.

### RP2350B GPIO-base config rules
- `sm_config_` pin functions always take real pin numbers (0–47). With `PICO_PIO_USE_GPIO_BASE == 1` an invalid config (mixing 0–15 and 32–47 pins) is possible; `pio_sm_set_config` / `pio_sm_init` then return **`PICO_ERROR_BAD_ALIGNMENT`** (also if the PIO's GPIO base doesn't cover the pins). Setting the config does **not** change the PIO's GPIO base for you.
- With `PICO_PIO_USE_GPIO_BASE == 1`, unset pin-range fields are ignored (defaulted relative to GPIO_BASE) so you don't have to relocate unused pin sets — but then it is best practice to **explicitly set every pin range you use**, e.g. `sm_config_set_out_pin_base(&c, 0)`, since defaults are `GPIO_BASE + 0`, not absolute 0.
- Debug aid: `PARAM_ASSERTIONS_ENABLED_HARDWARE_PIO = 1`.

### PIO ↔ CPU IRQ interplay
- 8 IRQ flags per PIO block raised by SMs via `irq` instructions: read/clear from CPU with
  `static bool pio_interrupt_get(PIO pio, uint pio_interrupt_num)` / `pio_interrupt_clear(...)` — `pio_interrupt_num` 0–7.
- Which SM events feed the two per-PIO CPU IRQ lines (index 0/1) is selected with `pio_interrupt_source_t` (`enum pio_interrupt_source`):
  `pis_interrupt0..3` (SM IRQ flags 0–3), `pis_sm0..3_tx_fifo_not_full`, `pis_sm0..3_rx_fifo_not_empty`.
```c
static void pio_set_irq0_source_enabled      (PIO pio, pio_interrupt_source_t source, bool enabled);
static void pio_set_irq1_source_enabled      (PIO pio, pio_interrupt_source_t source, bool enabled);
static void pio_set_irq0_source_mask_enabled (PIO pio, uint32_t source_mask, bool enabled);
static void pio_set_irq1_source_mask_enabled (PIO pio, uint32_t source_mask, bool enabled);
static void pio_set_irqn_source_enabled      (PIO pio, uint irq_index, pio_interrupt_source_t source, bool enabled); // irq_index 0|1
static void pio_set_irqn_source_mask_enabled (PIO pio, uint irq_index, uint32_t source_mask, bool enabled);
static int  pio_get_irq_num(PIO pio, uint irqn); // PIOx_IRQ_0/1 -> NVIC number
static pio_interrupt_source_t pio_get_tx_fifo_not_full_interrupt_source(uint sm);
static pio_interrupt_source_t pio_get_rx_fifo_not_empty_interrupt_source(uint sm);
```
- Mapping to NVIC numbers: RP2040 `PIO0_IRQ_0`=7, `PIO0_IRQ_1`=8, `PIO1_IRQ_0`=9, `PIO1_IRQ_1`=10; RP2350 `PIO0_IRQ_0..PIO2_IRQ_1` = 15–20. Macro: `PIO_IRQ_NUM(pio, irqn)`.
- Because each PIO has only 2 CPU IRQ lines but 12 possible sources, multiplexed sources share a handler — check-and-clear each source (see hardware_irq pattern above).

### DMA integration
- `static uint pio_get_dreq(PIO pio, uint sm, bool is_tx)` (or compile-time `PIO_DREQ_NUM(pio, sm, is_tx)`) feeds `dma_channel_config`'s DREQ; each SM FIFO direction is its own pacing signal, sustaining 1 word per clock.

### PIO instruction encoders (`pio_instructions` module)
All return the encoding with 0 delay, no side-set. Combine with `pio_encode_delay` / `pio_encode_sideset[_opt]`, which return **bit-fields to OR with** an instruction (they share the same bits as each other — not independent).
```c
static uint pio_encode_delay(uint cycles);                       // 0-31 (fewer if sideset used) — ORable field
static uint pio_encode_sideset(uint sideset_bit_count, uint value);      // non-optional mode — ORable field
static uint pio_encode_sideset_opt(uint sideset_bit_count, uint value);  // -opt mode — ORable field
static uint pio_encode_nop(void);                                 // = MOV y, y
static uint pio_encode_jmp(uint addr);                            // addr 0-31 absolute in instruction memory
static uint pio_encode_jmp_not_x / _jmp_not_y / _jmp_x_dec / _jmp_y_dec / _jmp_x_ne_y / _jmp_pin / _jmp_not_osre(uint addr);
static uint pio_encode_wait_gpio(bool polarity, uint gpio);       // gpio 0-31 RELATIVE to the SM's GPIO_BASE (subtract base for RP2350B!)
static uint pio_encode_wait_pin (bool polarity, uint pin);        // pin relative to the executing SM's IN pin mapping
static uint pio_encode_wait_irq (bool polarity, bool relative, uint irq);  // irq 0-7
static uint pio_encode_in (enum pio_src_dest src,  uint count);   // count 1-32
static uint pio_encode_out(enum pio_src_dest dest, uint count);   // count 1-32
static uint pio_encode_push(bool if_full, bool block);
static uint pio_encode_pull(bool if_empty, bool block);
static uint pio_encode_mov(enum pio_src_dest dest, enum pio_src_dest src);
static uint pio_encode_mov_not     (dest, src);                   // MOV dest, ~src
static uint pio_encode_mov_reverse (dest, src);                   // MOV dest, ::src (bit reverse)
static uint pio_encode_irq_set / _irq_wait / _irq_clear(bool relative, uint irq);
static uint pio_encode_set(enum pio_src_dest dest, uint value);   // value 0-31
```
`enum pio_src_dest` values (validity only checked in debug with `PARAM_ASSERTIONS_ENABLED_PIO_INSTRUCTIONS=1`): `pio_pins`, `pio_x`, `pio_y`, `pio_null`, `pio_pindirs` (= `pio_pindirs_out`), `pio_exec_mov`, `pio_status`, `pio_pc`, `pio_isr`, `pio_osr`, `pio_exec_out`, `pio_exec`.

### Instance macros / identity
`pio0`, `pio1` (aliases of `pio0_hw`, `pio1_hw`; pio2 on RP2350), `PIO_NUM(pio)`, `PIO_INSTANCE(instance)`, `PIO_IS_INSTANCE(pio)`, `PIO_FUNCSEL_NUM(pio, gpio)`, `PIO_DREQ_NUM(pio, sm, is_tx)`, `PIO_IRQ_NUM(pio, irqn)`, plus runtime `pio_get_index`, `pio_get_instance`, `pio_get_funcsel`.

### Worked setup pattern
```c
#include "hardware/pio.h"
#include "blink.pio.h"              // pioasm output: blink_program, blink_wrap_target, blink_wrap, ...

PIO pio; uint sm, offset;
if (!pio_claim_free_sm_and_add_program(&blink_program, &pio, &sm, &offset)) hard_assert(false);

pio_sm_config c = pio_get_default_sm_config();
sm_config_set_wrap(&c, offset + blink_wrap_target, offset + blink_wrap);
sm_config_set_set_pins (&c, LED_PIN, 1);
sm_config_set_sideset  (&c, 1, false, false);          // if the program uses .sideset 1
sm_config_set_set_pins (&c, LED_PIN, 1);
sm_config_set_out_shift(&c, true, false, 32);          // shift right, manual pull, 32-bit words
sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);         // 8-deep TX if streaming
sm_config_set_clkdiv   (&c, (float)clk_get_hz(clk_sys) / 125000.0f);

pio_sm_init(pio, sm, offset, &c);                      // leaves SM disabled
pio_gpio_init(pio, LED_PIN);
pio_sm_set_pindirs_with_mask(pio, sm, 1u << LED_PIN, 1u << LED_PIN);   // out direction (SM disabled here)
pio_sm_set_enabled(pio, sm, true);

pio_sm_put_blocking(pio, sm, 0x1234);                  // feed data
```

---

## hardware_pll

### Purpose / when to reach for it
- **Two PLLs**: `pll_sys` — generates the system clock (up to 133 MHz on RP2040); `pll_usb` — the fixed **48 MHz USB reference clock**. Full PLL arithmetic in the datasheet. (RP2350 uses the same `pll_sys`/`pll_usb` names; NVIC even exposes `PLL_SYS_IRQ`/`PLL_USB_IRQ` for lock/unlock interrupts.)

### Key API
```c
void pll_init(PLL pll, uint ref_div, uint vco_freq, uint post_div1, uint post_div2);
//  pll: pll_sys or pll_usb
//  ref_div: input (reference) clock divider
//  vco_freq: requested VCO output frequency
//  post_div1: 1-7, MUST be >= post_div2
//  post_div2: 1-7
void pll_deinit(PLL pll);   // powers PLL OFF; does NOT check whether it is in use — use with care
```
- Output frequency relationship (derived, datasheet): final output = `vco_freq / (post_div1 * post_div2)`; VCO fed by `ref_clock / ref_div`.
- Macro: `PLL_RESET_NUM(pll)` → `reset_num_t` for resetting the PLL instance (compile-time, no checking).

### Gotchas
- `post_div1 >= post_div2` is a stated constraint.
- `pll_deinit` powers off unconditionally — clocking everything downstream dies with it.
- `pll_init` is normally called for you by the SDK's default clock setup; call it directly only when re-configuring clocks manually.

---

## Cross-library configuration knobs (CMake / build defines seen on these pages)
| Define | Effect |
|---|---|
| `PICO_DEFAULT_IRQ_PRIORITY` | Startup IRQ priority for all IRQs (default 0x80) |
| `PICO_MAX_SHARED_IRQ_HANDLERS` | Max shared handlers total across all IRQs on both cores; assert when exceeded |
| `PICO_SHARED_IRQ_HANDLER_DEFAULT_ORDER_PRIORITY` | Recommended `order_priority` for `irq_add_shared_handler` |
| `PICO_VTABLE_PER_CORE` | Present but user-settable support NOT available as of SDK 2.1.1 |
| `PICO_PIO_USE_GPIO_BASE` | 1 = runtime pin numbers 0–47 with per-PIO GPIO base (RP2350B); defaults 0 when `PICO_RP2350A==1` |
| `PICO_RP2350A` | Selects RP2350A pin-count behavior |
| `PARAM_ASSERTIONS_ENABLED_HARDWARE_PIO` | 1 enables parameter validation in pio methods (debug pin issues) |
| `PARAM_ASSERTIONS_ENABLED_PIO_INSTRUCTIONS` | 1 validates encoder args in debug builds |
| `PICO_DEFAULT_I2C_SDA_PIN` / `PICO_DEFAULT_I2C_SCL_PIN`, `i2c_default` | Board I2C defaults; examples `#warning` if undefined |
| `FIRST_USER_IRQ` | First spare/user IRQ number (per chip) |
