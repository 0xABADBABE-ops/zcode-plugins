# Host bring-up digest — toolchain, USB enumeration, picotool, Windows drivers

**Provenance: NOT from the SDK book.** Ground truth = SDK 2.3.1 source tree (cited by file) plus
hands-on verification on Windows 10/11 x64 (2026-12). Anything not verified this session is marked
*unverified* — re-verify before relying on it. The book covers neither hosts nor flashing workflows.

## Toolchain requirements and layout

- **GCC floor**: official SDK 2.x guidance is GCC **10.3+**. *Verified*: xPack GCC **9.3.1** compiled a
  full SDK 2.3.1 RP2040 C build (103 targets incl. TinyUSB, pico_stdio_usb, pico_usb_reset) with no
  errors. *Unverified*: RP2350 (Cortex-M33), `pico_riscv_gcc`, and C++-heavy projects on 9.x — assume
  breakage; do not recommend 9.x for new work.
- **xPack layout**: `PICO_TOOLCHAIN_PATH` = distribution root (the dir containing `bin/`), i.e.
  `xpack-arm-none-eabi-gcc-<ver>`, NOT its `bin/` or `arm-none-eabi/` subdir. Toolchain search order
  (config digest §4): `PICO_COMPILER` → `PICO_GCC_TRIPLE` → `PICO_TOOLCHAIN_PATH` → system PATH.
