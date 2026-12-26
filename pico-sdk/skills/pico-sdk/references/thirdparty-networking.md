# Third-party & Networking Libraries (SDK Book, printed pp. 481–528)

Source: SDK book section 5.3 (Third-party Libraries) and 5.4 (Networking Libraries).
This slice documents the libraries, their wrapper targets, wrapper-selected defines, init/deinit APIs,
and the CYW43 driver surface. Notes marked "not in this slice" are gaps in the source text, not invented facts.

## tinyusb_device / tinyusb_host
### Purpose / when to reach for it
- `tinyusb_device`: TinyUSB **Device-mode** support for the RP2040.
- `tinyusb_host`: TinyUSB **Host-mode** support.
- Two distinct CMake libraries; link exactly the mode you need.
### Key API / integration points
- This slice only lists the targets and points at the TinyUSB documentation site; no init sequence is given here.
- Device-mode descriptors/endpoint config come from your TinyUSB port config (not detailed in this slice).
### Variants and when each applies
- Device vs Host are separate libraries — device mode for enumerating as a USB peripheral, host mode to drive USB peripherals.
### Configuration
- Not enumerated in this slice (no `PICO_STDIO_USB_*` defines listed here).
### Gotchas
- Device and Host are separate link targets; the SDK book treats them as independent libraries, not one combined target.

## pico_mbedtls
### Purpose / when to reach for it
- pico-sdk wrapper library that builds mbedtls and wires in hardware acceleration where enabled.
### Key API / integration points
- Link `pico_mbedtls`; features are enable-driven from your `mbedtls_config.h` (this slice calls it `mbedtls_config.h`).
### Variants and when each applies
- Feature toggles live in `mbedtls_config.h`; two SDK-accelerated implementations exist:
  - `MBEDTLS_ENTROPY_HARDWARE_ALT` — hardware entropy collector built on `get_rand_64`.
  - `MBEDTLS_SHA256_ALT` — SHA-256 hardware acceleration. **Only valid if `LIB_PICO_SHA256` is defined** — i.e. not available on RP2040 (RP2350 SHA hardware only).
### Configuration
- `MBEDTLS_ENTROPY_HARDWARE_ALT`, `MBEDTLS_SHA256_ALT` (in `mbedtls_config.h`), gate define `LIB_PICO_SHA256`.
### Gotchas
- `MBEDTLS_SHA256_ALT` silently has no HW to use on RP2040 — gate it on `LIB_PICO_SHA256` (RP2350).
- Hardware accel is opt-in per mbedtls config; building the wrapper alone does not enable it.

## pico_btstack
### Purpose / when to reach for it
- Integration/wrapper libraries for BTstack (Bluetooth). BLE, Classic, or dual-mode; extras for SBC, BNEP, mesh.
- A supplemental license (beyond stock BTstack terms) applies.
### Key API / integration points
```c
// You must provide btstack_config.h in your source tree and add its dir to the include path.
const btstack_run_loop_t *btstack_run_loop_async_context_get_instance(async_context_t *context);
void btstack_run_loop_async_context_deinit(void);
const btstack_chipset_t *btstack_chipset_cyw43_instance(void);   // CYW43 chipset API
const hal_flash_bank_t *pico_flash_bank_instance(void);          // BTstack NVM in flash
const hci_transport_t *hci_transport_cyw43_instance(void);       // from pico_btstack_cyw43
```
- CMake: `pico_btstack_make_gatt_header(...)` runs BTstack's `compile_gatt` tool to turn a `.gatt` file into a GATT header.
### Variants and when each applies
| Target | Adds |
|---|---|
| `pico_btstack_ble` | Bluetooth Low Energy |
| `pico_btstack_classic` | Bluetooth Classic |
| `pico_btstack_sbc_encoder` / `pico_btstack_sbc_decoder` | SBC codec support |
| `pico_btstack_bnep_lwip` | BNEP over lwIP |
| `pico_btstack_bnep_lwip_sys_freertos` | BNEP over lwIP with FreeRTOS (NO_SYS=0) |
| `pico_btstack_mesh` | BTstack Bluetooth mesh |
| `pico_btstack_cyw43` (under pico_cyw43_driver) | CYW43 HCI transport + BTstack run loop support |

