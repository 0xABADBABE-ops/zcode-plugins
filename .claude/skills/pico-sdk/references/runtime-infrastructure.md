# SDK 5.5 Runtime Infrastructure + 5.6 External API Headers (book pp. 529–609)

Digest of the Pico-series C/C++ SDK book section 5.5 (Runtime Infrastructure) and 5.6 (External API Headers).
Source slice: `knowledge/slices/pp529-609.txt`.

---

## pico_base
### Purpose / when to reach for it
- Core types and macros for the whole SDK; intended to be included by all source code (also assembly-safe). Pulls in config headers and overrides in the correct order.

### Key API
- `#define pico_board_cmake_set(x, y)` — marker in a board header: force-set CMake variable `x=y` very early in configure (overrides existing value). Empty macro definition; build scans the board header for it. Can set e.g. `PICO_PLATFORM`, affecting compiler choice.
- `#define pico_board_cmake_set_default(x, y)` — same, but only if the variable is not already set.

### Constants/enums that matter
- `enum pico_error_codes` — all negative so functions can return >=0 on success; **bootrom functions return these too**:
  `PICO_OK=0/PICO_ERROR_NONE=0, GENERIC=-1, TIMEOUT=-2, NO_DATA=-3, NOT_PERMITTED=-4, INVALID_ARG=-5, IO=-6, BADAUTH=-7, CONNECT_FAILED=-8, INSUFFICIENT_RESOURCES=-9, INVALID_ADDRESS=-10, BAD_ALIGNMENT=-11, INVALID_STATE=-12, BUFFER_TOO_SMALL=-13, PRECONDITION_NOT_MET=-14, MODIFIED_DATA=-15, INVALID_DATA=-16, NOT_FOUND=-17, UNSUPPORTED_MODIFICATION=-18, LOCK_REQUIRED=-19, VERSION_MISMATCH=-20, RESOURCE_IN_USE=-21`.
  Bootrom docs below also use `BOOTROM_ERROR_*` spellings (NOT_PERMITTED, INSUFFICIENT_RESOURCES, INVALID_ADDRESS, INVALID_STATE, NOT_FOUND, NO_DATA, PRECONDITION_NOT_MET, UNSUPPORTED_MODIFICATION).

---

## pico_binary_info
### Purpose / when to reach for it
- Embed machine-readable metadata in FLASH alongside the binary, consumed by `picotool` (program identity, pin layout, features, flash regions used as block devices). Link via `pico_standard_binary_info` or declare your own.

