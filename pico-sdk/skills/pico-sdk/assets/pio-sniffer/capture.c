/*
 * capture.c - PIO bus capture engine for RP2040 / RP2350 (Pico SDK 2.x). Runs on core 1.
 *
 * Data path:
 *
 *   GPIO[BASE..BASE+7] --> PIO SM (in pins, 8 / autopush 32) --> RX FIFO --> 2 DMA channels
 *   (crossed CHAIN_TO ping-pong) --> per-channel SRAM pool --> core 0 --> USB CDC
 *
 * Ring design (read this before changing it):
 *
 *   - The two DMA channels ping-pong with crossed CHAIN_TO, the pattern the RP2040 datasheet
 *     describes for sustained throughput (RP-008371-DS-3 sections 2.5.2.2 and 2.5.6.1): when a
 *     channel completes it immediately starts the other one, and this file's IRQ handler
 *     reconfigures the channel that just finished. The DMA never stops between blocks.
 *   - TRANS_COUNT reloads from the last value written on every trigger (datasheet 2.5.1.2), so the
 *     handler only rewrites WRITE_ADDR. WRITE_ADDR is a live register: after a block it points
 *     just past that block.
 *   - Each channel owns one naturally-aligned pool and RING_SIZE (CTRL.RING_SIZE) wraps its write
 *     address inside that pool. A channel therefore can never write outside its own pool.
 *   - Pool layout, per channel: kept slots 0..S-2 round-robin, slot S-1 = scratch. When the ring
 *     holds CAPTURE_RING_LIMIT unread blocks, new blocks go to scratch and are counted dropped
 *     (they still consume a sequence number, so the host sees the gap).
 *   - Late handler. If the handler is more than one block late, the chain re-fires a channel with
 *     its stale WRITE_ADDR and that block lands one slot further in the same pool. The live
 *     WRITE_ADDR tells the handler exactly how many such blocks started; they are counted dropped,
 *     and the handler never writes the registers of a channel that is running. Because the limit is
 *     three below capacity, up to two stale re-fires after any block can only touch slots whose
 *     previous block the consumer has already released: data is dropped, never corrupted.
 */
#include "capture.h"

#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/irq.h"
#include "hardware/pio.h"
#include "pico/multicore.h"
#include "pico/stdlib.h"

#include "sniffer.pio.h" /* generated from sniffer.pio by pico_generate_pio_header() */

#define CAPTURE_DMA_IRQ 0 /* DMA_IRQ_0, serviced on core 1 */

#if CAPTURE_POOL_BYTES == 2048u
#define CAPTURE_POOL_RING_BITS 11u
#elif CAPTURE_POOL_BYTES == 4096u
#define CAPTURE_POOL_RING_BITS 12u
#elif CAPTURE_POOL_BYTES == 8192u
#define CAPTURE_POOL_RING_BITS 13u
#elif CAPTURE_POOL_BYTES == 16384u
#define CAPTURE_POOL_RING_BITS 14u
#elif CAPTURE_POOL_BYTES == 32768u
#define CAPTURE_POOL_RING_BITS 15u
#else
#error "CAPTURE_POOL_BYTES must be 2048, 4096, 8192, 16384 or 32768"
#endif

#define CAPTURE_SCRATCH_SLOT (CAPTURE_SLOTS_PER_POOL - 1u)
#define CAPTURE_STALE_TOLERANCE 2u
/* The producer stops assigning slots this many blocks below full capacity. See "Late handler". */
#define CAPTURE_RING_LIMIT (CAPTURE_RING_BLOCKS - CAPTURE_STALE_TOLERANCE - 1u)
/* Descriptor ring: one entry per kept block. The producer writes entry n when block n is assigned,
 * while the consumer may still need entry n - CAPTURE_RING_BLOCKS. */
#define CAPTURE_DESC_COUNT (CAPTURE_RING_BLOCKS + 4u)

_Static_assert(CAPTURE_DMA_CHANNELS == 2u, "the ping-pong assumes exactly two DMA channels");
_Static_assert(CAPTURE_PIN_COUNT == CAPTURE_SAMPLE_BITS,
               "the sniffer programs sample exactly CAPTURE_SAMPLE_BITS pins; edit sniffer.pio to change");
