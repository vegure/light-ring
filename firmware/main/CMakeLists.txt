idf_component_register(
    SRCS main.c board.c adc.c i2c_bus.c imu.c mag.c leds.c mic.c optional.c storage.c power_sleep.c
    INCLUDE_DIRS .
    PRIV_REQUIRES core esp_driver_gpio esp_driver_rmt esp_driver_i2c esp_driver_i2s esp_driver_touch_sens
                  esp_adc esp_timer nvs_flash esp_hw_support esp_system
                  esp_wifi esp_event esp_netif esp_http_client mbedtls)

if(CONFIG_LR_SPEAKER)
    target_sources(${COMPONENT_LIB} PRIVATE speaker.c)
    target_add_binary_data(${COMPONENT_LIB} "sounds/mode.pcm" BINARY)
    target_add_binary_data(${COMPONENT_LIB} "sounds/level.pcm" BINARY)
endif()
if(CONFIG_LR_VOICE)
    target_sources(${COMPONENT_LIB} PRIVATE voice_client.c)
endif()
