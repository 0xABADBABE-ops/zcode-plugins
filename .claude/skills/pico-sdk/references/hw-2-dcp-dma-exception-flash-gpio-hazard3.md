# hardware_dcp, hardware_dma, hardware_exception, hardware_flash, hardware_gpio — SDK book pp. 124–190

Source: official Raspberry Pi Pico-series C/C++ SDK book, section 5.1 Hardware APIs, printed pages 124–190.
Slice ends mid-`hardware_gpio` (at `gpio_set_slew_rate`, p.190); `hardware_hazard3` (5.1.12) and `hardware_i2c` content begins p.191 (see `hw-3-hazard3-i2c-interp-irq-pio-pll.md`).

## hardware_dcp (5.1.7) — RP2350 only
### Purpose / when to reach for it
- "Assembly macros for the Double Coprocessor." That is the entire section: no C functions, no types, no constants are listed in these pages.
- Use when you need the RP2350 double coprocessor instructions directly; there is no C wrapper API documented in this slice.
### Gotchas
- RP2350-only hardware. Any code using DCP must be guarded for RP2350 builds.
- Coverage gap: if you need the macro names, consult the SDK header (`hardware/dcp.h`) directly — the book slice here carries no signatures.

## hardware_dma (5.1.8) — DMA Controller API
### Purpose / when to reach for it
- Bulk data transfers so cores stay free (or sleep). Higher throughput than a core: **one read access + one write access, up to 32 bits each, every clock cycle**. Channels supervise memory→peripheral, peripheral→memory, memory→memory sequences.
- Book text states **12 independent channels** (RP2040 figure); all claim/enabling APIs take `uint32_t` masks, so code must not hardcode a channel count — use `dma_claim_unused_channel()`.

### Key API — channels: claim / configure / run
```c
void  dma_channel_claim(uint channel);                 // panics if already claimed
void  dma_claim_mask(uint32_t channel_mask);           // claim many (bit 0 == channel 0)
void  dma_channel_unclaim(uint channel);
void  dma_unclaim_mask(uint32_t channel_mask);
int   dma_claim_unused_channel(bool required);         // returns channel or -1 (panics if required)
bool  dma_channel_is_claimed(uint channel);

dma_channel_config_t dma_channel_get_default_config(uint channel);
dma_channel_config_t dma_get_channel_config(uint channel);   // reads HW regs, NOT cached
uint32_t channel_config_get_ctrl_value(const dma_channel_config_t *config);

static void dma_channel_set_config(uint channel, const dma_channel_config_t *config, bool trigger);
static void dma_channel_set_read_addr(uint channel, const volatile void *read_addr, bool trigger);
static void dma_channel_set_write_addr(uint channel, volatile void *write_addr, bool trigger);
static void dma_channel_set_transfer_count(uint channel, uint32_t encoded_transfer_count, bool trigger);
static void dma_channel_configure(uint channel, const dma_channel_config_t *config,
                                  volatile void *write_addr, const volatile void *read_addr,
                                  uint32_t encoded_transfer_count, bool trigger);

static void dma_channel_transfer_from_buffer_now(uint channel, const volatile void *read_addr, uint32_t encoded);
static void dma_channel_transfer_to_buffer_now(uint channel, volatile void *write_addr, uint32_t encoded);

static void dma_start_channel_mask(uint32_t chan_mask);  // start channels simultaneously
static void dma_channel_start(uint channel);
static void dma_channel_abort(uint channel);             // returns only once DMA stopped
static bool dma_channel_is_busy(uint channel);
static void dma_channel_wait_for_finish_blocking(uint channel);
void        dma_channel_cleanup(uint channel);           // disables IRQs, aborts in-flight, clears IRQs
```
Canonical reuse pattern from the book:
```c
if (dma_channel >= 0) { dma_channel_cleanup(dma_channel); dma_channel_unclaim(dma_channel); dma_channel = -1; }
```