- Link `ble` and/or `classic` — either alone or both for dual-mode.
### Configuration
- `ENABLE_CLASSIC` and `ENABLE_BLE` are **defined for you** by linking `pico_btstack_classic` / `pico_btstack_ble`. Do not define them yourself.
- `PICO_FLASH_BANK_STORAGE_OFFSET`, `PICO_FLASH_BANK_TOTAL_SIZE` control flash NVM placement (defaults below).
### Gotchas
- `pico_flash_bank_instance` uses two sectors near the end of flash. On RP2350 with `PICO_RP2350_A2_SUPPORTED` true, it uses two sectors **three sectors from the end**, keeping the last sector free for errata workaround RP2350-E10. Otherwise two sectors directly at the end.
- BLE/Classic selection is purely by which library you link; forgetting `pico_btstack_cyw43` breaks the CYW43 HCI transport and run loop.

## pico_lwip
### Purpose / when to reach for it
- Integration/wrapper libraries for lwIP (TCP/IP). Choose NO_SYS=1 (RAW API, no OS) or NO_SYS=0 (full API + blocking sockets under FreeRTOS).
### Key API / integration points
```c
// NO_SYS=1: link pico_lwip + pico_lwip_nosys
bool lwip_nosys_init(async_context_t *context);
void lwip_nosys_deinit(async_context_t *context);
// NO_SYS=0 (FreeRTOS): link pico_lwip + pico_lwip_freertos + pico_lwip_api
bool lwip_freertos_init(async_context_t *context);
void lwip_freertos_deinit(async_context_t *context);
```
- HTTP server content pipeline (pico_lwip_http):
  - In `lwipopts.h`: `#define HTTPD_FSDATA_FILE "pico_fsdata.inc"`
  - CMake:
    ```cmake
    pico_add_library(pico_httpd_content NOFLAG)
    pico_set_lwip_httpd_content(pico_httpd_content INTERFACE
        ${CMAKE_CURRENT_LIST_DIR}/content/index.shtml ...)   # runs makefsdata.py
    target_link_libraries(my_app PRIVATE pico_httpd_content)  # must add to link list
    ```
### Variants and when each applies
- `pico_lwip` aggregates the RAW API: `pico_lwip_core`, `pico_lwip_core4`, `pico_lwip_core6`, `pico_lwip_api`, `pico_lwip_netif`, `pico_lwip_sixlowpan`, `pico_lwip_ppp`.
- NO_SYS=1 → `pico_lwip` + `pico_lwip_nosys` (glue via async_context).
- NO_SYS=0 → `pico_lwip` + `pico_lwip_freertos` **and** `pico_lwip_api` for the blocking/thread-safe APIs.
- `pico_lwip_arch` — lwIP compiler adapters. **Not included by default in `pico_lwip`**; you must link it unless you supply your own compiler bindings.
- À la carte apps: `pico_lwip_snmp`, `pico_lwip_http`, `pico_lwip_makefsdata`, `pico_lwip_iperf`, `pico_lwip_smtp`, `pico_lwip_sntp`, `pico_lwip_mdns`, `pico_lwip_netbios`, `pico_lwip_tftp`, `pico_lwip_mbedtls`, `pico_lwip_mqtt`.
### Configuration
- lwIP config is your own `lwipopts.h` (`NO_SYS`, `HTTPD_FSDATA_FILE`, ...). The wrapper libs (`pico_lwip_nosys` / `pico_lwip_freertos`) hook lwIP servicing into an `async_context`.
### Gotchas
- lwIP can only be initialized **once** and has no shutdown: after `lwip_nosys_deinit`/`lwip_freertos_deinit`, lwIP may still consume resources; re-calling the matching `_init` later is safe.
- `lwip_freertos_init` normally takes an `async_context_freertos` instance, but does not strictly have to.
- Forgetting `pico_lwip_arch` (or your own bindings) fails the build; it is not pulled in by default.