_Static_assert(CAPTURE_MODE == CAPTURE_MODE_CONTINUOUS || CAPTURE_MODE == CAPTURE_MODE_CLOCKED,
               "CAPTURE_MODE must be CAPTURE_MODE_CONTINUOUS (0) or CAPTURE_MODE_CLOCKED (1)");
_Static_assert(CAPTURE_BLOCK_WORDS >= 1u, "CAPTURE_BLOCK_WORDS must be >= 1");
_Static_assert(CAPTURE_PIN_BASE + CAPTURE_PIN_COUNT <= 32u, "capture pins must sit in GPIO 0..31 on every board");
_Static_assert(CAPTURE_SLOTS_PER_POOL >= 4u,
               "CAPTURE_POOL_BYTES must hold at least three kept slots and the scratch slot");

typedef struct {
    uint32_t seq;    /* absolute block sequence (gaps = dropped blocks) */
    uint8_t channel; /* DMA channel index that captured it */
    uint8_t slot;    /* index inside that channel's pool */
    uint8_t _pad[2];
} capture_desc_t;

typedef struct {
    PIO pio;
    uint sm;
    uint dma_ch[CAPTURE_DMA_CHANNELS];

    /* Producer state: only ever touched by the DMA IRQ handler on core 1. */
    uint32_t seq_next;     /* absolute sequence number of the next block to start */
    uint32_t assigned;     /* kept blocks given a slot so far (descriptor index = assigned % DESC) */
    uint32_t next_slot[CAPTURE_DMA_CHANNELS]; /* round-robin kept slot per channel */
    bool block_kept[CAPTURE_DMA_CHANNELS];    /* is the block this channel is filling a kept slot? */
    uintptr_t expected_end[CAPTURE_DMA_CHANNELS]; /* WRITE_ADDR once the armed block completes */
    uint32_t dropped;      /* blocks sent to scratch, or started by a stale re-fire */

    /* Shared between cores. published/consumed are the only cross-core counters; SRAM is uncached
     * on both chips, so compiler barriers are enough to order the accesses around them. */
    volatile uint32_t published; /* kept blocks completed and readable (producer writes) */
    volatile uint32_t consumed;  /* kept blocks released by the consumer (consumer writes) */
    volatile bool ready;
    capture_info_t info;
} capture_state_t;

/* One naturally-aligned pool per DMA channel; the hardware write ring is the pool size. */
static _Alignas(CAPTURE_POOL_BYTES) uint32_t cap_pool[CAPTURE_DMA_CHANNELS][CAPTURE_POOL_BYTES / 4u];
_Static_assert(_Alignof(cap_pool) == CAPTURE_POOL_BYTES, "pools must be naturally aligned for the DMA ring");

static capture_desc_t cap_desc[CAPTURE_DESC_COUNT];
static capture_state_t cap;

/* ------------------------------------------------------------------ producer */

/* Point an IDLE channel at its next destination. Never call on a running channel: WRITE_ADDR is a
 * live register and a write takes effect immediately. */
static void capture_arm_channel(uint i) {
    const uint ch = cap.dma_ch[i];
    const uint32_t seq = cap.seq_next++;
    uint32_t slot = CAPTURE_SCRATCH_SLOT;

    /* Kept slots in [consumed, assigned) are being filled or are unread. A slot is revisited every
     * CAPTURE_RING_BLOCKS kept blocks, so staying below CAPTURE_RING_LIMIT also leaves the slack
     * that keeps a stale re-fire out of unread slots. */
    if (cap.assigned - cap.consumed < CAPTURE_RING_LIMIT) {
        slot = cap.next_slot[i];
        capture_desc_t *d = &cap_desc[cap.assigned % CAPTURE_DESC_COUNT];
        d->seq = seq;
        d->channel = (uint8_t)i;
        d->slot = (uint8_t)slot;
        cap.next_slot[i] = (slot + 1u == CAPTURE_SCRATCH_SLOT) ? 0u : slot + 1u;
        cap.assigned++;
        cap.block_kept[i] = true;
    } else {
        cap.block_kept[i] = false;
        cap.dropped++;
    }
    const uintptr_t start = (uintptr_t)&cap_pool[i][slot * CAPTURE_BLOCK_WORDS];
    dma_channel_set_write_addr(ch, (volatile void *)start, false);
    cap.expected_end[i] = start + CAPTURE_BLOCK_BYTES;
    /* TRANS_COUNT is not rewritten: the hardware reloads it from the value set at configure time. */
}