### Key API — encoded transfer counts (RP2040 vs RP2350 divergence)
- Transfer counts are **number of bus transfers, NOT bytes** (byte count depends on `channel_config_set_transfer_data_size`).
- `static uint32_t dma_encode_transfer_count(uint transfer_count)` — RP2040 range 0..2^32-1; **RP2350 low 28 bits only, 0..2^28-1**.
- `static uint32_t dma_encode_transfer_count_with_self_trigger(uint transfer_count)` — RP2350 only (top-4-bit options field); **not supported on RP2040**.
- `static uint32_t dma_encode_endless_transfer_count(void)` — RP2350 only; **not supported on RP2040**.
- RP2350 encoding: low 28 bits = count; non-zero top 4 bits = options. **Best practice: always build counts with these encoders**, never raw values.

### Key API — IRQs (two DMA IRQ lines: 0 and 1)
```c
#define DMA_IRQ_NUM(irq_index)          // compile-time, no parameter checking; yields irq_num_t
static int dma_get_irq_num(uint irq_index);   // runtime equivalent, returns DMA_IRQ_<irqn>

static void dma_channel_set_irq0_enabled(uint channel, bool enabled);
static void dma_channel_set_irq1_enabled(uint channel, bool enabled);
static void dma_set_irq0_channel_mask_enabled(uint32_t channel_mask, bool enabled);
static void dma_set_irq1_channel_mask_enabled(uint32_t channel_mask, bool enabled);
static void dma_irqn_set_channel_enabled(uint irq_index, uint channel, bool enabled);      // irq_index 0|1
static void dma_irqn_set_channel_mask_enabled(uint irq_index, uint32_t channel_mask, bool enabled);
static bool dma_channel_get_irq0_status(uint channel);
static bool dma_channel_get_irq1_status(uint channel);
static bool dma_irqn_get_channel_status(uint irq_index, uint channel);
static void dma_channel_acknowledge_irq0(uint channel);
static void dma_channel_acknowledge_irq1(uint channel);
static void dma_irqn_acknowledge_channel(uint irq_index, uint channel);
```

### Key API — sniffer (CRC/parity/checksum on a DMA stream)
```c
static void dma_sniffer_enable(uint channel, uint mode, bool force_channel_enable);
static void dma_sniffer_disable(void);
static void dma_sniffer_set_data_accumulator(uint32_t seed_value);  // seed 0xFFFF (CRC16) / 0xFFFFFFFF (CRC32)
static uint32_t dma_sniffer_get_data_accumulator(void);
static void dma_sniffer_set_byte_swap_enabled(bool swap);
static void dma_sniffer_set_output_invert_enabled(bool invert);     // display only, not calculation
static void dma_sniffer_set_output_reverse_enabled(bool reverse);   // display only, not calculation
```
`mode` values: `0x0` CRC-32 (IEEE802.3 poly); `0x1` CRC-32 bit-reversed data; `0x2` CRC-16-CCITT; `0x3` CRC-16-CCITT bit-reversed; `0xe` XOR reduction (parity: 1 if odd population count); `0xf` simple 32-bit additive checksum.
- `force_channel_enable=true` also sets sniff-enable in the channel config (the usual case). Pass `false` for chained DMA where only some segments are sniffed.

### Key API — DMA timers (paced transfers without a peripheral)
```c
void dma_timer_claim(uint timer);   void dma_timer_unclaim(uint timer);
int  dma_claim_unused_timer(bool required);  bool dma_timer_is_claimed(uint timer);
static void dma_timer_set_fraction(uint timer, uint16_t numerator, uint16_t denominator);
static uint dma_get_timer_dreq(uint timer_num);   // DREQ number for timer 0-3
```
- Timer rate = `system_clock_freq * numerator / denominator`; multiplier must be ≤ 1. Data elements move at that rate when the timer is the channel's DREQ.

