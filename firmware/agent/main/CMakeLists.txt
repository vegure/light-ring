# Keep the board drivers identical to the frozen v0.6.10 manufacturing baseline.
set(board "${CMAKE_CURRENT_LIST_DIR}/../../main")
idf_component_register(
    SRCS "main.c" "radio.c" "${board}/board.c" "${board}/adc.c"
         "${board}/i2c_bus.c" "${board}/imu.c" "${board}/mag.c" "${board}/leds.c"
         "${board}/mic.c" "${board}/storage.c" "${board}/power_sleep.c"
    INCLUDE_DIRS "." "${board}"
    PRIV_REQUIRES core agent bt esp_pm esp_driver_gpio esp_driver_rmt
                  esp_driver_i2c esp_driver_i2s esp_adc esp_timer nvs_flash
                  esp_hw_support esp_system)

# Sibling board files lie outside ESP-IDF's default project path mapping.
# Do not embed the developer's checkout path in ESP_ERROR_CHECK diagnostics.
get_filename_component(firmware_root "${CMAKE_CURRENT_LIST_DIR}/../.." REALPATH)
target_compile_options(${COMPONENT_LIB} PRIVATE "-ffile-prefix-map=${firmware_root}=/firmware")
