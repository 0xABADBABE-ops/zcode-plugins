cmake_minimum_required(VERSION 3.13)

# Pull in the Pico SDK (uses the PICO_SDK_PATH environment variable or -DPICO_SDK_PATH=).
include(pico_sdk_import.cmake)

project(pio_sniffer C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)

pico_sdk_init()

add_executable(pio_sniffer
    main.c
    capture.c
)

# Assemble sniffer.pio -> sniffer.h in the build directory and add it to the include path.
# The SDK finds an installed pioasm or builds one from $PICO_SDK_PATH/tools/pioasm.
pico_generate_pio_header(pio_sniffer ${CMAKE_CURRENT_LIST_DIR}/sniffer.pio)

target_link_libraries(pio_sniffer
    pico_stdlib
    pico_multicore
    hardware_pio
    hardware_dma
)

# Program metadata, shown by `picotool info -a pio_sniffer.uf2`.
pico_set_program_name(pio_sniffer "pio-sniffer")
pico_set_program_version(pio_sniffer "0.1.0")
pico_set_program_description(pio_sniffer "PIO bus sniffer: 8 GPIOs -> PIO -> DMA ring -> USB CDC")
pico_set_program_url(pio_sniffer "https://github.com/0xABADBABE-ops/zcode-plugins")

# USB CDC console (disable UART unless a debug-probe UART is wired).
pico_enable_stdio_usb(pio_sniffer 1)
pico_enable_stdio_uart(pio_sniffer 0)

# Generate .uf2, .bin, .hex, .dis.
pico_add_extra_outputs(pio_sniffer)

# ---- Capture knobs (documented in capture.h) ----
# Defaults: GPIO 0..7, continuous sampler at 10 MS/s, 256-word blocks, 16 KB pool per DMA channel.
# Any knob can be set on the cmake command line, e.g.
#   cmake -DCAPTURE_MODE=1 -DCAPTURE_PIN_BASE=6 ..      # SPI0 SCK on GPIO 6, clock-strobed sampling
#   cmake -DCAPTURE_SAMPLE_HZ=2000000 -DCAPTURE_PIN_BASE=2 ..
foreach(knob CAPTURE_PIN_BASE CAPTURE_PIN_COUNT CAPTURE_MODE CAPTURE_SAMPLE_HZ CAPTURE_BLOCK_WORDS CAPTURE_POOL_BYTES)
    if(DEFINED ${knob})
        target_compile_definitions(pio_sniffer PRIVATE ${knob}=${${knob}})
    endif()
endforeach()