### channel_config setters (all take `dma_channel_config_t *c` first)
```c
static void channel_config_set_transfer_data_size(c, dma_channel_transfer_size_t size); // 8/16/32-bit
static void channel_config_set_read_increment(c, bool incr);   // = set_read_address_update_type(INCREMENT|NONE)
static void channel_config_set_write_increment(c, bool incr);
static void channel_config_set_read_address_update_type(c, dma_address_update_type_t);
static void channel_config_set_write_address_update_type(c, dma_address_update_type_t);
static void channel_config_set_dreq(c, uint dreq);
static void channel_config_set_chain_to(c, uint chain_to);     // disable chaining: chain_to = self
static void channel_config_set_ring(c, bool write, uint size_bits);
static void channel_config_set_bswap(c, bool bswap);
static void channel_config_set_irq_quiet(c, bool irq_quiet);
static void channel_config_set_high_priority(c, bool high_priority);
static void channel_config_set_enable(c, bool enable);
static void channel_config_set_sniff_enable(c, bool sniff_enable);
```
- **dreq field encoding** (same numbers as `dreq_num_t`): `0x0`–`0x3a` = DREQ n; `0x3b`–`0x3e` = DMA timers 0–3; `0x3f` = `DREQ_FORCE`, permanent request for unpaced transfers.
- **ring**: `size_bits` 0 = off; else wraps address on a `(1 << size_bits)` **byte** boundary; valid `size_bits` 1–15 → ring sizes 2..32768 bytes, requires naturally aligned buffers. `write=true` applies to write address.
- **bswap**: no effect on byte transfers; swaps the 2 bytes of each halfword / 4 bytes of each word. Applied in the read master, *upstream* of the sniffer: if both `channel_config_set_bswap()` and `dma_sniffer_set_byte_swap_enabled()` are on, they cancel from the sniffer's view.
- **irq_quiet**: channel stops IRQing at the end of every transfer block; IRQ raised only when NULL is written to a trigger register (end of a control-block chain).
- **high_priority**: affects DMA *issue scheduling* only (all high-prio channels considered first, then exactly one low-prio per round); bus priority unchanged. Low-prio channels lose nothing unless the DMA is saturated.
- **enable=false**: channel ignores triggers, stops issuing transfers, pauses mid-sequence (BUSY stays high if it was high).

### Constants / enums / types that matter
- `enum dma_channel_transfer_size`: `DMA_SIZE_8=0`, `DMA_SIZE_16=1`, `DMA_SIZE_32=2` (bits per bus transfer).
- `enum dma_address_update_type`: `DMA_ADDRESS_UPDATE_NONE=0`, `DMA_ADDRESS_UPDATE_INCREMENT=1` (increment by transfer size).
- `dreq_num_t` is a per-chip typedef of `enum dreq_num_rp2040` / `enum dreq_num_rp2350`:
  - RP2040: PIO0 TX/RX 0–15, SPI 16–19, UART 20–23, PWM_WRAP 24–31, I2C 32–35, `DREQ_ADC=36`, `DREQ_XIP_STREAM=37`, `DREQ_XIP_SSITX/SSIRX=38/39`, timers 59–62, `DREQ_FORCE=63`, `DREQ_COUNT`.
  - RP2350: PIO0/1/2 TX/RX 0–23, SPI 24–27, UART 28–31, PWM_WRAP 32–43, I2C 44–47, `DREQ_ADC=48`, `DREQ_XIP_STREAM=49`, `DREQ_XIP_QMITX/QMIRX=50/51`, `DREQ_HSTX=52`, `DREQ_CORESIGHT=53`, **`DREQ_SHA256=54`** (SHA-256 engine is DMA-paced), timers 59–62, `DREQ_FORCE=63`, `DREQ_COUNT`.
- Default config (`dma_channel_get_default_config`): read incr **true**, write incr **false**, DREQ_FORCE, chain-to-self, `DMA_SIZE_32`, ring off, bswap off, quiet off, high-prio off, enable **true**, sniff off.
- RP2040 abort example (see gotchas):
```c
dma_channel_set_irq0_enabled(channel, false);
dma_channel_abort(channel);
dma_channel_acknowledge_irq0(channel);   // clear spurious IRQ if any
dma_channel_set_irq0_enabled(channel, true);
```

### Configuration
- Build define seen on these pages: none for DMA itself; `DMA_IRQ_NUM()` macro supplies the `irq_num_t` for `irq_set_enabled` etc.