static void capture_handle_completion(uint i) {
    const uint ch = cap.dma_ch[i];

    /* The block that just finished is readable; its descriptor was written when it was armed. */
    if (cap.block_kept[i]) {
        cap.block_kept[i] = false;
        __compiler_memory_barrier();
        cap.published++;
    }

    /* Blocks the chain started on its own since the one we armed: WRITE_ADDR is live, so the
     * distance past the end of the armed block counts them, the one in flight included. */
    const bool busy = dma_channel_is_busy(ch);
    const uintptr_t cur = dma_channel_hw_addr(ch)->write_addr;
    const uint32_t past = (uint32_t)((cur - cap.expected_end[i]) & (CAPTURE_POOL_BYTES - 1u));
    uint32_t stale = (past + CAPTURE_BLOCK_BYTES - 1u) / CAPTURE_BLOCK_BYTES;
    if (busy && stale == 0u) {
        stale = 1u; /* re-fired, but no word written yet */
    }
    cap.seq_next += stale;
    cap.dropped += stale;
    cap.expected_end[i] += (uintptr_t)stale * CAPTURE_BLOCK_BYTES;

    if (busy) {
        /* Its stale block is still in flight. Leave the live registers alone; when it completes
         * this runs again (block_kept is false, the distance is zero) and re-arms the channel. */
        return;
    }
    capture_arm_channel(i);
}

static void capture_dma_irq_handler(void) {
    bool done[CAPTURE_DMA_CHANNELS];
    for (uint i = 0; i < CAPTURE_DMA_CHANNELS; i++) {
        done[i] = dma_irqn_get_channel_status(CAPTURE_DMA_IRQ, cap.dma_ch[i]);
        if (done[i]) {
            dma_irqn_acknowledge_channel(CAPTURE_DMA_IRQ, cap.dma_ch[i]);
        }
    }
    /* Each channel's bookkeeping is independent, so the order does not matter when both completed
     * before this handler ran. */
    for (uint i = 0; i < CAPTURE_DMA_CHANNELS; i++) {
        if (done[i]) {
            capture_handle_completion(i);
        }
    }
}

/* ------------------------------------------------------------------ init */

