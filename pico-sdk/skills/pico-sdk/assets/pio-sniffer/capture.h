/*
 * capture.h - PIO bus capture engine for RP2040 / RP2350 (Pico SDK 2.x).
 *
 * Runs on core 1. A PIO state machine samples CAPTURE_PIN_COUNT consecutive GPIOs into its RX
 * FIFO; two DMA channels ping-pong (crossed CHAIN_TO) that FIFO into per-channel ring-wrapped
 * pools in SRAM; the DMA completion IRQ publishes finished blocks. Core 0 consumes them with
 * capture_acquire_block().
 *
 * Build-time knobs (override with target_compile_definitions):
 *
 *   CAPTURE_PIN_BASE     first GPIO captured (default 0). Sample bit N = GPIO (CAPTURE_PIN_BASE + N).
 *   CAPTURE_PIN_COUNT    consecutive GPIOs captured; the PIO programs in sniffer.pio sample 8 (default 8).
 *   CAPTURE_MODE         0 = continuous sampler, 1 = clock-strobed sampler on GPIO CAPTURE_PIN_BASE (default 0).
 *   CAPTURE_SAMPLE_HZ    continuous mode only: nominal samples per second (default 10 MHz).
 *   CAPTURE_BLOCK_WORDS  32-bit words per block; 4 samples per word (default 256 -> 1 KB, 1024 samples).
 *   CAPTURE_POOL_BYTES   SRAM per DMA channel (default 16384). Power of two, at most 32768: the DMA's
 *                        hardware address ring is bounded to that, and it is what keeps a channel from
 *                        ever writing outside its own pool. Each pool holds CAPTURE_POOL_BYTES / block
 *                        bytes slots; slot 0 of every pool is reserved for dropped blocks, the rest are
 *                        the ring the consumer reads from.
 */
#ifndef PIO_SNIFFER_CAPTURE_H
#define PIO_SNIFFER_CAPTURE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifndef CAPTURE_PIN_BASE
#define CAPTURE_PIN_BASE 0u
#endif
#ifndef CAPTURE_PIN_COUNT
#define CAPTURE_PIN_COUNT 8u
#endif
#ifndef CAPTURE_MODE
#define CAPTURE_MODE 0u
#endif
#ifndef CAPTURE_SAMPLE_HZ
#define CAPTURE_SAMPLE_HZ 10000000u
#endif
#ifndef CAPTURE_BLOCK_WORDS
#define CAPTURE_BLOCK_WORDS 256u
#endif
#ifndef CAPTURE_POOL_BYTES
#define CAPTURE_POOL_BYTES 16384u
#endif

#define CAPTURE_MODE_CONTINUOUS 0u
#define CAPTURE_MODE_CLOCKED 1u

#define CAPTURE_SAMPLE_BITS 8u
#define CAPTURE_SAMPLES_PER_WORD (32u / CAPTURE_SAMPLE_BITS)

#define CAPTURE_DMA_CHANNELS 2u
#define CAPTURE_BLOCK_BYTES (CAPTURE_BLOCK_WORDS * 4u)
#define CAPTURE_SLOTS_PER_POOL (CAPTURE_POOL_BYTES / CAPTURE_BLOCK_BYTES)
/* Kept-block capacity: both pools minus the two scratch slots. */
#define CAPTURE_RING_BLOCKS (CAPTURE_DMA_CHANNELS * (CAPTURE_SLOTS_PER_POOL - 1u))

/* What the host needs to know to decode the stream. Valid after capture_ready(). */
typedef struct {
    uint32_t mode;        /* CAPTURE_MODE_CONTINUOUS or CAPTURE_MODE_CLOCKED */
    uint32_t sample_hz;   /* continuous: nominal rate; clock-strobed: 0 (the bus clock sets the rate) */
    uint32_t clk_hz;      /* system clock the PIO divider is derived from */
    uint32_t pin_base;    /* GPIO of sample bit 0 */
    uint32_t pin_count;   /* sampled GPIOs: pin_base .. pin_base + pin_count - 1 */
    uint32_t block_words; /* words per block returned by capture_acquire_block() */
    uint32_t ring_blocks; /* kept-block capacity of the ring, in blocks */
} capture_info_t;

typedef struct {
    uint32_t captured;  /* blocks accounted for: published + dropped */
    uint32_t published; /* blocks handed to the consumer */
    uint32_t dropped;   /* blocks discarded: ring full (sent to a scratch slot) or captured while the
                         * IRQ handler was late (stale re-fire, never published) */
} capture_stats_t;

/* Core 1 entry point: multicore_launch_core1(capture_core1_entry). Initialises PIO + DMA and
 * captures until reset. Returns never. */
void capture_core1_entry(void);

/* True once capture is running and capture_info() is valid. */
bool capture_ready(void);
const capture_info_t *capture_info(void);
void capture_get_stats(capture_stats_t *out);

/* Consumer API (core 0 only).
 *
 * capture_acquire_block() returns false when no block is available. On success *seq is the
 * absolute block sequence (gaps in seq = blocks dropped by the ring), *data points at
 * capture_info()->block_words words of samples owned by the caller until capture_release_block()
 * is called. Blocks are returned in capture order. Never call from an IRQ handler. */
bool capture_acquire_block(uint32_t *seq, const uint32_t **data, uint32_t *words);
void capture_release_block(void);

#endif /* PIO_SNIFFER_CAPTURE_H */