### Gotchas
- **Counts are transfers, not bytes.** A 16-bit-size channel moving 1000 bytes needs count 500.
- **RP2040 errata RP2040-E13 (abort)**: aborting a channel with an in-flight transfer (read done, write pending) clears the ABORT status bit prematurely and the in-flight transfer later fires a completion IRQ → **spurious completion interrupt**. Disable the channel on the IRQ, abort, acknowledge, re-enable (snippet above), or make the handler disambiguate — aborting a near-complete channel with a completion handler registered is inherently race-prone.
- **RP2350 errata RP2350-E5 (abort/re-trigger)**: clear the **enable bit of the aborted channel and all chained channels** before aborting, or the channel re-triggers.
- `dma_channel_cleanup()` is the safe reset (IRQ disable + abort + IRQ clear) before reusing a channel; plain abort is not.
- Endless and self-triggered transfers are RP2350-only; passing such encoded counts on RP2040 is unsupported.
- Claim API panics on double-claim by design — treat as configuration-error detection, not optional hygiene.

## hardware_exception (5.1.9)
### Purpose / when to reach for it
- Install/replace **processor exception** handlers (NMI, HardFault, SVCall, SysTick, ...) — distinct from external IRQs (`hardware_irq`). One independent set of handlers **per core**; all APIs affect the **executing core only**.

### Key API
```c
typedef void (*exception_handler_t)(void);   // ARM EABI register-saving conventions

exception_handler_t exception_set_exclusive_handler(enum exception_number num, exception_handler_t handler);
void exception_restore_handler(enum exception_number num, exception_handler_t original_handler);
exception_handler_t exception_get_vtable_handler(enum exception_number num);  // from current core's vector table
bool exception_set_priority(uint num, uint8_t hardware_priority);
uint exception_get_priority(uint num);
```

### Constants that matter (`enum exception_number`, Arm = vector table indices)
`NMI_EXCEPTION=2`, `HARDFAULT_EXCEPTION=3`, `MEMMANAGE_EXCEPTION=4`, `BUSFAULT_EXCEPTION=5`, `USAGEFAULT_EXCEPTION=6`, `SECUREFAULT_EXCEPTION=7` (Cortex-M33 only), `SVCALL_EXCEPTION=11`, `PENDSV_EXCEPTION=14`, `SYSTICK_EXCEPTION=15`; `MIN_EXCEPTION_NUM=2`, `MAX_EXCEPTION_NUM=15`.
RISC-V (RP2350 Hazard3) cause numbers differ entirely: `INSTR_ALIGN=0`, `INSTR_FAULT=1`, `INSTR_ILLEGAL=2`, `EBREAK=3`, `LOAD_ALIGN=4`, `LOAD_FAULT=5`, `STORE_ALIGN=6`, `STORE_FAULT=7`, `ECALL_UMODE=8`, `ECALL_SMODE=9`, `ECALL_MMODE=11`.

### Gotchas
- **Numbering inconsistency in the docs**: prose says exception numbers run -15..-1 with `vector index = num + 16`, but the enum and all functions use the **positive vector-table indices 2..15** — pass the enum constants, never negative values.
- `exception_set_exclusive_handler` **asserts** if a handler was already set via this API without an intervening restore, and also asserts if you try to override a handler installed at link time by a strong replacement of the weak stub handlers. Save the returned previous handler for `exception_restore_handler`.
- Priorities: lower numeric = higher; range 0–255. Only the **top 2 bits** are significant on RP2040 (Cortex-M0+), only the **top 4 bits** on RP2350 (Cortex-M33). **Exception priorities are not supported on RISC-V**.
- Handlers are `void (*)(void)` with no arguments — state must be recovered from fault registers yourself.

## hardware_flash (5.1.10)
### Purpose / when to reach for it
- Low-level flash erase/program, unique-ID read, raw QSPI commands, and QSPI device description (`FLASH_DEVINFO`). Note the higher-level safe wrapper lives in `pico/flash.h` (`flash_safe_execute`), shown in the book's example.