static void capture_init(void) {
    const bool clocked = (CAPTURE_MODE == CAPTURE_MODE_CLOCKED);
    const pio_program_t *program = clocked ? &sniffer_clkd_program : &sniffer_program;

    /* Claims a state machine, loads the program, and on RP2350B picks a PIO instance whose GPIO
     * base covers the pins. */
    PIO pio;
    uint sm, offset;
    if (!pio_claim_free_sm_and_add_program_for_gpio_range(program, &pio, &sm, &offset,
                                                          CAPTURE_PIN_BASE, CAPTURE_PIN_COUNT, true)) {
        panic("pio-sniffer: no free PIO state machine can see GPIO %u..%u",
              CAPTURE_PIN_BASE, CAPTURE_PIN_BASE + CAPTURE_PIN_COUNT - 1u);
    }
    cap.pio = pio;
    cap.sm = sm;

    for (uint pin = CAPTURE_PIN_BASE; pin < CAPTURE_PIN_BASE + CAPTURE_PIN_COUNT; pin++) {
        pio_gpio_init(pio, pin); /* PIO function on the pad; the pad keeps its pull settings */
    }
    pio_sm_set_consecutive_pindirs(pio, sm, CAPTURE_PIN_BASE, CAPTURE_PIN_COUNT, false);

    const uint32_t clk_hz = clock_get_hz(clk_sys);
    float clkdiv = 1.0f;
    if (!clocked) {
        /* sm_config_set_clkdiv accepts 1..65536 (16-bit integer + 8-bit fraction). */
        clkdiv = (float)clk_hz / (float)CAPTURE_SAMPLE_HZ;
        if (!(clkdiv >= 1.0f && clkdiv <= 65536.0f)) {
            panic("pio-sniffer: CAPTURE_SAMPLE_HZ %u needs clkdiv %.3f, outside 1..65536",
                  CAPTURE_SAMPLE_HZ, (double)clkdiv);
        }
    }

    pio_sm_config c = clocked ? sniffer_clkd_program_get_default_config(offset)
                              : sniffer_program_get_default_config(offset);
    sm_config_set_in_pin_base(&c, CAPTURE_PIN_BASE);
    /* Shift left, autopush at 32 bits: four 8-bit samples per word, oldest in bits 31:24. */
    sm_config_set_in_shift(&c, false, true, 32);
    /* All 8 FIFO entries to RX: more slack for the DMA between requests. */
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
    sm_config_set_clkdiv(&c, clkdiv);

    /* DMA: RX FIFO -> memory, paced by the state machine's RX DREQ. */
    cap.dma_ch[0] = dma_claim_unused_channel(true);
    cap.dma_ch[1] = dma_claim_unused_channel(true);
    for (uint i = 0; i < CAPTURE_DMA_CHANNELS; i++) {
        dma_channel_config dc = dma_channel_get_default_config(cap.dma_ch[i]);
        channel_config_set_transfer_data_size(&dc, DMA_SIZE_32);
        channel_config_set_read_increment(&dc, false); /* the RX FIFO is a single address */
        channel_config_set_write_increment(&dc, true);
        channel_config_set_dreq(&dc, pio_get_dreq(pio, sm, false));
        channel_config_set_chain_to(&dc, cap.dma_ch[i ^ 1u]); /* crossed: each starts the other */
        channel_config_set_ring(&dc, true, CAPTURE_POOL_RING_BITS); /* writes stay inside the pool */
        /* The destination is replaced by capture_arm_channel(); the count set here is what the
         * hardware reloads on every chain trigger. */
        dma_channel_configure(cap.dma_ch[i], &dc, &cap_pool[i][CAPTURE_SCRATCH_SLOT * CAPTURE_BLOCK_WORDS],
                              &pio->rxf[sm], CAPTURE_BLOCK_WORDS, false);
    }

    irq_set_exclusive_handler(DMA_IRQ_0, capture_dma_irq_handler);
    dma_channel_set_irq0_enabled(cap.dma_ch[0], true);
    dma_channel_set_irq0_enabled(cap.dma_ch[1], true);
    irq_set_enabled(DMA_IRQ_0, true);

    capture_arm_channel(0);
    capture_arm_channel(1);

    pio_sm_init(pio, sm, offset, &c);
    dma_channel_start(cap.dma_ch[0]); /* channel 1 is started by channel 0's first completion */
    pio_sm_set_enabled(pio, sm, true);

    cap.info.mode = clocked ? CAPTURE_MODE_CLOCKED : CAPTURE_MODE_CONTINUOUS;
    cap.info.sample_hz = clocked ? 0u : (uint32_t)((float)clk_hz / clkdiv + 0.5f);
    cap.info.clk_hz = clk_hz;
    cap.info.pin_base = CAPTURE_PIN_BASE;
    cap.info.pin_count = CAPTURE_PIN_COUNT;
    cap.info.block_words = CAPTURE_BLOCK_WORDS;
    cap.info.ring_blocks = CAPTURE_RING_BLOCKS;
    __compiler_memory_barrier();
    cap.ready = true;
}

void capture_core1_entry(void) {
    capture_init();
    for (;;) {
        __wfe(); /* woken by the DMA IRQ; all capture work happens in the handler */
    }
}

/* ------------------------------------------------------------------ queries */

bool capture_ready(void) {
    return cap.ready;
}

const capture_info_t *capture_info(void) {
    return &cap.info;
}

void capture_get_stats(capture_stats_t *out) {
    /* Informational: each counter is a single aligned 32-bit read. */
    out->published = cap.published;
    out->dropped = cap.dropped;
    out->captured = cap.published + cap.dropped;
}

/* ------------------------------------------------------------------ consumer (core 0) */

bool capture_acquire_block(uint32_t *seq, const uint32_t **data, uint32_t *words) {
    const uint32_t n = cap.consumed;
    if (n == cap.published) {
        return false;
    }
    __compiler_memory_barrier(); /* block data and descriptor were written before published */
    const capture_desc_t *d = &cap_desc[n % CAPTURE_DESC_COUNT];
    *seq = d->seq;
    *data = &cap_pool[d->channel][d->slot * CAPTURE_BLOCK_WORDS];
    *words = CAPTURE_BLOCK_WORDS;
    return true;
}

void capture_release_block(void) {
    __compiler_memory_barrier(); /* finished reading before the slot can be reassigned */
    cap.consumed++;
}