- **CMake**: SDK requires ≥3.13. *Verified*: CMake 4.3.2 works (CMake 4 removed compatibility below
  3.5; the canonical skeleton's `cmake_minimum_required(VERSION 3.13)` is fine). Ninja generator works.
- **Host compiler**: needed when the SDK FetchContent-builds picotool (no installed picotool → warning
  "building from source" at configure). Without libusb available to the host compiler, the built
  picotool ends up **without USB support** — see picotool section.
- **stdio_usb enablement**: `pico_enable_stdio_usb(TARGET 1)`; UART off with
  `pico_enable_stdio_uart(TARGET 0)` unless wanted. CDC appears only while firmware runs (never in
  BOOTSEL). COM port numbers are **not stable** across re-enumeration — enumerate via the registry
  `HKLM\Hardware\DeviceMap\SerialComm` (values `\Device\USBSERn → COMx`) or PnP, never hardcode.

## USB identity map (VID 0x2E8A, Raspberry Pi)

| PID | Device | Source of truth |
|---|---|---|
| `0x0003` | **RP2040 bootrom**: composite, MI_00 mass storage (`RPI-RP2` volume), MI_01 CDC ("RP2 Boot") | verified |
| `0x0006` | RP2350 bootrom | *unverified this session* |
| `0x000A` | **"Raspberry Pi Pico SDK CDC for RP2040"** — default `stdio_usb` identity on RP2040 | `src/rp2_common/pico_stdio_usb/stdio_usb_descriptors.c` (`#define USBD_PID (0x000a)`) |
| `0x0009` | SDK CDC default (non-RP2040 branch) | same file (`#else` branch) |
| `0x0005` | historical SDK CDC PID | *unverified in 2.3.1 source* — check before citing |

- `0x000A` is **not** picoprobe/Debug Probe. Do not treat an SDK CDC composite as a debug probe.
- SDK 2.x `stdio_usb` firmware is a **composite** with a WinUSB **"Reset" interface** (typically MI_02)
  from `pico_usb_reset`/`pico_stdio_usb`: picotool uses it to reboot running devices into BOOTSEL over
  USB — no button needed for SDK-2.x firmware.
- **Serial-number trap**: bootrom serial and SDK-firmware serial derive from the same flash ID but in
  different formats (observed: 12-hex bootrom vs 16-hex firmware). Different-looking serials ≠ two boards.
- RP2040 bootrom MSC shows board info in `INFO_UF2.TXT` on the mounted volume.

## picotool on Windows

- **No winget package.** `raspberrypi/picotool` GitHub releases are source-only.
- **Prebuilt Windows binaries** live in the `raspberrypi/pico-sdk-tools` release:
  `picotool-<ver>-x64-win.zip` (picotool.exe + `picotoolConfig.cmake` + helper ELFs
  `enc_bootloader.elf`, `xip_ram_perms.elf`, `rp2350_otp_contents.json`). Copy to a stable dir, put it
  on PATH; the SDK's `tools/Findpicotool.cmake` finds it there and skips FetchContent.
- **Always run `picotool version` after install**: a build "compiled without USB support" (no libusb at
  compile time) still does UF2/file ops but **cannot touch devices**.
- *Verified*: `picotool load` may leave the device in BOOTSEL after a successful 100% load on Windows;
  follow with `picotool reboot`. Also verified: picotool did **not** fall back to the mounted `RPI-RP2`
  drive automatically when USB access failed — do not assume drive fallback.
- UF2 generation: `pico_add_extra_outputs()` produced a correct UF2 even while the local picotool
  lacked USB (post-process fallback worked); don't rely on it — install real picotool.
- Handy: `picotool info -a` (binary info, chip type, flash size/id, boot2 name), `picotool reboot`
  (out of BOOTSEL), `picotool load -f x.uf2` (reboots running SDK-2.x devices via the Reset interface).

## Windows bootrom driver (the Zadig step, scripted)

- Bootrom **MSC (MI_00) is driverless** and works (drive copy flashing). Bootrom **CDC (MI_01 "RP2
  Boot") fails** without WinUSB: PnP Status = Error, no COM port, and picotool BOOTSEL access fails
  with "no accessible RP-series devices in BOOTSEL mode … install a driver via Zadig".
- Scriptable Zadig equivalent (all verified):
  1. **INF** — minimal WinUSB binding for the interface child HWID
     `USB\VID_2E8A&PID_0003&MI_01` (bind the interface, NOT the whole composite). MUST contain
     `[Manufacturer]` + model sections (`%ProviderName% = Standard, NTamd64, NTx86`):
     a models-less INF adds to the driver store fine but **never matches a device** — `setupapi.dev.log`
     says *"does not install on this processor architecture" (0x3D10)*. Declare
     `CatalogFile = <name>.cat`, `Class = WinUSB`, ClassGuid `{88bae032-5a81-49f0-bc3d-a4ff138216d6}`,
     `Include = winusb.inf` / `Needs = WINUSB.NT` + WinUSB service install, and a
     `DeviceInterfaceGUIDs` AddReg.
  2. **Sign**: `New-SelfSignedCertificate -Type CodeSigningCert` → `certutil -addstore Root` +
     `certutil -addstore TrustedPublisher` (admin) → `New-FileCatalog -CatalogVersion 2.0` over the INF
     → `Set-AuthenticodeSignature` on the `.cat`. (This is exactly what libwdi/Zadig does at runtime.)
  3. **Install**: `pnputil /add-driver <inf> /install` — binds to present BOOTSEL devices immediately;
     otherwise `pnputil /restart-device <instance-id>` (or remove-device + scan-devices) to force
     re-rank. Verify: `DEVPKEY_Device_Service` = `WinUSB`.
- Unsigned INFs **cannot** enter the driver store on Win10/11 x64 ("does not contain digital signature
  information"); the direct `UpdateDriverForPlugAndPlayDevices` path also refuses them. No
  stub-signing shortcut exists for third-party INFs.
- A models-less package left in the store can resist `pnputil /delete-driver` (same arch error) —
  inert, but `/force` (elevated) removes it.
- Zadig GUI remains the zero-script fallback and installs the same WinUSB binding.

## Flash flows

- **BOOTSEL drive**: hold BOOTSEL → `RPI-RP2` volume → copy `.uf2` → auto-flash + auto-reboot. Works
  with zero drivers. Drive letter varies — enumerate volumes by label.
- **picotool over USB**: `picotool load -f build/x.uf2`. For SDK-2.x firmware the Reset interface
  handles bootloader entry; for a bare bootrom the WinUSB driver above is required. After flashing,
  wait ~2 s for re-enumeration; if still in BOOTSEL, `picotool reboot`.

## Gotchas

1. Treat `USBD_PID 0x000A` as SDK CDC, not picoprobe — the composite also carries a "Reset" interface,
   which picoprobe-firmware reasoning (CMSIS-DAP) wrongly predicts.
2. COM11-style hardcoding breaks across re-enumerations; read `SerialComm` at runtime.
3. picotool "works" (version prints) yet has no USB support — the banner is the only tell at install time.
4. Store-added but models-less INFs are silent traps: `pnputil` add succeeds, install never binds,
   error text points at processor architecture — always check `setupapi.dev.log` for the real cause.
5. Bootrom serial ≠ firmware serial for the same board; don't chase phantom second devices.
6. `PICO_TOOLCHAIN_PATH` must be the toolchain ROOT for xpack distributions; pointing at `bin/` fails
   compiler discovery silently at configure.
7. **Assert DTR to read the SDK CDC.** `PICO_STDIO_USB_CONNECTION_WITHOUT_DTR=0` (default) treats an
   unasserted-DTR host as disconnected and discards output after `PICO_STDIO_USB_STDOUT_TIMEOUT_US`
   (500 ms). A bare `.NET SerialPort` defaults `DtrEnable=false` → phantom hang: firmware runs, CDC
   enumerates, nothing received. Set `DtrEnable=true` or use a real terminal. *Verified 2026-12*.