### Key API
- `bi_decl(_decl)` — declare binary info compiled into the binary unconditionally (section `.binary_info.keep.`, marked `__used`).
- `bi_decl_if_func_used(_decl)` — declare binary info only kept if the enclosing function survives `--gc-sections` (section `.binary_info.` without `.keep`; the macro reads the marker variable so GCC can't drop it). Returns a value so it can be used inside a function body.
- Core struct: `binary_info_core_t` — every entry starts with it (type + tag namespace).
- Entry typedefs: `binary_info_raw_data_t`, `binary_info_sized_data_t` (length-prefixed bytes), `binary_info_list_zero_terminated_t` (NULL-terminated list of entries), `binary_info_id_and_int_t`, `binary_info_id_and_string_t`, `binary_info_ptr_int32_with_name_t`, `binary_info_ptr_string_with_name_t`, `binary_info_block_device_t` (flash block device/storage region), `binary_info_named_group_t` (named group with configurable display behaviour).
- Pin entries: `binary_info_pins_with_func_t` (pins < 32, up to 5 pins + function), `binary_info_pins64_with_func_t` (pins < 256, up to 7 pins), `binary_info_pins_with_name_t` / `binary_info_pins64_with_name_t` (human label for a pin set).

### Usage snippets
```c
// Program identity — usually supplied by pico_standard_binary_info via PICO_PROGRAM_NAME etc.
bi_decl(bi_program_name("my_app"));
bi_decl(bi_program_description("Does a thing"));
bi_decl(bi_program_url("https://example.com"));

// Pin usage, only kept if this function survives linking:
void init_pins(void) {
    bi_decl_if_func_used(bi_2_pins_with_names(4, "LED", 5, "Button"));
    // ...
}
```

### Gotchas
- `bi_decl` uses section `.binary_info.keep.` (never stripped); `bi_decl_if_func_used` uses `.binary_info.` and disappears with its function under `-gc-sections`. Declare at file scope with `bi_decl`; inside a function use `bi_decl_if_func_used`.
- Everything here exists for `picotool info`; nothing is executed at runtime.

---

## pico_standard_binary_info
### Purpose / when to reach for it
- Adds default program metadata automatically so `picotool` can display name/board/SDK version etc.

### Configuration
- Included only if **both** `PICO_NO_BINARY_INFO` and `PICO_NO_PROGRAM_INFO` are false.
- Items added (each with its own suppressor define set to 1):
  - Program name (`PICO_PROGRAM_NAME`, else `PICO_TARGET_NAME`) — suppressed via `PICO_NO_BINARY_SIZE=1` per text
  - `PICO_BOARD` value — `PICO_NO_BI_PICO_BOARD`
  - SDK version — `PICO_NO_BI_SDK_VERSION`
  - `PICO_PROGRAM_VERSION_STRING` — `PICO_NO_BI_PROGRAM_VERSION_STRING`
  - `PICO_PROGRAM_DESCRIPTION` — `PICO_NO_BI_PROGRAM_DESCRIPTION`
  - `PICO_PROGRAM_URL` — `PICO_NO_BI_PROGRAM_URL`
  - Boot stage2 name (`PICO_BOOT_STAGE2_NAME`) — `PICO_NO_BI_BOOT_STAGE2_NAME`
  - Build date: defaults to `__DATE__`, override with `PICO_PROGRAM_BUILD_DATE` — `PICO_NO_BI_PROGRAM_BUILD_DATE`. **Do a clean build to guarantee it's fresh.**
  - Build type (`PICO_CMAKE_BUILD_TYPE`: Release/Debug/RelMinSize) — `PICO_NO_BI_BUILD_TYPE`
  - Binary size — `PICO_NO_BI_BINARY_SIZE`

---

## pico_bootrom
### Purpose / when to reach for it
- Call bootrom functions/data (flash program/erase, OTP, partition table, reboot/BOOTSEL, sys info) instead of hand-rolling SSI/QMI code.

### Key API — lookup machinery
- `#define ROM_TABLE_CODE(c1, c2) ((c1) | ((c2) << 8))` and `static uint32_t rom_table_code(uint8_t c1, uint8_t c2)` — two-ASCII-char lookup code for bootrom tables.
- `void *rom_func_lookup(uint32_t code)` / `rom_data_lookup(uint32_t code)` — pointer or NULL if unknown.
- `bool rom_funcs_lookup(uint32_t *table, unsigned int count)` — IN/OUT: codes in, function pointers out; true only if ALL resolved.
- `rom_func_lookup_inline` / `rom_data_lookup_inline` — `__force_inline` versions for FLASH/RAM-sensitive code (i.e. callable when flash is unavailable).

### Key API — wrappers (each `static` wrapper resolves a bootrom function via the lookup table)
- Flash low level (RP2040-style, no validation): `rom_connect_internal_flash()` (restore QSPI pads, connect SSI/QMI), `rom_flash_exit_xip()` (return QSPI device from XIP/continuous-read/QPI to serial command state; RP2350 also issues to CS1 if FLASH_DEVINFO defines it), `rom_flash_range_erase(addr, count, block_size, block_cmd)` — **addr 4096-aligned, count multiple of 4096**, optional block erase (e.g. `D8h`), `rom_flash_range_program(addr, data, count)` — **addr 256-aligned, count multiple of 256**, `rom_flash_flush_cache()` (invalidate XIP cache, clears IO forcing on CSn — also **unpins pinned cache lines**, may break cache-as-SRAM), `rom_flash_enter_cmd_xip()` (slow 03h/24-bit XIP, CLKDIV=12 on RP2350; mostly redundant on RP2350 since its program/erase never leaves XIP inaccessible).
- Flash high level (RP2350): `rom_flash_op(cflash_flags_t flags, uintptr_t addr, uint32_t size_bytes, uint8_t *buf)` — read/erase/program bounds-checked against FLASH_DEVINFO (default 16 MiB CS0 / 0 CS1) and partition permissions; `CFLASH_SECLEVEL_BITS` picks security level, `CFLASH_ASPACE_BITS` enables runtime→storage translation via QMI_ATRANS0-7; ops spanning two partitions fail; with translation enabled ops may partially tear before failing on an ATRANS hole; `D8h` 64 KiB erase used only if `OTP_DATA_FLASH_DEVINFO_D8H_ERASE_SUPPORTED`.
- `rom_flash_select_xip_read_mode(bootrom_xip_mode_t mode, uint8_t clkdiv)`; `rom_flash_reset_address_trans()` (identity map); `intptr_t rom_flash_runtime_to_storage_addr(uintptr_t)` (QMI virtual→physical; returns `BOOTROM_ERROR_INVALID_ADDRESS` outside window).
- Reboot/BOOTSEL: `rom_reset_usb_boot(uint32_t usb_activity_gpio_pin_mask, uint32_t disable_interface_mask)` — mask bit0..n selects activity GPIO; disable mask `1`=no USB MSD, `2`=no PICOBOOT, `0`=both. `rom_reset_usb_boot_extra(int usb_activity_gpio_pin, uint32_t disable_interface_mask, bool active_low)` (pin or -1; active_low ignored on RP2040; broken on RP2350-A4 bootrom). `int rom_reboot(uint32_t flags, uint32_t delay_ms, uint32_t p0, uint32_t p1)` — **asynchronous by default**; flags: `REBOOT2_FLAG_REBOOT_TYPE_NORMAL | BOOTSEL | RAM_IMAGE | FLASH_UPDATE | PC_SP`, ORable `REBOOT2_FLAG_REBOOT_TO_ARM` / `REBOOT_TO_RISCV` / `NO_RETURN_ON_SUCCESS`. BOOTSEL: p0 bit 0x01 disable MSD, 0x02 disable picoboot, 0x10 GPIO active-low, 0x20 GPIO specified; p1 = activity GPIO. RAM_IMAGE: p0/p1 word-aligned region start/size. PC_SP: p0 = PC with **low bit set for Arm, clear for RISC-V**; not allowed from ARM-NS. FLASH_UPDATE: p0 = updated region base (drives TBYB/downgrade pick).
- Partition table: `rom_load_partition_table(workarea, size, force_reload)`, `rom_get_partition_table_info(out, words, partition_and_flags)` (also used over picoboot; first returned word = supported-flag subset — always check), `rom_pick_ab_partition(...)`, `rom_pick_ab_partition_during_update(...)` (use before `rom_explicit_buy`; preserves the pending downgrade erase address), `rom_get_b_partition(pi_a)`, `rom_get_uf2_target_partition(workarea, size, family_id, &resident_partition_t)` (same logic as BOOTSEL UF2 drag), `rom_add_flash_runtime_partition(start_offset, size, permissions)` — offsets/size multiples of 4K; permissions OR of `PICOBIN_PARTITION_PERMISSION_*` (e.g. `PICOBIN_PARTITION_PERMISSION_S_R_BITS` from `boot/picobin.h`); cannot override pre-existing partition permissions (first-match wins).
- Secure boot / images: `rom_chain_image(workarea, size, region_base, region_size)` — bootloader helper; region must be word-aligned/multiple, first 4 KiB must contain a Block Loop with IMAGE_DEF; negative `region_base` means "also the flash update region base"; does NOT set `OTP_DATA_BOOT_FLAGS0_ROLLBACK_REQUIRED`. `rom_explicit_buy(buffer, buffer_size)` — needs **>=4 KiB word-aligned scratch**; may erase downgrade sector and rewrite OTP rollback version; **device may reboot if rollback version crosses a multiple of 24** (e.g. 23→25 reboots, 23→24 doesn't).
- OTP: `int rom_func_otp_access(uint8_t *buf, uint32_t buf_len, otp_cmd_t cmd)` — cmd bits: `0x0000ffff` ROW_NUMBER (0–4095), `0x00010000` IS_WRITE, `0x00020000` IS_ECC (2-byte values w/ ECC, else 4-byte values low 24 bits). Buffer must be 2- or 4-byte aligned per IS_ECC. Stops at first failing row with `BOOTROM_ERROR_NOT_PERMITTED`; 1→0 write attempt stops with `BOOTROM_ERROR_UNSUPPORTED_MODIFICATION`.
- Misc: `bool rom_get_boot_random(uint32_t out[4])` (128-bit per-boot random), `rom_bootrom_state_reset(flags)` (`STATE_RESET_CURRENT_CORE`, `STATE_RESET_OTHER_CORE`, `STATE_RESET_GLOBAL_STATE` — SDK calls this at runtime init so debugger-entered code still works), `rom_get_sys_info(out, words, flags)` (incl. one word of boot diagnostics: low half = slot 0/partition A, high half = slot 1/partition B; survives watchdog reboot but **not RUN-pin or POWMAN reset**), `rom_set_ns_api_permission(ns_api_num, allowed)` (all NS APIs default disallowed), `rom_validate_ns_buffer(addr, size, write, ok)` (write/ok are RCP booleans: `0xa500a500`=true, `0x00c300c3`=false; other values hang), `rom_set_rom_callback(callback_num, funcptr)` (only 0 = `secure_call` callback; negative ptr = query only), buffer range for NS validation is `XIP_BASE..SRAM_END` (+ USB RAM if ACCESSCTRL allows).

### Gotchas
- Workarea-based calls (`load_partition_table`, `pick_ab_partition*`, `get_uf2_target_partition`, `chain_image`) currently need **3264 bytes (~3.25K)** word-aligned workarea or return `BOOTROM_ERROR_INSUFFICIENT_RESOURCES`.
- RP2350-A2 errata RP2350-E3: activity LED broken under Arm in `rom_reset_usb_boot`; default define `PICO_BOOTROM_WORKAROUND_RP2350_A2_ACTIVITY_LED_BUG=1` reboots into RISC-V USB boot instead.
- RP2350 resets do NOT reset attached QSPI devices → `flash_exit_xip` needed after system reset to exit continuous-read/QPI mode.
- During low-level erase/program, QMI is in direct mode: XIP access from DMA/debugger/other core bus-faults until the call returns.

---

## pico_atomic
### Purpose / when to reach for it
- C11 atomics support. RP2040: spin-lock protected (no C library atomics). RP2350: C library covers 1/2/4-byte atomics with processor exclusive ops; this library adds spin-lock-protected arbitrary-size atomics (incl. 64-bit).

---

## pico_bit_ops
### Purpose / when to reach for it
- Replaces compiler built-ins `__builtin_popcount`, `__builtin_clz`, `__builtin_ctz`; also provides `uint32_t __rev(uint32_t)` and `uint64_t __revll(uint64_t)` (bit reversal).

---

## pico_cxx_options / pico_clib_interface / pico_crt0
### Purpose
- `pico_cxx_options`: non-code INTERFACE library controlling C++ compile options.
- `pico_clib_interface`: glue code for whichever C/C++ runtime (newlib/picolibc/llvm-libc) is in use.
- `pico_crt0`: program entry/exit point (crt0.S); normally invoked via `pico_runtime`.

---

## pico_divider
### Purpose / when to reach for it
- 32- and 64-bit division accelerated by the RP2040 hardware divider; **integrates with C `/` and `%` operators** (and 64-bit divide on both chips).

### Key API
- 32-bit: `int32_t div_s32s32(a,b)`, `uint32_t div_u32u32(a,b)`; `divmod_s32s32(a,b)`/`divmod_u32u32(a,b)` return `divmod_result_t` — **quotient in low word (r0), remainder in high word (r1)**; `divmod_*_rem(a,b,&rem)` variants return quotient and write remainder.
- 64-bit: `div_s64s64` / `div_u64u64`, `divmod_s64s64` / `divmod_u64u64` return 64-bit packed result — **quotient in regs (r0,r1), remainder in (r2,r3)**; `_rem` variants too.
- `*_unsafe` variants of everything: faster, but **do not use in interrupts** — they don't save/restore the hardware divider state.

### Gotchas
- Safe (non-`_unsafe`) versions exist precisely because the RP2040 divider is a global per-core resource: interrupt handlers dividing while main code divides will corrupt results unless the safe path is used.
- 64-bit division is software (not the hardware divider), still provided here for size/speed.

---

## pico_double
### Purpose / when to reach for it
- Control which double-precision implementation is linked: `none` (any FP op panics — smallest binary), `compiler` (leave everything to compiler/library), `pico` (default; smallest/fastest + extras like fixed-point conversions).

### Configuration
- Global CMake var `PICO_DEFAULT_DOUBLE_IMPL=compiler|none|pico`, or per-target `pico_set_double_implementation(<TARGET> compiler)`. Default `pico`.

### Constants/enums that matter
- RP2040 `pico`: hand-coded bootrom + SDK implementations (faster/smaller than compiler but not fully IEEE-compliant).
- RP2350 `pico`: **DCP (double co-processor) instructions** for basic arithmetic + optimized M33 trig/scientific.
- **RISC-V: `pico` == `compiler`** (no custom double support on Hazard3).
- Replaced AEABI hooks (Arm, `pico`): `__aeabi_dadd/ddiv/dmul/drsub/dsub`; comparisons `__aeabi_dcmpeq/dcmplt/dcmple/dcmpge/dcmpgt/dcmpun` + `__aeabi_cf*`; conversions `__aeabi_i2d/ui2d/d2iz/d2uiz`, `__aeabi_l2d/ul2d/d2lz/d2ulz`, `__aeabi_d2d` (float→double name per text); math: `sqrt,cos,sin,tan,atan2,exp,log`, `ldexp,copysign,trunc,floor,ceil,round,asin,acos,atan,sinh,cosh,tanh,asinh,acosh,atanh,exp2,log2,exp10,log10,pow,hypot,cbrt,fmod,drem,remainder,remquo,expm1,log1p,fma`, GNU `sincos`.
- Feature macros (compile-time capability checks): `PICO_DOUBLE_HAS_INT32_TO_DOUBLE_CONVERSIONS`, `PICO_DOUBLE_HAS_INT64_TO_DOUBLE_CONVERSIONS`, `PICO_DOUBLE_HAS_DOUBLE_TO_INT32_Z_CONVERSIONS`, `..._INT64_Z_...`, `PICO_DOUBLE_HAS_FIX32_TO_DOUBLE_CONVERSIONS`, `..._FIX64_TO_...`, `PICO_DOUBLE_HAS_DOUBLE_TO_FIX32_Z_CONVERSIONS`, `..._FIX64_Z_...`, `PICO_DOUBLE_HAS_DOUBLE_TO_INT32_M_CONVERSIONS`, `..._INT64_M_...`, `PICO_DOUBLE_HAS_DOUBLE_TO_FIX32_M_CONVERSIONS`, `..._FIX64_M_...`, `PICO_DOUBLE_HAS_DDIV_FAST`, `PICO_DOUBLE_HAS_SQRT_FAST`, `PICO_DOUBLE_HAS_FMA_FAST`, `PICO_DOUBLE_HAS_POWINT`.

### Key API — extras (Arm, `pico`)
- `int2double/uint2double/int642double/uint642double` (round nearest); `double2int_z/uint_z/int64_z/uint64_z` (round toward zero; saturating on Arm **except** `compiler` impl); `double2int/uint/int64/uint64` (round toward −∞, always saturating); fixed-point twins with `fix` names taking fractional-bit count `e`: `fix2double(m,e)`, `ufix2double`, `fix642double`, `ufix642double`, `double2fix_z(d,e)`, `double2ufix_z`, `double2fix64_z`, `double2ufix64_z`, `double2fix(d,e)`, `double2ufix`, `double2fix64`, `double2ufix64`.
- `exp10(x)`, `void sincos(x, &sin, &cos)`, `powint(x, int32_t y)`.
- Reduced-accuracy fast paths: `ddiv_fast(n,d)`, `sqrt_fast(d)`, `fma_fast(x,y,z)` (alias `mla`) — **do not round correctly**.

---

## pico_float
### Purpose / when to reach for it
- Same three flavors for single precision: `none` (panic), `compiler`, `pico` (default). Select with `PICO_DEFAULT_FLOAT_IMPL` or `pico_set_float_implementation(<TARGET> ...)`.

### Constants/enums that matter — RP2350 Arm variants
- `pico_float_pico_vfp` — **default** (`pico_float_pico` == `pico_vfp`): compiler emits inlined VFP/FPU code for basic ops; SDK provides optimized trig/scientific; no DCP used.
- `pico_float_pico_dcp` — compiler prevented from inlining VFP; ALL float ops in DCP/M33 code. Slightly slower than vfp but works **without enabling the FP coprocessor**, so no FP state saved to task/interrupt stacks (useful with RTOS or high-rate interrupts).
- RP2040 `pico`: bootrom+SDK hand-coded. **RISC-V: no variants; only basic arithmetic replaced (`__addsf3, __subsf3, __mulsf3`).**
- AEABI hooks replaced on Arm for `pico_dcp` (and RP2040 pico): `__aeabi_fadd/fdiv/fmul/frsub/fsub`, `__aeabi_fcmpeq/fcmplt/fcmple/fcmpge/fcmpgt/fcmpun` + `cf*`, `__aeabi_i2f/ui2f/f2iz/f2uiz`, `__aeabi_l2f/ul2f/f2lz/f2ulz`, `__aeabi_f2d`; math library list mirrors pico_double (`sqrtf...fmaf`, `sincosf`). Basic arithmetic/compare/int-conversion hooks are **skipped on pico_vfp** (compiler handles them).
- Feature macros mirror pico_double with FLOAT names: `PICO_FLOAT_HAS_INT32_TO_FLOAT_CONVERSIONS`, `..._INT64_...`, `..._FLOAT_TO_INT32_Z_...`, `..._INT64_Z_...`, `..._FIX32_TO_FLOAT_...`, `..._FIX64_TO_...`, `..._FLOAT_TO_FIX32_Z_...`, `..._FIX64_Z_...`, `..._FLOAT_TO_INT32_M_...`, `..._INT64_M_...`, `..._FLOAT_TO_FIX32_M_...`, `..._FIX64_M_...`, `PICO_FLOAT_HAS_FDIV_FAST`, `PICO_FLOAT_HAS_SQRTF_FAST`, `PICO_FLOAT_HAS_POWINTF`.
- On `pico_vfp`, 32-bit conversions (`int2float`, `float2int_z`, `float2fix_z`...) are also **C macros emitting inline VFP code**; fixed-point conversions inline only when fractional-bit count is a compile-time constant 1..32.
- `fdiv_fast` / `sqrtf_fast` (reduced accuracy) exist **only with pico_dcp**; `powintf` with all pico variants; `exp10f`, `sincosf` with all pico variants.

### Key API
- Same naming scheme as pico_double with `f` suffix: `int2float/uint2float/int642float/uint642float`, `float2int_z` family (saturating on Arm except `compiler`), `float2int` family (round −∞, saturating), `fix2float(m,e)`/`ufix2float`/`fix642float`/`ufix642float`, `float2fix_z(d,e)`/`float2ufix_z`/`float2fix64_z`/`float2ufix64_z`, `float2fix(d,e)`/`float2ufix`/`float2fix64`/`float2ufix64`.

---

## pico_int64_ops / pico_mem_ops / pico_malloc
### Purpose
- `pico_int64_ops`: optimized 64-bit multiply (compiler built-in replacement); no additional functions.
- `pico_mem_ops`: optimized `memcpy`, `memset`, plus `__aeabi_memset`, `__aeabi_memset4`, `__aeabi_memset8`, `__aeabi_memcpy`, `__aeabi_memcpy4`, `__aeabi_memcpy8`; no additional functions.
- `pico_malloc`: multicore safety for `malloc`/`calloc`/`free`; no additional functions (linked by `pico_runtime`).

---

## pico_platform
### Purpose / when to reach for it
- Low-level platform abstraction macros/functions; header is assembly-includable. You will use these in nearly every project.

### Key macros — placement/attributes
- `__force_inline` == `__always_inline`; `__isr` marks an interrupt handler (`void __isr my_handler(void)`); `count_of(a)`; `MAX/MIN`; `__check_type_compatible(ta, tb)` (static_assert on `__builtin_types_compatible_p`).
- `__after_data(group)` → `.after_data.<group>` (RAM after .data).
- `__in_ram(group)` → `.time_critical.<group>` (RAM; name kept for old linker scripts).
- `__in_scratch_x(group)` / alias `__scratch_x`, `__in_scratch_y` / `__scratch_y` → `.scratch_x/.scratch_y.<group>` — per-core-only data avoids SRAM stalls.
- `__in_psram(group)` → `.psram_initialised.<group>`; `__uninitialized_psram(group)` → `.psram_uninitialised.<group>`.
- `__in_xip_ram(group)` → `.xip_ram.<group>` (XIP cache as SRAM; performance penalty for flash binaries).
- `__uninitialized_ram(group)` → `.uninitialized_data.<group>` — **not zeroed at runtime init; survives reset**.
- `__persistent_data(name)` → `.persistent_data.<name>` — survives default POWMAN reset, zeroed on other resets.
- `__in_flash(group)` → `.flashdata.<group>` — stays in flash even in COPY_TO_RAM binaries (writing it hard-faults).
- `__not_in_flash(group)` → `PICO_NOT_IN_FLASH_PLACEMENT(group)` (defaults to `__in_ram`); functions: `__not_in_flash_func(f)`, `__no_inline_not_in_flash_func(f)`; time-critical: `__time_critical_func(f)` → `PICO_TIME_CRITICAL_PLACEMENT(...)`, `__no_inline_time_critical_func(f)`.
- `__fast_mul(a,b)` — uses `__mul_instruction` (1-cycle MUL) when `b` is a non-constant popcount>=2 value; power-of-two b still prefers shift.

### Key functions
- `get_core_num()`, `__get_current_exception()` (exception number, `VTABLE_FIRST_IRQ + irq` inside IRQ; Hazard3 aligns), `__breakpoint()`, `__compiler_memory_barrier()`, `busy_wait_at_least_cycles(minimum_cycles)` (loop counter, ±2 cycles, stretched by IRQs), `tight_loop_contents()` (no-op marker for polling loops), `blocked_waiter_wakeup(timed_out)` (marker after waits, hookable for debug), `panic(fmt, ...)` (prints to all registered stdout drivers then BKPT), `panic_unsupported()`, `pico_processor_state_is_nonsecure()` (Arm), `rp2350_chip_version()` (2=A2, 3=A3/A4), `rp2350_rom_version()` (2=A2, 3=A3, 4=A4), `rp2040_chip_version()` (returns 2 — B2 errata items fixed in RP2350, for compatibility).

### Configuration
- `PICO_NOT_IN_FLASH_PLACEMENT` via CMake `pico_set_not_in_flash_placement(TARGET scratch_x)` — e.g. move `__not_in_flash` code/data into scratch X for core-0-only binaries.
- `PICO_TIME_CRITICAL_PLACEMENT` via CMake `pico_set_time_critical_placement(TARGET xip_ram)` — e.g. use XIP RAM for time-critical funcs in copy_to_ram/no_flash builds.

### Gotchas
- `__not_in_flash_func` and `__time_critical_func` do **not** add `__noinline` — inlining can pull the code back into a flash-resident caller; use the `__no_inline_*` variants when that matters.

---

## pico_printf
### Purpose
- Compact `printf` replacement (Marco Paland), pulled in via `pico_runtime`. (This slice documents only the one-line summary; printf feature defines such as float support are not covered here.)

---

## pico_runtime
### Purpose / when to reach for it
- Runs pre-main initializers for other libraries; the aggregation point of the standard SDK runtime. Aggregates (if present): hardware_uart, pico_bit_ops, pico_divider, pico_double, pico_int64_ops, pico_float, pico_malloc, pico_mem_ops, pico_atomic, pico_cxx_options, pico_standard_binary_info, pico_standard_link, pico_sync, pico_printf, pico_crt0, pico_clib_interface, pico_stdio.

### Key API
- `void runtime_init(void)` — runs everything crt0.S normally does before `main`; useful after a **watchdog/POWMAN reboot via scratch vector**.
- `void __weak hard_assertion_failure(void)` — default panics with "Hard assert"; provide a strong implementation to override.

---

## pico_runtime_init
### Purpose / when to reach for it
- The registration-based runtime init steps (called by crt0 via `runtime_init`).

### Configuration
- Each step has a 5-digit ordinal string controlling order (alphabetical sort), e.g. `#define PICO_RUNTIME_INIT_BOOTROM_RESET "00050"` — redefine to reorder.
- Skip a step: `#define PICO_RUNTIME_SKIP_INIT_BOOTROM_RESET 1` (step omitted or you register your own; default fn `void runtime_init_bootrom_reset(void)` stays available).
- Replace entirely: `#define PICO_RUNTIME_NO_INIT_BOOTROM_RESET` — default function not even defined (avoids missing-dependency compile errors).

### Key API
- `static void clocks_init(void)` — must be called before any other clock function.

---

## pico_stdio
### Purpose / when to reach for it
- Multi-driver stdin/stdout: UART, USB CDC, semihosting, SEGGER RTT. Drivers coexist — output goes to all enabled drivers unless filtered. (API for adding custom drivers is not yet stable.)

### Key API
- `bool stdio_init_all(void)` — inits every linked driver after clocks are set up; true if >=1 initialized. Optionally blocks for USB if `PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS` set.
- `bool stdio_deinit_all(void)` — **currently only supports stdio_uart and stdio_semihosting**.
- `stdio_flush()`, `stdio_set_driver_enabled(driver, enabled)` (not re-entrant; driver must be initialized), `stdio_filter_driver(driver)` (NULL = all enabled).
- `stdio_set_translate_crlf(driver, translate)`; raw variants skipping CR/LF conversion: `stdio_putchar_raw`, `stdio_puts_raw` (+ legacy `putchar_raw`/`puts_raw` aliases).
- Input: `int stdio_getchar_timeout_us(uint32_t)` (returns char 0-255 or `PICO_ERROR_TIMEOUT`; 0 = no wait), `int stdio_get_until(char *buf, int len, absolute_time_t until)` (returns count or `PICO_ERROR_TIMEOUT`; returns as soon as ≥1 char available), `stdio_set_chars_available_callback(fn, param)` (NULL cancels).
- `stdio_put_string(s, len, newline, cr_translation)` — returns chars written, or 0 if a concurrent stdout write was in progress and `PICO_STDIO_IGNORE_NESTED_STDOUT` set.
- `stdio_printf/stdio_vprintf/stdio_putchar/stdio_getchar/stdio_puts` — guaranteed to bypass the C library even when `PICO_STDIO_SHORT_CIRCUIT_CLIB_FUNCS == 0`.

### Driver sub-libraries
- `pico_stdio_uart` (`pico_enable_stdio_uart(TARGET ENABLED)`): `stdio_uart_init()`, `stdout_uart_init()`, `stdin_uart_init()`, `stdio_uart_init_full(uart_inst_t*, baud_rate, tx_pin, rx_pin)` (pin -1 = disabled direction), matching `*_deinit`s. Default pins/baud from `PICO_DEFAULT_UART_TX_PIN`, `PICO_DEFAULT_UART_RX_PIN`, `PICO_DEFAULT_UART_BAUD_RATE`.
- `pico_stdio_usb` (`pico_enable_stdio_usb(TARGET ENABLED)`): `stdio_usb_init()` (bool), `stdio_usb_deinit()`, `stdio_usb_connected()`, `stdio_usb_call_chars_available_callback()` (call this yourself if you disabled the internal background task by linking tinyUSB directly). Takes **full control of the USB device** (auto-disengages if tinyusb_device/host is used), owns a low-level IRQ + periodic background task, and includes USB reset support (`pico_usb_reset_interface_headers` defines that interface). `PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS` makes init wait for host connection so early output isn't lost.
- `pico_stdio_semihosting` (experimental, **stdout only**, RAM semihosting): `stdio_semihosting_init/deinit`.
- `pico_stdio_rtt` (SEGGER RTT): `stdio_rtt_init/deinit`.

### Gotchas
- All drivers run simultaneously by default; use `stdio_filter_driver` to pin output to one. `stdio_set_driver_enabled`/`stdio_set_translate_crlf` require an initialized driver and are not re-entrant.
- `panic()` output goes to every registered driver.

---

## pico_standard_link
### Purpose / when to reach for it
- Link-time setup of a standard executable: C runtime init, linker scripts for `default`, `no_flash`, `blocked_ram`, `copy_to_ram` binary types, binary-info support, link-option control.

### Configuration
- Linker scripts: base `memmap_*.ld` (in pico_platform per-chip dir) includes `.incl` fragments. Override by putting replacement files in a directory passed to `pico_add_linker_script_override_path(...)`. Common overrides: `memory_extra.incl` (extra memory regions), `section_extra_*.incl` (extra output sections), `default_*_excludes.incl` (what stays in RAM vs flash for default/blocked_ram types).
- `pico_set_linker_script_var(...)` supported variables: `HEAP_LOC`, `HEAP_LIMIT`, `RAM_ORIGIN`, `RAM_LENGTH`, `XIP_RAM_ORIGIN`, `XIP_RAM_LENGTH`, `SCRATCH_X_ORIGIN`, `SCRATCH_X_LENGTH`, `SCRATCH_Y_ORIGIN`, `SCRATCH_Y_LENGTH`. (Heap/stack sizes are shaped via these linker vars in this slice; `PICO_STACK_SIZE`/`PICO_HEAP_SIZE` defines are not documented in this slice.)

---

## pico_thread_local
### Purpose / when to reach for it
- `__thread`/`thread_local` support. Default: each core gets its own value; core 1's copy re-initialized when the core restarts. Also provides picolibc-style `_tls_size()`, `_init_tls()`, `_set_tls()` even without picolibc → FreeRTOS TLS with just `#define configUSE_PICOLIBC_TLS 1` in FreeRTOSConfig.h.

### Configuration
- Flavors: `per_thread` (default, full support; near-zero overhead if unused, **small always-on overhead on RISC-V**), `global` (syntax allowed but all threads share one value; minimal overhead), `none` (no support; code may fail to compile/link or be uninitialized).
- Per-target: `pico_set_thread_local_implementation(<TARGET> per_thread|global|none)`; global default via `set(PICO_DEFAULT_THREAD_LOCAL_IMPL global)`.

---

## boot_stage2
### Purpose
- Second-stage bootloaders setting up external flash (RP2040's 256-byte boot2 flashed right after the bootrom; consumed at boot). This slice contains only the summary line — no API detail here.

---

## 5.6 External API Headers

## boot_picobin_headers
- Constants for the PICOBIN format (block loop/IMAGE_DEF/partition-table metadata the bootrom parses; e.g. `PICOBIN_PARTITION_PERMISSION_*` bits used by `rom_add_flash_runtime_partition`). Only a summary line in this slice.

## boot_picoboot_headers
- The PICOBOOT USB interface exposed in BOOTSEL mode.
- Command packet: `struct __packed __aligned(4) picoboot_cmd` — 32-byte packet written to the OUT endpoint; then `transfer_length` bytes exchanged on IN/OUT, followed by zero-length ACK. Status is a 16-byte structure read back via `PICOBOOT_IF_CMD_STATUS` control request.
- `enum picoboot_exclusive_type` for `PC_EXCLUSIVE_ACCESS`: `NOT_EXCLUSIVE=0` (no restriction on USB MSD), `EXCLUSIVE` (disable MSD writes; aborts any active UF2 download), `EXCLUSIVE_AND_EJECT` (mark drive media not present — eject).

## boot_uf2_headers
- UF2 file format constants (family IDs etc.) used by the BOOTSEL USB drive. Summary line only in this slice.

## pico_usb_reset_interface_headers
- Defines the USB reset interface that `pico_stdio_usb` may expose (lets host software reboot the device over USB CDC without BOOTSEL).

---

## Cross-cutting gotchas (this slice)
- **RP2040 vs RP2350**: divider hardware used by pico_divider is an RP2040 feature (64-bit div is always software); pico_double `pico` uses bootrom/SDK code on RP2040 vs DCP on RP2350; pico_float gains `pico_vfp`/`pico_dcp` variants only on RP2350 Arm; RISC-V (Hazard3) gets no custom double support and only three float arithmetic built-ins replaced; bootrom flash API gets the validated `rom_flash_op` + ATRANS address translation + partition-permission checking only on RP2350.
- `boot_stage2` names surface in binary info (`PICO_BOOT_STAGE2_NAME`) — an RP2040 concept; RP2350 boots via its bootrom/QMI without a user boot2.
- Binary info (`bi_decl`) exists solely for host tools (picotool); `bi_decl_if_func_used` entries vanish with the enclosing function under `-gc-sections`.
- Bootrom error codes are the same `PICO_ERROR_*` values from `pico_error_codes` (negative), spelled `BOOTROM_ERROR_*` in bootrom docs.
- Workarea-hungry bootrom APIs need ~3264 bytes; `rom_explicit_buy` needs 4 KiB scratch; rollback-version buys may spontaneously reboot when the version crosses a multiple of 24.