### Key API
```c
void flash_range_erase(uint32_t flash_offs, size_t count);
void flash_range_program(uint32_t flash_offs, const uint8_t *data, size_t count);
void flash_start_xip(void);                       // full QSPI/XIP re-initialisation
void flash_get_unique_id(uint8_t *id_out);        // 8-byte buffer; 4Bh RUID instruction
void flash_do_cmd_cs(const uint8_t *txbuf, uint8_t *rxbuf, size_t count, uint cs);
static void flash_do_cmd(const uint8_t *txbuf, uint8_t *rxbuf, size_t count);  // CS0 wrapper
bool flash_set_qmi_cs1_setup_function(qmi_setup_function_t function);          // RP2350 CS1

// FLASH_DEVINFO (RP2350): bootrom copies OTP FLASH_DEVINFO into boot RAM at startup; runtime-updatable
flash_devinfo_size_t flash_devinfo_get_cs_size(uint cs);
void flash_devinfo_set_cs_size(uint cs, flash_devinfo_size_t size);   // FLASH_DEVINFO_SIZE_NONE = none
static uint32_t flash_devinfo_size_to_bytes(flash_devinfo_size_t size);
static flash_devinfo_size_t flash_devinfo_bytes_to_size(uint32_t bytes);
bool flash_devinfo_get_d8h_erase_supported(void);
void flash_devinfo_set_d8h_erase_supported(bool supported);
uint flash_devinfo_get_cs_gpio(uint cs);
void flash_devinfo_set_cs_gpio(uint cs, uint gpio);   // gpio < NUM_BANK0_GPIOS
```

### Constants / alignment (units that matter)
- **Erase**: `flash_offs` aligned to **4096-byte sector**; `count` a **multiple of 4096**. Whole sectors only.
- **Program**: `flash_offs` aligned to **256-byte page**; `count` a **multiple of 256**. Whole pages only.
- Flash semantics: erase sets all bits in the sector to **1**; program turns selected bits to **0**; a 0 bit can only return to 1 by erasing the whole sector — so you must erase before re-programming.
- `FLASH_SECTOR_SIZE` / `FLASH_PAGE_SIZE` constants are used by the book example; read back programmed data via `XIP_BASE + offset`.
- `PICO_FLASH_SIZE_BYTES` (board header/CMake) overrides the CS0 device size in FLASH_DEVINFO.

### Safe-execution pattern (book example, pico/flash.h + hardware/flash.h)
```c
static void call_flash_range_erase(void *param) {          // called when it's safe to touch flash
    flash_range_erase((uint32_t)(uintptr_t)param, FLASH_SECTOR_SIZE);
}
int rc = flash_safe_execute(call_flash_range_erase, (void*)FLASH_TARGET_OFFSET, UINT32_MAX);
hard_assert(rc == PICO_OK);
```

### Gotchas (XIP and concurrency — the whole library is about these)
- **Unsafe if the other core is executing from flash concurrently** — you must synchronise so no XIP access happens during erase/program; `flash_safe_execute` "disables interrupts and tries to cooperate with the other core" is the documented option.
- **Unsafe if interrupt handlers or the vector table live in flash** — disable interrupts before calling erase/program.
- When the program is flash-resident (`PICO_NO_FLASH != 1`), erase/program copy the second-stage bootloader to SRAM and use it to re-enter XIP afterwards, so they can be called from flash-resident code **on the calling core** — but the other-core and IRQ hazards above still stand.
- `flash_do_cmd_cs`: txbuf/rxbuf **must be the same length** (`count` = whole transaction, full-duplex; buffers may alias); XIP cache is flushed after each command; flash is unreachable for XIP while the command runs → flash-resident IRQ or second-core execution is fatal. Recommended **only at startup** for metadata (device ID/SFDP), before the app runs.
- `flash_get_unique_id` writes 8 bytes (64-bit RUID); 1:1 MCU↔flash so it doubles as a board ID.
- `flash_start_xip` is the full first-boot flash bring-up (pad defaults + pad-isolation latch disable on non-RP2040, exit-XIP command sequence, XIP cache flush, low-speed 03h reads, then RP2040: run boot2 from first 256 bytes of RAM; non-RP2040: run the XIP setup function left in boot RAM). Unlike other functions it does **not** preserve QSPI pad state; RP2350 preserves QMI window-1 config unless bootrom CS1 support is opted into via FLASH_DEVINFO. Main use: initialising flash in `PICO_NO_FLASH=1` (RAM-resident) binaries.
- `flash_devinfo_set_*` mutate only the **runtime boot-RAM copy** — changes last until reboot, never written back to OTP. ROM behaviour affected: `checked_flash_op()` bounds checking, XIP-exit sequence to CS1 when CS1 size is nonzero, and D8h **64k block erase** (faster) vs 20h **4k sector erase** in `checked_flash_op()`.
- `flash_set_qmi_cs1_setup_function` returns false if you tried to set a function that lives in flash (it must be RAM-executable).
- CS handling: RP2040 has exactly one chip select (cs argument ignored); RP2350 supports cs 1.

