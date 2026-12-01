#pragma once

// Passed to every C++ translation unit by scripts/display-test.sh.
#define SAFEBOX_DISPLAY_TEST_SETUP
#define USER_SETUP_LOADED
#define USER_SETUP_INFO "SafeBox ST7796S/XPT2046 bench test"
#define ST7796_DRIVER

// Isolate the white screen: write to the LCD without any touch transactions
// or display reads. Set to 0 only after reconnecting the touch wiring.
#define SAFEBOX_LCD_ONLY 1

// ESP32 core 3.3.12 calls the Arduino FSPI bus 0, but its register macros
// require hardware SPI2 (2). TFT_eSPI's explicit FSPI path uses both correctly.
// The default path uses FSPI=0 as a register index and writes to address 0x10.
#define USE_FSPI_PORT

// Reassembly map B: GPIO14 is on the opposite header. Avoid camera pins,
// flash/OPI PSRAM, USB/UART, onboard LEDs, and GPIO38-40 for LCD-only testing.
#define TFT_SCLK 14
#define TFT_MOSI 21
#if SAFEBOX_LCD_ONLY
#define TFT_MISO -1
#else
#define TFT_MISO 1
// Future combined test only: leave microSD unused while GPIO39 is used.
#define TOUCH_CS 39
#endif
#define TFT_CS 47
#define TFT_DC 41
#define TFT_RST 42

// White-screen diagnostic: lower writes from 10 MHz to 1 MHz for long jumpers.
#define SPI_FREQUENCY 1000000
#define SPI_READ_FREQUENCY 6000000
#define SPI_TOUCH_FREQUENCY 1000000
#define LOAD_GLCD

// LED is physically connected to 3V3, not to a GPIO. T_IRQ is not connected.