## pico_cyw43_driver
### Purpose / when to reach for it
- Wrapper around the lower-level `cyw43_driver` that integrates it with `pico_async_context` for background work.
- `pico_btstack_cyw43` lives here: utilities to init/deinit BTstack for CYW43 (HCI transport + run loop).
### Key API / integration points
```c
bool cyw43_driver_init(struct async_context *context);   // init driver, hook into context
void cyw43_driver_deinit(struct async_context *context); // deinit, unhook from context
const hci_transport_t *hci_transport_cyw43_instance(void);
```
- Manual integration (without pico_cyw43_arch) pattern:
```c
async_context_t *ctx = /* async_context_background / async_context_freertos etc. */;
cyw43_driver_init(ctx);
lwip_nosys_init(ctx);   // or lwip_freertos_init(ctx) for NO_SYS=0
```
### Variants and when each applies
- This slice documents the async_context wrapper and `pico_btstack_cyw43` only. PIO-based vs bit-bang CYW43 bus transport selection is **not covered in this slice**.
### Configuration
- Driver version macros: `CYW43_VERSION` = `MAJOR<<16 | MINOR<<8 | MICRO`; current book values 1.1.0 (`CYW43_VERSION_MAJOR/MINOR/MICRO`).
### Gotchas
- `cyw43_driver_init` requires an `async_context`; pairing `init`/`deinit` with the same context instance is the documented contract (deinit takes the context it was added to).

## pico_cyw43_arch
### Purpose / when to reach for it
- Integrates the CYW43 driver (Pico W wireless) + lwIP (TCP/IP) into the SDK. **Also required just to use the on-board LED on Pico W.**
- Since SDK 1.5.0 it is a thin wrapper: it creates an appropriate `async_context` and adds lwIP (`#define CYW43_LWIP`) / cyw43_driver support; the behavioral groups live in `pico_async_context`. Locking calls map to `async_context_acquire_lock_blocking` / `async_context_release_lock` / `async_context_lock_check`.
### Key API / integration points
```c
int  cyw43_arch_init(void);                            // 0 on success, pico_error_codes else
int  cyw43_arch_init_with_country(uint32_t country);   // e.g. CYW43_COUNTRY_UK
void cyw43_arch_deinit(void);                          // same core/task as init
async_context_t *cyw43_arch_async_context(void);
void cyw43_arch_set_async_context(async_context_t *c); // BEFORE init for custom context
async_context_t *cyw43_arch_init_default_async_context(void);
void cyw43_arch_poll(void);                            // required in poll style
void cyw43_arch_wait_for_work_until(absolute_time_t until);

void cyw43_arch_enable_sta_mode(void);   void cyw43_arch_disable_sta_mode(void);
void cyw43_arch_enable_ap_mode(const char *ssid, const char *password, uint32_t auth);
void cyw43_arch_disable_ap_mode(void);

int cyw43_arch_wifi_connect_blocking(const char *ssid, const char *pw, uint32_t auth);
int cyw43_arch_wifi_connect_bssid_blocking(const char *ssid, const uint8_t *bssid,
                                           const char *pw, uint32_t auth);
int cyw43_arch_wifi_connect_timeout_ms(const char *ssid, const char *pw, uint32_t auth,
                                       uint32_t timeout);
int cyw43_arch_wifi_connect_bssid_timeout_ms(const char *ssid, const uint8_t *bssid,
                                             const char *pw, uint32_t auth, uint32_t timeout);
int cyw43_arch_wifi_connect_async(const char *ssid, const char *pw, uint32_t auth);
int cyw43_arch_wifi_connect_bssid_async(const char *ssid, const uint8_t *bssid,
                                        const char *pw, uint32_t auth);
uint32_t cyw43_arch_get_country_code(void);
void cyw43_arch_gpio_put(uint wl_gpio, bool value);  // wireless-chip GPIO (on-board LED)
bool cyw43_arch_gpio_get(uint wl_gpio);
static void cyw43_arch_lwip_begin(void);  // == async_context_acquire_lock_blocking
static void cyw43_arch_lwip_end(void);    // == async_context_release_lock
#define cyw43_arch_lwip_check(void) cyw43_thread_lock_check()  // asserts if lwIP unsafe
static int cyw43_arch_lwip_protect(int (*func)(void *param), void *param);
```
- Canonical STA init order:
```c
if (cyw43_arch_init()) { /* error (pico_error_codes) */ }
cyw43_arch_enable_sta_mode();
if (cyw43_arch_wifi_connect_timeout_ms(WIFI_SSID, WIFI_PASSWORD,
        CYW43_AUTH_WPA2_AES_PSK, 30000)) { /* PICO_ERROR_TIMEOUT/BADAUTH/CONNECT_FAILED */ }
// ... main loop: call cyw43_arch_poll() only in the poll variant
cyw43_arch_deinit();   // same core/task as cyw43_arch_init
```
### Variants and when each applies
| Target | Sets | lwIP mode | Servicing | Safety |
|---|---|---|---|---|
| `pico_cyw43_arch_lwip_poll` | `CYW43_LWIP=1`, `PICO_CYW43_ARCH_POLL=1`, +pico_lwip | RAW, NO_SYS=1 | **User** calls `cyw43_arch_poll()` each loop | Not multicore/IRQ safe |
| `pico_cyw43_arch_lwip_threadsafe_background` | `CYW43_LWIP=1`, `PICO_CYW43_ARCH_THREADSAFE_BACKGROUND=1`, +pico_lwip | RAW, NO_SYS=1 | Automatic in background | Multicore/thread safe; lwIP callbacks run in **low-priority IRQ** context |
| `pico_cyw43_arch_lwip_sys_freertos` | `CYW43_LWIP=1`, `PICO_CYW43_ARCH_FREERTOS=1`, `LWIP_PROVIDE_ERRNO=1`, +pico_lwip + lwip-contrib FreeRTOS code | Full API (blocking sockets), NO_SYS=0 | Separate FreeRTOS task | Task/thread safe; **you must link FreeRTOS yourself** |
| `pico_cyw43_arch_none` | `CYW43_LWIP=0` | none | — | LED-only use of CYW43 |