## hardware_gpio (5.1.11)
### Purpose / when to reach for it
- Digital IO, function-select muxing, pulls/slew/drive, and per-GPIO interrupts. All IO **IRQ state is per-core**.

### Pin inventory
- RP2040: **30 user GPIOs** (bank 0, GPIO0–29) + QSPI bank 1 (SS, SCLK, SD0–SD3). ADC inputs: GPIO 26–29.
- RP2350: QFN-60 (`RP2350A`) **30 user GPIOs**; QFN-80 (`RP2350B`) **48 user GPIOs**. Bank 1 holds the 6 QSPI pins plus USB DP/DM. ADC inputs: GPIO 26–29 (QFN-60), **GPIO 40–47 (QFN-80)**.
- One function per GPIO at a time; not all functions on all pins (function-select tables on pp. 159–164, F1–F9 RP2040 / F0–F11 RP2350). **A peripheral input must be selected on only one GPIO at a time** — multiple GPIOs OR together into the peripheral input.

### Key API — function, pulls, electrical
```c
void gpio_init(uint gpio);            // I/O enabled, func = GPIO_FUNC_SIO, OE cleared (input), output cleared
void gpio_init_mask(uint32_t gpio_mask);      static void gpio_init_mask64(uint64_t gpio_mask);
void gpio_deinit(uint gpio);          // back to GPIO_FUNC_NULL (disabled)
void gpio_set_function(uint gpio, gpio_function_t fn);
void gpio_set_function_masked(uint32_t gpio_mask, gpio_function_t fn);
static void gpio_set_function_masked64(uint64_t gpio_mask, gpio_function_t fn);
gpio_function_t gpio_get_function(uint gpio);
void gpio_set_pulls(uint gpio, bool up, bool down);
static void gpio_pull_up(uint gpio);   static bool gpio_is_pulled_up(uint gpio);
static void gpio_pull_down(uint gpio); static bool gpio_is_pulled_down(uint gpio);
static void gpio_disable_pulls(uint gpio);
void gpio_set_input_enabled(uint gpio, bool enabled);
void gpio_set_input_hysteresis_enabled(uint gpio, bool enabled);  // Schmitt; ON by default
bool gpio_is_input_hysteresis_enabled(uint gpio);
void gpio_set_slew_rate(uint gpio, enum gpio_slew_rate slew);
enum gpio_slew_rate gpio_get_slew_rate(uint gpio);
void gpio_set_drive_strength(uint gpio, enum gpio_drive_strength drive);
enum gpio_drive_strength gpio_get_drive_strength(uint gpio);
// per-signal overrides: NORMAL=0, INVERT=1, LOW=2, HIGH=3 (enum gpio_override)
void gpio_set_irqover(uint gpio, uint value);
void gpio_set_outover(uint gpio, uint value);
void gpio_set_inover(uint gpio, uint value);
void gpio_set_oeover(uint gpio, uint value);
```

