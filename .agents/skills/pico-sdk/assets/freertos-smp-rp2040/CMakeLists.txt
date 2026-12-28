cmake_minimum_required(VERSION 3.13)

# Pull in the Pico SDK (uses the PICO_SDK_PATH environment variable or -DPICO_SDK_PATH=).
include(pico_sdk_import.cmake)

# ---- FreeRTOS SMP (RP2040 port) ----
# The import MUST run after pico_sdk_import (so PICO_PLATFORM is resolved)
# and BEFORE project(). It provides the FreeRTOS-Kernel-Heap4 target.
set(FREERTOS_KERNEL_PATH ${CMAKE_CURRENT_LIST_DIR}/lib/FreeRTOS-Kernel)
include(${FREERTOS_KERNEL_PATH}/portable/ThirdParty/GCC/RP2040/FreeRTOS_Kernel_import.cmake)

project(firmware C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)

pico_sdk_init()

add_executable(firmware
    src/main.cpp
)

# FreeRTOSConfig.h lives here.
target_include_directories(firmware PRIVATE
    ${CMAKE_CURRENT_LIST_DIR}/include
)

# ---- Edge Impulse / LiteRT Micro (OPTIONAL) ----
# After exporting your impulse from Edge Impulse Studio, place it under
# lib/ei/{edge-impulse-sdk,model-parameters,tflite-model} and uncomment:
#
# set(EI_DIR ${CMAKE_CURRENT_LIST_DIR}/lib/ei)
# file(GLOB_RECURSE EI_SOURCES
#     ${EI_DIR}/edge-impulse-sdk/*.cpp
#     ${EI_DIR}/edge-impulse-sdk/*.cc
#     ${EI_DIR}/edge-impulse-sdk/*.c
#     ${EI_DIR}/tflite-model/*.cpp
#     ${EI_DIR}/tflite-model/*.c
#     ${EI_DIR}/model-parameters/*.cpp
#     ${EI_DIR}/model-parameters/*.c
# )
# target_sources(firmware PRIVATE ${EI_SOURCES})
# target_include_directories(firmware PRIVATE
#     ${EI_DIR}                               # parent: for "edge-impulse-sdk/..." includes
#     ${EI_DIR}/edge-impulse-sdk
#     ${EI_DIR}/edge-impulse-sdk/tensorflow
#     ${EI_DIR}/edge-impulse-sdk/dsp
#     ${EI_DIR}/edge-impulse-sdk/classifier
#     ${EI_DIR}/edge-impulse-sdk/porting
#     ${EI_DIR}/edge-impulse-sdk/third_party
#     ${EI_DIR}/edge-impulse-sdk/third_party/flatbuffers/include
#     ${EI_DIR}/edge-impulse-sdk/third_party/gemmlowp
#     ${EI_DIR}/edge-impulse-sdk/third_party/ruy
#     ${EI_DIR}/tflite-model
#     ${EI_DIR}/model-parameters
# )
# target_compile_definitions(firmware PRIVATE
#     EIDSP_QUANTIZE_FILTERBANK=0            # Edge Impulse's RP2040 default
#     EI_CLASSIFIER_TFLITE_ENABLE_CMSIS_NN=0  # M0+ has no DSP/SIMD: pure-C fallback
#     EI_CLASSIFIER_ALLOCATION_STATIC
# )

target_link_libraries(firmware
    pico_stdlib
    FreeRTOS-Kernel-Heap4
)

# USB CDC console (disable UART unless a debug-probe UART is wired).
pico_enable_stdio_usb(firmware 1)
pico_enable_stdio_uart(firmware 0)

# Generate .uf2, .bin, .hex, .dis.
pico_add_extra_outputs(firmware)