- `pico_cyw43_arch_lwip_threadsafe_background` can also run under the RP2040 FreeRTOS port with NO_SYS=1 (cyw43 API from any task; lwIP from callbacks or bracketed), but most FreeRTOS APIs cannot be called from the IRQ-context callbacks — prefer `..._sys_freertos` unless you have good reason.
### Configuration
- Wrapper-selected defines above; plus `PICO_CYW43_ARCH_DEFAULT_COUNTRY_CODE` (default `CYW43_COUNTRY_WORLDWIDE`) for `cyw43_arch_init()`.
- Reference sources for custom contexts: `cyw43_arch_poll.c`, `cyw43_arch_threadsafe_background.c`, `cyw43_arch_freertos.c`.
### Gotchas
- **Country code**: `cyw43_arch_init()` defaults to `CYW43_COUNTRY_WORLDWIDE` which may cost performance — set `PICO_CYW43_ARCH_DEFAULT_COUNTRY_CODE` or use `cyw43_arch_init_with_country(...)`.
- `cyw43_arch_set_async_context()` must be called **before** `cyw43_arch_init`/`..._with_country`.
- `cyw43_arch_deinit()` must run on the **same core (or RTOS task)** as `cyw43_arch_init`.
- Blocking connect returns: `0` ok; `PICO_ERROR_BADAUTH` (wrong password); `PICO_ERROR_CONNECT_FAILED`; timeout variants also `PICO_ERROR_TIMEOUT`.
- Async connect only *starts*; poll `cyw43_wifi_link_status` afterwards.
- `cyw43_arch_disable_sta_mode()` disconnects; re-check via `cyw43_wifi_link_status`.
- `cyw43_arch_gpio_put/get` skip error checking — use low-level `cyw43_gpio_set`/`cyw43_gpio_get` to see errors.
- lwIP is not thread-safe everywhere: bracket non-callback lwIP calls with `cyw43_arch_lwip_begin`/`_end` (no-ops but good practice in poll mode; harmless-and-optional inside lwIP callbacks).
- Threading per variant: **poll** — nothing cross-core/IRQ safe; **threadsafe_background** — cyw43.h calls OK from either core or lwIP callbacks, lwIP bracketed, callbacks are IRQ context; **sys_freertos** — cyw43.h from any task or lwIP callbacks but **not from IRQs**, RAW lwIP bracketed, blocking socket API usable from tasks.