### Key API — read/write (atomic by construction)
```c
static bool gpio_get(uint gpio);                 // 0 low, non-zero high
static uint32_t gpio_get_all(void);  static uint64_t gpio_get_all64(void);
static void gpio_put(uint gpio, bool value);
static void gpio_put_all(uint32_t value);  static void gpio_put_all64(uint64_t value);
static void gpio_put_masked(uint32_t mask, uint32_t value);      // uses TOGL alias: concurrency-safe
static void gpio_put_masked64(uint64_t mask, uint64_t value);
static void gpio_put_masked_n(uint n, uint32_t mask, uint32_t value);   // n: base GPIO index (0 => 0-31, 1 => 32-63)
static void gpio_set_mask(uint32_t mask);   static void gpio_clr_mask(uint32_t mask);
static void gpio_xor_mask(uint32_t mask);   // + 64-bit variants; *_n variants
static bool gpio_get_out_level(uint gpio);  // last assigned output level, debug use only
static void gpio_set_dir(uint gpio, bool out);
static bool gpio_is_dir_out(uint gpio);  static uint gpio_get_dir(uint gpio);
static void gpio_set_dir_out_masked(uint32_t mask);  static void gpio_set_dir_in_masked(uint32_t mask);
static void gpio_set_dir_masked(uint32_t mask, uint32_t value);   // bit per pin: 1=out (doc example: 0x3,0x2)
static void gpio_set_dir_all_bits(uint32_t values);               // whole bank at once
// 64-bit variants of each masked/dir function
```

### Key API — interrupts
```c
void gpio_set_irq_enabled(uint gpio, uint32_t event_mask, bool enabled);          // per core
typedef void (*gpio_irq_callback_t)(uint gpio, uint32_t event_mask);
void gpio_set_irq_callback(gpio_irq_callback_t callback);          // ONE default callback per core
void gpio_set_irq_enabled_with_callback(uint gpio, uint32_t event_mask, bool enabled, gpio_irq_callback_t cb);
static uint32_t gpio_get_irq_event_mask(uint gpio);                // pending events for a GPIO
static void gpio_acknowledge_irq(uint gpio, uint32_t event_mask);
void gpio_set_dormant_irq_enabled(uint gpio, uint32_t event_mask, bool enabled);  // wake XOSC/ROSC from dormant
void gpio_add_raw_irq_handler(uint gpio, irq_handler_t handler);                  // + _masked / _masked64 /
void gpio_add_raw_irq_handler_with_order_priority(uint gpio, irq_handler_t handler, uint8_t order_priority);
void gpio_remove_raw_irq_handler(uint gpio, irq_handler_t handler);               // + _masked / _masked64
```
- `gpio_set_irq_enabled_with_callback` ≡ `gpio_set_irq_enabled(...)` + `gpio_set_irq_callback(cb)` + `if (enabled) irq_set_enabled(IO_IRQ_BANK0, true)`.
- Raw handler pattern (handler must check and acknowledge itself):
```c
void my_irq_handler(void) {
    if (gpio_get_irq_event_mask(my_gpio_num) & my_gpio_event_mask) {
        gpio_acknowledge_irq(my_gpio_num, my_gpio_event_mask);
        // handle the IRQ
    }
}
```

### Constants / enums that matter
- `enum gpio_irq_level` (event masks): `GPIO_IRQ_LEVEL_LOW=0x1`, `GPIO_IRQ_LEVEL_HIGH=0x2`, `GPIO_IRQ_EDGE_FALL=0x4`, `GPIO_IRQ_EDGE_RISE=0x8`. Level IRQs are **not latched** (drop as soon as the level changes); edge IRQs latch in INTR and are cleared by writing INTR.
- `enum gpio_function_rp2040`: `GPIO_FUNC_XIP=0, SPI=1, UART=2, I2C=3, PWM=4, SIO=5, PIO0=6, PIO1=7, GPCK=8, USB=9, GPIO_FUNC_NULL=0x1f`.
- `enum gpio_function_rp2350`: `GPIO_FUNC_HSTX=0, SPI=1, UART=2, I2C=3, PWM=4, SIO=5, PIO0=6, PIO1=7, PIO2=8, GPCK=9/XIP_CS1=9/CORESIGHT_TRACE=9, USB=10, UART_AUX=11, GPIO_FUNC_NULL=0x1f` (as printed; several share value 9 via the function-select table).
- `enum gpio_slew_rate`: `GPIO_SLEW_RATE_SLOW=0` (limiting **enabled** — raises min rise/fall time, reduces EMI), `GPIO_SLEW_RATE_FAST=1` (limiting disabled).
- `enum gpio_drive_strength`: `GPIO_DRIVE_STRENGTH_2MA=0`, `_4MA=1`, `_8MA=2`, `_12MA=3` (nominal).
- Order priority: default callback order is `GPIO_IRQ_CALLBACK_ORDER_PRIORITY` (defaults to lowest, i.e. runs last).

