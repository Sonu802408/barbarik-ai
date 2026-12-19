# BARBARIK AI — Step 7: Firmware, Software & Embedded Development Lab

## Supported Microcontrollers & Development Boards

| Board ID | Board Name | MCU / Clock | Flash | SRAM | Logic | Supported Frameworks | Native Protocols |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `esp32_devkit` | ESP32-DevKitC (WROOM-32E) | Xtensa Dual-Core LX6 @ 240 MHz | 4096 KB | 520 KB | 3.3V | `arduino`, `esp_idf`, `micropython`, `zephyr_rtos` | USB Serial, UART, I2C, SPI, BLE, Wi-Fi, MQTT, HTTP, WebSocket, CAN (TWAI) |
| `esp32_s3_devkit` | ESP32-S3-DevKitC-1 (N8R8) | Xtensa Dual-Core LX7 + SIMD @ 240 MHz | 8192 KB | 512 KB (+8 MB PSRAM) | 3.3V | `arduino`, `esp_idf`, `micropython`, `zephyr_rtos` | USB Serial, UART, I2C, SPI, BLE, Wi-Fi, MQTT, HTTP, WebSocket, CAN |
| `esp8266_nodemcu` | ESP8266 NodeMCU v3 | Tensilica L106 @ 80/160 MHz | 4096 KB | 80 KB | 3.3V | `arduino`, `micropython` | USB Serial, UART, I2C, SPI, Wi-Fi, MQTT, HTTP, WebSocket |
| `arduino_uno` | Arduino Uno R3 | ATmega328P @ 16 MHz | 32 KB | 2 KB | 5.0V | `arduino`, `bare_metal_c` | USB Serial, UART, I2C, SPI |
| `arduino_mega2560` | Arduino Mega 2560 R3 | ATmega2560 @ 16 MHz | 256 KB | 8 KB | 5.0V | `arduino`, `bare_metal_c` | USB Serial, UART, I2C, SPI |
| `arduino_nano_33_ble` | Arduino Nano 33 BLE | nRF52840 Cortex-M4F @ 64 MHz | 1024 KB | 256 KB | 3.3V | `arduino`, `zephyr_rtos` | USB Serial, UART, I2C, SPI, BLE |
| `stm32f4_blackpill` | STM32F411CEU6 BlackPill | ARM Cortex-M4F @ 100 MHz | 512 KB | 128 KB | 3.3V | `stm32cube_hal`, `arduino`, `zephyr_rtos`, `bare_metal_c` | USB Serial, UART, I2C, SPI |
| `stm32g4_nucleo` | STM32G431RB Nucleo-64 | ARM Cortex-M4F @ 170 MHz | 128 KB | 32 KB | 3.3V | `stm32cube_hal`, `arduino`, `zephyr_rtos`, `bare_metal_c` | USB Serial, UART, I2C, SPI, CAN (FDCAN) |
| `rpi_pico` | Raspberry Pi Pico (RP2040) | Dual ARM Cortex-M0+ @ 133 MHz + 2x PIO | 2048 KB | 264 KB | 3.3V | `pico_sdk`, `micropython`, `arduino`, `zephyr_rtos` | USB Serial, UART, I2C, SPI |
| `rp2040_feather` | Adafruit Feather RP2040 | Dual ARM Cortex-M0+ @ 133 MHz | 8192 KB | 264 KB | 3.3V | `arduino`, `micropython`, `pico_sdk` | USB Serial, UART, I2C, SPI |

## Required Toolchain Installations (For Full Target Binary Compilation & Flashing)

BARBARIK AI never fabricates target `.bin`/`.elf` firmware binaries or fakes physical USB hardware flashing.

- **Built-in (Zero-install)**:
  - Python 3.x `ast.parse` + `compile()` for MicroPython (`.py`) syntax verification
  - Structural C/C++ syntax analyzer + hardware pin-safety & static analysis (always available)
  - Host `gcc` / `g++` `-fsyntax-only` validation when runnable on the host OS
- **Full Cross-Compilation & Flashing (Install on Engineering Workstation)**:
  1. **PlatformIO CLI** (ESP32, ESP8266, STM32, AVR, RP2040):
     ```powershell
     python -m pip install platformio
     ```
  2. **Arduino CLI** (Arduino AVR / nRF52 / ESP32 / RP2040):
     ```powershell
     winget install ArduinoSA.CLI
     ```
  3. **ARM GNU Toolchain** (STM32 / RP2040 bare-metal):
     ```powershell
     winget install Arm.GnuArmEmbeddedToolchain
     ```
  4. **esptool** (ESP32 / ESP8266 bootloader flashing):
     ```powershell
     python -m pip install esptool
     ```
  5. **pyserial** (Optional live USB COM serial port enumeration & telemetry):
     ```powershell
     python -m pip install pyserial
     ```