## cyw43_driver high-level (cyw43.h) & cyw43_ll low-level
### Purpose / when to reach for it
- `cyw43_driver` module = Pico W wireless driver; `cyw43_ll` = low-level interface beneath it. Used directly only when not going through `pico_cyw43_arch` conveniences.
### Key API / integration points
```c
cyw43_t cyw43_state;                       // singleton; always pass &cyw43_state
void cyw43_init(cyw43_t *self);            void cyw43_deinit(cyw43_t *self);
int  cyw43_wifi_set_up(cyw43_t *self, int itf, bool up, uint32_t country);
int  cyw43_wifi_join(cyw43_t *self, size_t ssid_len, const uint8_t *ssid, size_t key_len,
                     const uint8_t *key, uint32_t auth_type, const uint8_t *bssid, uint32_t channel);
int  cyw43_wifi_leave(cyw43_t *self, int itf);
int  cyw43_wifi_link_status(cyw43_t *self, int itf);   // wifi-only status
int  cyw43_tcpip_link_status(cyw43_t *self, int itf);  // superset incl. IP
int  cyw43_wifi_scan(cyw43_t *self, cyw43_wifi_scan_options_t *opts, void *env,
                     int (*result_cb)(void *, const cyw43_ev_scan_result_t *));
static bool cyw43_wifi_scan_active(cyw43_t *self);
int  cyw43_wifi_pm(cyw43_t *self, uint32_t pm);        // AFTER cyw43_wifi_set_up
int  cyw43_wifi_get_pm(cyw43_t *self, uint32_t *pm);   // 0x00adbrrm: a=li_assoc d=dtim b=beacon rr=sleep_ret m=mode
int  cyw43_wifi_get_rssi(cyw43_t *self, int32_t *rssi);
int  cyw43_wifi_get_mac(cyw43_t *self, int itf, uint8_t mac[6]);
int  cyw43_wifi_get_bssid(cyw43_t *self, uint8_t bssid[6]);
int  cyw43_send_ethernet(cyw43_t *self, int itf, size_t len, const void *buf, bool is_pbuf);
int  cyw43_ioctl(cyw43_t *self, uint32_t cmd, size_t len, uint8_t *buf, uint32_t iface);
int  cyw43_wifi_update_multicast_filter(cyw43_t *self, uint8_t *addr, bool add);
// AP mode
static void cyw43_wifi_ap_set_ssid/password/auth/channel(...);
void cyw43_wifi_ap_get_max_stas(cyw43_t *self, int *max_stas);
void cyw43_wifi_ap_get_stas(cyw43_t *self, int *num_stas, uint8_t *macs);
// Callbacks the IP-stack integration must provide:
void cyw43_cb_tcpip_init/deinit(cyw43_t *self, int itf);
void cyw43_cb_tcpip_set_link_up/down(cyw43_t *self, int itf);
// low-level: cyw43_ll_init/bus_init/process_packets/send_ethernet/wifi_on/wifi_join/wifi_ap_init/...
// ll callbacks: cyw43_cb_read_host_interrupt_pin, cyw43_cb_ensure_awake,
//               cyw43_cb_process_async_event, cyw43_cb_process_ethernet
// globals: cyw43_poll (fn ptr), cyw43_sleep
```
### Variants and when each applies
- Interfaces: `CYW43_ITF_STA` (client) / `CYW43_ITF_AP` (access point).
### Configuration (constants worth memorizing)
- Auth: `CYW43_AUTH_OPEN` (0), `CYW43_AUTH_WPA_TKIP_PSK` (0x00200002), `CYW43_AUTH_WPA2_AES_PSK` (0x00400004, **preferred**), `CYW43_AUTH_WPA2_MIXED_PSK` (0x00400006, treated same as WPA2_AES_PSK), `CYW43_AUTH_WPA3_SAE_AES_PSK` (0x01000004), `CYW43_AUTH_WPA3_WPA2_AES_PSK` (0x01400004).
- Link status: `CYW43_LINK_DOWN` (0), `CYW43_LINK_JOIN` (1), `CYW43_LINK_NOIP` (2, wifi but no IP), `CYW43_LINK_UP` (3), `CYW43_LINK_FAIL` (-1), `CYW43_LINK_NONET` (-2), `CYW43_LINK_BADAUTH` (-3). Negative = error. `cyw43_wifi_link_status` for `CYW43_ITF_AP` is always `CYW43_LINK_DOWN`.
- Power management: `CYW43_DEFAULT_PM` == `CYW43_PERFORMANCE_PM` = `cyw43_pm_value(CYW43_PM2_POWERSAVE_MODE, 200, 1, 1, 10)`; `CYW43_NONE_PM` = `cyw43_pm_value(CYW43_NO_POWERSAVE_MODE, 10, 0, 0, 0)`; `CYW43_AGGRESSIVE_PM` = `cyw43_pm_value(CYW43_PM1_POWERSAVE_MODE, 10, 0, 0, 0)`. `pm2_sleep_ret_ms` must be 10–2000 ms and divisible by 10. Modes: NO_POWERSAVE / PM1 (aggressive, throughput hit) / PM2 (high throughput, preferred).
- Country: `CYW43_COUNTRY(A, B, REV)` = `(unsigned char)(A) | ((unsigned char)(B) << 8) | ((REV) << 16)`; `CYW43_COUNTRY_WORLDWIDE` = `CYW43_COUNTRY('X','X',0)`. Full list includes UK=`('G','B',0)`, USA=`('U','S',0)`, GERMANY=`('D','E',0)`, SWITZERLAND=`('C','H',0)` (not `'S','W'`), SPAIN=`('E','S',0)`, SOUTH_AFRICA=`('Z','A',0)`, SOUTH_KOREA=`('K','R',0)`, etc.
- `CYW43_CHANNEL_NONE` (0xffffffff): pass to `cyw43_wifi_join`/`cyw43_ll_wifi_join` when bssid is given but channel is unspecified.
- Trace flags: `CYW43_TRACE_ASYNC_EV`, `CYW43_TRACE_ETH_TX`, `CYW43_TRACE_ETH_RX`, `CYW43_TRACE_ETH_FULL`, `CYW43_TRACE_MAC`.
- ioctl codes of note: `CYW43_IOCTL_GET_RSSI` (0xfe), `CYW43_IOCTL_SET_MONITOR` (0xd9), `CYW43_IOCTL_GET_CHANNEL` (0x3a), `CYW43_IOCTL_SET_DISASSOC` (0x69), `GET/SET_VAR` (0x20c/0x20f).
- Other ll constants: `CYW43_BUS_MAX_BLOCK_SIZE` 16384, `CYW43_LL_STATE_SIZE_WORDS` (526+1), `CYW43_BACKPLANE_READ_PAD_LEN_BYTES` 0.
### Gotchas
- `cyw43_wifi_set_up` turns wifi on, sets country (regulation), and initializes PM to `CYW43_DEFAULT_PM`; enabling `up=false` only matters for AP (ignored for STA).
- `cyw43_wifi_join` can take **many seconds**; poll `cyw43_wifi_link_status`/`cyw43_tcpip_link_status` after success. `channel` is only used when `bssid` is non-NULL.
- Scan is complete when `cyw43_wifi_scan_active` returns false; `opts` fields are currently ignored.
- RSSI returns 0 if called before a network is connected.
- `cyw43_wifi_pm`/`cyw43_wifi_get_pm` should be called after `cyw43_wifi_set_up`.

## Cross-cutting init order cheat sheet
1. **pico_cyw43_arch route (recommended)**: `cyw43_arch_init[_with_country]` → `cyw43_arch_enable_sta_mode` / `enable_ap_mode` → `cyw43_arch_wifi_connect_*` → (poll variant only) periodic `cyw43_arch_poll()` → `cyw43_arch_deinit()`.
2. **Manual async_context route**: create `async_context` → `cyw43_arch_set_async_context()` *before* init (or `cyw43_driver_init(ctx)` + `lwip_nosys_init(ctx)` / `lwip_freertos_init(ctx)`).
3. **BTstack**: provide `btstack_config.h` → link `pico_btstack_ble/classic` (+`pico_btstack_cyw43`) → `btstack_run_loop_async_context_get_instance(ctx)` with `hci_transport_cyw43_instance()` and `btstack_chipset_cyw43_instance()`.
4. **RP2040 vs RP2350 in this slice**: `MBEDTLS_SHA256_ALT` needs `LIB_PICO_SHA256` (absent on RP2040); BTstack flash NVM shifts three-sectors-from-end on RP2350 when `PICO_RP2350_A2_SUPPORTED` for errata RP2350-E10.
