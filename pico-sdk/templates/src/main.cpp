/**
 * RP2040 + FreeRTOS SMP firmware (final).
 *
 * Proves on real hardware:
 *   - Pico SDK build + boot (USB CDC console over the on-board USB).
 *   - FreeRTOS SMP on BOTH Cortex-M0+ cores: blink task pinned to core 0,
 *     log task pinned to core 1 (requires configUSE_CORE_AFFINITY=1).
 *   - Mutex-guarded printf across tasks (no interleaved USB CDC output).
 */
#include <stdio.h>

#include "pico/stdlib.h"

#include "FreeRTOS.h"
#include "task.h"
#include "semphr.h"

static SemaphoreHandle_t g_stdio_mutex = NULL;

extern "C" void vApplicationStackOverflowHook(TaskHandle_t xTask, char *pcTaskName)
{
    (void)xTask;
    (void)pcTaskName;
    for (;;) {
        tight_loop_contents();
    }
}

/* Pinned to core 0: blink the on-board LED (GPIO 25) and report. */
static void blink_task(void *pvParameters)
{
    (void)pvParameters;
    gpio_init(PICO_DEFAULT_LED_PIN);
    gpio_set_dir(PICO_DEFAULT_LED_PIN, GPIO_OUT);
    bool on = false;

    for (;;) {
        on = !on;
        gpio_put(PICO_DEFAULT_LED_PIN, on);
        xSemaphoreTake(g_stdio_mutex, portMAX_DELAY);
        printf("[core %d] blink %s\n", get_core_num(), on ? "on" : "off");
        xSemaphoreGive(g_stdio_mutex);
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

/* Pinned to core 1: report ticks + heap stats. */
static void log_task(void *pvParameters)
{
    (void)pvParameters;
    int n = 0;

    for (;;) {
        xSemaphoreTake(g_stdio_mutex, portMAX_DELAY);
        printf("[core %d] tick %d heap-free %u\n",
               get_core_num(), n++, (unsigned)xPortGetFreeHeapSize());
        xSemaphoreGive(g_stdio_mutex);
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

int main(void)
{
    stdio_init_all();
    busy_wait_ms(2000); /* wait for USB CDC enumeration (pure spin, no RTOS) */

    g_stdio_mutex = xSemaphoreCreateMutex();

    printf("=== RP2040 FreeRTOS SMP boot ===\n");

    /* Pin blink to core 0, log to core 1. */
    xTaskCreateAffinitySet(blink_task, "blink", 512, NULL,
                           tskIDLE_PRIORITY + 1, (1 << 0), NULL);
    xTaskCreateAffinitySet(log_task, "log", 1024, NULL,
                           tskIDLE_PRIORITY + 2, (1 << 1), NULL);

    vTaskStartScheduler(); /* never returns */

    for (;;) {
        tight_loop_contents();
    }
    return 0;
}
