/**
 * PIO bus sniffer for RP2040 / RP2350 (Pico SDK 2.x) - core 0 side.
 *
 * Core 1 captures (see capture.c). Core 0 is the only core that touches stdio, because the SDK's
 * USB CDC driver runs the TinyUSB device task from whichever core writes - see the note in
 * capture.c and the SDK's stdio_usb.c. Core 0 waits for a CDC host, describes the capture with
 * one INFO frame, then forwards every captured block as a DATA frame.
 *
 * Wire format (all fields little-endian, as both chips are):
 *
 *   frame  := header payload?
 *   header := u32 magic "PSNF" | u16 version (=1) | u16 type | u32 seq | u16 words | u16 sample_bits   (16 bytes)
 *   type 1 INFO : payload = u32 mode, u32 sample_hz, u32 clk_hz, u32 pin_base, u32 pin_count,
 *                          u32 block_words, u32 ring_blocks                                     (28 bytes)
 *   type 2 DATA : payload = `words` x u32, each four 8-bit samples, oldest in bits 31:24.
 *                 `seq` is the absolute block number: a gap means the ring dropped blocks.
 *
 * The host side is host/pio_sniff.py.
 */
#include <string.h>

#include "pico/binary_info.h"
#include "pico/multicore.h"
#include "pico/stdio_usb.h"
#include "pico/stdlib.h"

#include "capture.h"

#define FRAME_MAGIC 0x464E5350u /* "PSNF" */
#define FRAME_VERSION 1u
#define FRAME_TYPE_INFO 1u
#define FRAME_TYPE_DATA 2u

typedef struct {
    uint32_t magic;
    uint16_t version;
    uint16_t type;
    uint32_t seq;
    uint16_t words;
    uint16_t sample_bits;
} frame_header_t;
_Static_assert(sizeof(frame_header_t) == 16u, "the wire header must be exactly 16 bytes");

typedef struct {
    uint32_t mode;
    uint32_t sample_hz;
    uint32_t clk_hz;
    uint32_t pin_base;
    uint32_t pin_count;
    uint32_t block_words;
    uint32_t ring_blocks;
} frame_info_t;
_Static_assert(sizeof(frame_info_t) == 28u, "the INFO payload must be exactly 28 bytes");

/* One frame is assembled here so header and payload leave in a single stdio call. */
static uint8_t tx_frame[sizeof(frame_header_t) + CAPTURE_BLOCK_WORDS * 4u];

/* Program name, version, description and URL are set from CMakeLists.txt (pico_set_program_*).
 * The pin mask has no CMake helper, so it is declared here. */
bi_decl(bi_pin_mask_with_name(((1u << CAPTURE_PIN_COUNT) - 1u) << CAPTURE_PIN_BASE, "SNIFF"));

static void send_frame(uint16_t type, uint32_t seq, uint16_t words, const void *payload, size_t payload_len) {
    const frame_header_t h = {
        .magic = FRAME_MAGIC,
        .version = FRAME_VERSION,
        .type = type,
        .seq = seq,
        .words = words,
        .sample_bits = CAPTURE_SAMPLE_BITS,
    };
    memcpy(tx_frame, &h, sizeof h);
    if (payload_len != 0u) {
        memcpy(tx_frame + sizeof h, payload, payload_len);
    }
    /* newline=false, cr_translation=false: the bytes go on the wire untouched. The CDC driver may
     * stop part-way if the host disconnects or stalls; the host re-syncs on the magic. */
    stdio_put_string((const char *)tx_frame, (int)(sizeof h + payload_len), false, false);
}

static void send_info(void) {
    const capture_info_t *i = capture_info();
    const frame_info_t info = {
        .mode = i->mode,
        .sample_hz = i->sample_hz,
        .clk_hz = i->clk_hz,
        .pin_base = i->pin_base,
        .pin_count = i->pin_count,
        .block_words = i->block_words,
        .ring_blocks = i->ring_blocks,
    };
    send_frame(FRAME_TYPE_INFO, 0u, 0u, &info, sizeof info);
}

static void forward_blocks(bool to_host) {
    uint32_t seq;
    const uint32_t *data;
    uint32_t words;
    while (capture_acquire_block(&seq, &data, &words)) {
        if (to_host) {
            send_frame(FRAME_TYPE_DATA, seq, (uint16_t)words, data, (size_t)words * 4u);
        }
        capture_release_block();
    }
}

int main(void) {
    stdio_init_all();

    multicore_launch_core1(capture_core1_entry);
    while (!capture_ready()) {
        tight_loop_contents();
    }

    /* The capture runs from here on, whether or not a host is listening. Without a host the blocks
     * are released as they arrive so the ring never fills with stale data. */
    bool connected = false;
    for (;;) {
        /* stdio_usb_connected() is true once the host asserts DTR - a terminal or pyserial does. */
        const bool host_now = stdio_usb_connected();
        if (host_now && !connected) {
            connected = true;
            send_info();
        } else if (!host_now) {
            connected = false;
        }
        forward_blocks(connected);
        tight_loop_contents();
    }
}