### Gotchas
- **Level-sensitive IRQs**: `gpio_acknowledge_irq` has **no effect** on level IRQs — they stay pending while the pin is at the level. Pattern: disable via `gpio_set_irq_enabled`, re-arm later when the level changed (or catch the opposite level).
- Raw IRQ handlers: adding one **disables the default callback** for those GPIOs; multiple raw handlers for the same GPIO assert; internally `irq_add_shared_handler` asserts past `PICO_MAX_SHARED_IRQ_HANDLERS`; removal must pass the **same mask** used at add time.
- Only **one** `gpio_irq_callback_t` per core — multiple pins share it; for independent per-pin handlers use raw handlers.
- `gpio_get_out_level` reports the value fed to the IO mux, **not** the pad input (use `gpio_get` for that) and must not be used for read-modify-write output updates — use `gpio_put`/`gpio_set_mask` (atomic alias writes); `gpio_put_masked` is documented concurrency-safe with IRQs bashing different pins on the same core.
- `gpio_init` clears output-enable and output value (pin starts as SIO input). Setting **both** pulls on RP2040 = "bus keep" (weak hold of current state).
- Disabling Schmitt hysteresis slightly reduces input delay but risks inconsistent reads on slow edges.
- The `_masked` docs describe masks as "bits 0-29" (RP2040 wording) but RP2350 APIs provide `_n` (per-32) and `_64` variants — use `gpio_put_masked64`/`_n` on RP2350B's 48 pins.
- `gpio_set_dormant_irq_enabled` configures wake sources for **dormant mode** (restarts XOSC/ROSC), a different mechanism from normal IRQs.

## hardware_hazard3 (5.1.12) — NOT in this slice
- Section 5.1.12 `hardware_hazard3` (Hazard3 RISC-V CSRs and custom-instruction intrinsics) starts after `hardware_gpio`; these pages end at p.190 inside `gpio_set_slew_rate`, so **no Hazard3 API is present in pp. 124–190**. It is covered in `hw-3-hazard3-i2c-interp-irq-pio-pll.md` § hardware_hazard3.
- Naming note: there is no `hardware_hash3` library — that name does not exist in the SDK or the book. SHA-256 is `hardware_sha256` (book §5.1.28, RP2350 hardware accelerator), documented in `hw-4-powman-to-xosc.md` § hardware_sha256, with the `pico_sha256` wrapper (RP2350 only) in `highlevel-aon-to-util.md` § pico_sha256. This knowledge base has **no SHA-256 coverage gap**.
- Only corroborating fact from this slice: RP2350 defines `DREQ_SHA256 = 54`, so the SHA-256 engine exists on RP2350 and is DMA-paced (use DMA to feed data into it).

## Cross-library configuration knobs seen on these pages
- `PICO_NO_FLASH` — flash-resident vs RAM-resident build; changes hardware_flash re-entry behaviour.
- `PICO_FLASH_SIZE_BYTES` — board flash size; overrides FLASH_DEVINFO CS0 size.
- `PICO_MAX_SHARED_IRQ_HANDLERS` — cap for `irq_add_shared_handler` consumers (GPIO raw handlers).
- `GPIO_IRQ_CALLBACK_ORDER_PRIORITY` — ordering of the default GPIO callback vs raw handlers.
- `DMA_IRQ_NUM(irq_index)` — compile-time macro for `irq_set_enabled(DMA_IRQ_NUM(0), ...)`.
