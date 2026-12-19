import ast
import functools
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.exceptions import ServiceUnavailableError

try:
    import winreg
except ImportError:  # Non-Windows fallback
    winreg = None  # type: ignore[assignment]


BOARD_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "esp32_devkit": {
        "id": "esp32_devkit",
        "name": "ESP32-DevKitC (WROOM-32E)",
        "family": "ESP32",
        "mcu": "Xtensa Dual-Core LX6 @ 240 MHz",
        "clock_mhz": 240,
        "logic_v": 3.3,
        "flash_kb": 4096,
        "sram_kb": 520,
        "psram_kb": 0,
        "frameworks": ["arduino", "esp_idf", "micropython", "zephyr_rtos"],
        "protocols": ["usb_serial", "uart", "i2c", "spi", "ble", "wifi", "mqtt", "http", "websocket", "can"],
        "input_only_pins": [34, 35, 36, 39],
        "restricted_flash_pins": [6, 7, 8, 9, 10, 11],
        "boot_strap_pins": [0, 2, 5, 12, 15],
        "default_pins": {
            "i2c_sda": 21,
            "i2c_scl": 22,
            "spi_mosi": 23,
            "spi_miso": 19,
            "spi_sck": 18,
            "spi_cs": 5,
            "uart_tx": 17,
            "uart_rx": 16,
            "can_tx": 5,
            "can_rx": 4,
            "led": 2,
            "pwm_motor": 25,
            "adc_sensor": 34,
        },
        "platformio_platform": "espressif32",
        "platformio_board": "esp32dev",
        "arduino_fqbn": "esp32:esp32:esp32",
        "required_tools": ["platformio or arduino-cli", "esptool.py"],
        "notes": "GPIO34-39 are input-only without internal pull-ups. GPIO6-11 connect to SPI flash. GPIO0/2/12/15 are boot-strap pins.",
    },
    "esp32_s3_devkit": {
        "id": "esp32_s3_devkit",
        "name": "ESP32-S3-DevKitC-1 (N8R8)",
        "family": "ESP32-S3",
        "mcu": "Xtensa Dual-Core LX7 + Vector SIMD @ 240 MHz",
        "clock_mhz": 240,
        "logic_v": 3.3,
        "flash_kb": 8192,
        "sram_kb": 512,
        "psram_kb": 8192,
        "frameworks": ["arduino", "esp_idf", "micropython", "zephyr_rtos"],
        "protocols": ["usb_serial", "uart", "i2c", "spi", "ble", "wifi", "mqtt", "http", "websocket", "can"],
        "input_only_pins": [],
        "restricted_flash_pins": [26, 27, 28, 29, 30, 31, 32],
        "boot_strap_pins": [0, 3, 45, 46],
        "default_pins": {
            "i2c_sda": 8,
            "i2c_scl": 9,
            "spi_mosi": 11,
            "spi_miso": 13,
            "spi_sck": 12,
            "spi_cs": 10,
            "uart_tx": 43,
            "uart_rx": 44,
            "can_tx": 4,
            "can_rx": 5,
            "led": 48,
            "pwm_motor": 14,
            "adc_sensor": 1,
        },
        "platformio_platform": "espressif32",
        "platformio_board": "esp32-s3-devkitc-1",
        "arduino_fqbn": "esp32:esp32:esp32s3",
        "required_tools": ["platformio or arduino-cli", "esptool.py"],
        "notes": "Includes AI vector instructions (ESP-NN), native USB-OTG, and 8 MB Octal PSRAM for TinyML vision/voice.",
    },
    "esp8266_nodemcu": {
        "id": "esp8266_nodemcu",
        "name": "ESP8266 NodeMCU v3",
        "family": "ESP8266",
        "mcu": "Tensilica L106 32-bit @ 80/160 MHz",
        "clock_mhz": 80,
        "logic_v": 3.3,
        "flash_kb": 4096,
        "sram_kb": 80,
        "psram_kb": 0,
        "frameworks": ["arduino", "micropython"],
        "protocols": ["usb_serial", "uart", "i2c", "spi", "wifi", "mqtt", "http", "websocket"],
        "input_only_pins": [],
        "restricted_flash_pins": [6, 7, 8, 9, 10, 11],
        "boot_strap_pins": [0, 2, 15],
        "default_pins": {
            "i2c_sda": 4,
            "i2c_scl": 5,
            "spi_mosi": 13,
            "spi_miso": 12,
            "spi_sck": 14,
            "spi_cs": 15,
            "uart_tx": 1,
            "uart_rx": 3,
            "led": 2,
            "pwm_motor": 15,
            "adc_sensor": 17,
        },
        "platformio_platform": "espressif8266",
        "platformio_board": "nodemcuv2",
        "arduino_fqbn": "esp8266:esp8266:nodemcuv2",
        "required_tools": ["platformio or arduino-cli", "esptool.py"],
        "notes": "No hardware BLE or CAN peripheral. Tight heap (~45 KB free after Wi-Fi); avoid dynamic String allocation.",
    },
    "arduino_uno": {
        "id": "arduino_uno",
        "name": "Arduino Uno R3",
        "family": "Arduino AVR",
        "mcu": "ATmega328P 8-bit AVR @ 16 MHz",
        "clock_mhz": 16,
        "logic_v": 5.0,
        "flash_kb": 32,
        "sram_kb": 2,
        "psram_kb": 0,
        "frameworks": ["arduino", "bare_metal_c"],
        "protocols": ["usb_serial", "uart", "i2c", "spi"],
        "input_only_pins": [],
        "restricted_flash_pins": [],
        "boot_strap_pins": [0, 1],
        "default_pins": {
            "i2c_sda": 18,
            "i2c_scl": 19,
            "spi_mosi": 11,
            "spi_miso": 12,
            "spi_sck": 13,
            "spi_cs": 10,
            "uart_tx": 1,
            "uart_rx": 0,
            "led": 13,
            "pwm_motor": 9,
            "adc_sensor": 14,
        },
        "platformio_platform": "atmelavr",
        "platformio_board": "uno",
        "arduino_fqbn": "arduino:avr:uno",
        "required_tools": ["arduino-cli or avr-gcc + avrdude"],
        "notes": "5V I/O logic — use level shifters for 3.3V sensors. 2 KB SRAM cannot host TLS, JSON trees, or TinyML.",
    },
    "arduino_mega2560": {
        "id": "arduino_mega2560",
        "name": "Arduino Mega 2560 R3",
        "family": "Arduino AVR",
        "mcu": "ATmega2560 8-bit AVR @ 16 MHz",
        "clock_mhz": 16,
        "logic_v": 5.0,
        "flash_kb": 256,
        "sram_kb": 8,
        "psram_kb": 0,
        "frameworks": ["arduino", "bare_metal_c"],
        "protocols": ["usb_serial", "uart", "i2c", "spi"],
        "input_only_pins": [],
        "restricted_flash_pins": [],
        "boot_strap_pins": [0, 1],
        "default_pins": {
            "i2c_sda": 20,
            "i2c_scl": 21,
            "spi_mosi": 51,
            "spi_miso": 50,
            "spi_sck": 52,
            "spi_cs": 53,
            "uart_tx": 18,
            "uart_rx": 19,
            "led": 13,
            "pwm_motor": 9,
            "adc_sensor": 54,
        },
        "platformio_platform": "atmelavr",
        "platformio_board": "megaatmega2560",
        "arduino_fqbn": "arduino:avr:mega",
        "required_tools": ["arduino-cli or avr-gcc + avrdude"],
        "notes": "4 hardware UARTs and 54 digital I/O pins at 5V logic for multi-axis CNC, robotics, and sensor arrays.",
    },
    "arduino_nano_33_ble": {
        "id": "arduino_nano_33_ble",
        "name": "Arduino Nano 33 BLE (nRF52840)",
        "family": "Arduino ARM / nRF52",
        "mcu": "ARM Cortex-M4F @ 64 MHz",
        "clock_mhz": 64,
        "logic_v": 3.3,
        "flash_kb": 1024,
        "sram_kb": 256,
        "psram_kb": 0,
        "frameworks": ["arduino", "zephyr_rtos"],
        "protocols": ["usb_serial", "uart", "i2c", "spi", "ble"],
        "input_only_pins": [],
        "restricted_flash_pins": [],
        "boot_strap_pins": [],
        "default_pins": {
            "i2c_sda": 18,
            "i2c_scl": 19,
            "spi_mosi": 11,
            "spi_miso": 12,
            "spi_sck": 13,
            "spi_cs": 10,
            "uart_tx": 1,
            "uart_rx": 0,
            "led": 13,
            "pwm_motor": 9,
            "adc_sensor": 14,
        },
        "platformio_platform": "nordicnrf52",
        "platformio_board": "nano33ble",
        "arduino_fqbn": "arduino:mbed_nano:nano33ble",
        "required_tools": ["arduino-cli or platformio", "arm-none-eabi-gcc"],
        "notes": "3.3V only (NOT 5V tolerant). Built-in BLE 5.0 + Cortex-M4F FPU ideal for wearable TinyML.",
    },
    "stm32f4_blackpill": {
        "id": "stm32f4_blackpill",
        "name": "STM32F411CEU6 BlackPill",
        "family": "STM32",
        "mcu": "ARM Cortex-M4F @ 100 MHz",
        "clock_mhz": 100,
        "logic_v": 3.3,
        "flash_kb": 512,
        "sram_kb": 128,
        "psram_kb": 0,
        "frameworks": ["stm32cube_hal", "arduino", "zephyr_rtos", "bare_metal_c"],
        "protocols": ["usb_serial", "uart", "i2c", "spi"],
        "input_only_pins": [],
        "restricted_flash_pins": [],
        "boot_strap_pins": [],
        "default_pins": {
            "i2c_sda": 7,
            "i2c_scl": 6,
            "spi_mosi": 7,
            "spi_miso": 6,
            "spi_sck": 5,
            "spi_cs": 4,
            "uart_tx": 9,
            "uart_rx": 10,
            "led": 13,
            "pwm_motor": 8,
            "adc_sensor": 0,
        },
        "platformio_platform": "ststm32",
        "platformio_board": "blackpill_f411ce",
        "arduino_fqbn": "STMicroelectronics:stm32:GenF4",
        "required_tools": ["arm-none-eabi-gcc", "platformio", "st-flash or openocd"],
        "notes": "Supports hardware DSP/FPU instructions ideal for CMSIS-NN TinyML and FOC motor loops.",
    },
    "stm32g4_nucleo": {
        "id": "stm32g4_nucleo",
        "name": "STM32G431RB Nucleo-64",
        "family": "STM32",
        "mcu": "ARM Cortex-M4F @ 170 MHz",
        "clock_mhz": 170,
        "logic_v": 3.3,
        "flash_kb": 128,
        "sram_kb": 32,
        "psram_kb": 0,
        "frameworks": ["stm32cube_hal", "arduino", "zephyr_rtos", "bare_metal_c"],
        "protocols": ["usb_serial", "uart", "i2c", "spi", "can"],
        "input_only_pins": [],
        "restricted_flash_pins": [],
        "boot_strap_pins": [],
        "default_pins": {
            "i2c_sda": 9,
            "i2c_scl": 8,
            "spi_mosi": 7,
            "spi_miso": 6,
            "spi_sck": 5,
            "spi_cs": 4,
            "uart_tx": 2,
            "uart_rx": 3,
            "can_tx": 12,
            "can_rx": 11,
            "led": 5,
            "pwm_motor": 8,
            "adc_sensor": 0,
        },
        "platformio_platform": "ststm32",
        "platformio_board": "nucleo_g431rb",
        "arduino_fqbn": "STMicroelectronics:stm32:Nucleo_64",
        "required_tools": ["arm-none-eabi-gcc", "st-flash or openocd"],
        "notes": "Includes FDCAN peripheral and high-resolution timer for power converters & robotics actuators.",
    },
    "rpi_pico": {
        "id": "rpi_pico",
        "name": "Raspberry Pi Pico (RP2040)",
        "family": "Raspberry Pi Pico / RP2040",
        "mcu": "Dual ARM Cortex-M0+ @ 133 MHz + 2x PIO",
        "clock_mhz": 133,
        "logic_v": 3.3,
        "flash_kb": 2048,
        "sram_kb": 264,
        "psram_kb": 0,
        "frameworks": ["pico_sdk", "micropython", "arduino", "zephyr_rtos"],
        "protocols": ["usb_serial", "uart", "i2c", "spi"],
        "input_only_pins": [],
        "restricted_flash_pins": [],
        "boot_strap_pins": [],
        "default_pins": {
            "i2c_sda": 4,
            "i2c_scl": 5,
            "spi_mosi": 19,
            "spi_miso": 16,
            "spi_sck": 18,
            "spi_cs": 17,
            "uart_tx": 0,
            "uart_rx": 1,
            "led": 25,
            "pwm_motor": 15,
            "adc_sensor": 26,
        },
        "platformio_platform": "raspberrypi",
        "platformio_board": "pico",
        "arduino_fqbn": "rp2040:rp2040:rpipico",
        "required_tools": ["arm-none-eabi-gcc", "cmake", "picotool or UF2 drag-and-drop"],
        "notes": "3.3V strictly (no 5V-tolerant pins). 8 PIO state machines enable custom serial protocols.",
    },
    "rp2040_feather": {
        "id": "rp2040_feather",
        "name": "Adafruit Feather RP2040",
        "family": "RP2040",
        "mcu": "Dual ARM Cortex-M0+ @ 133 MHz",
        "clock_mhz": 133,
        "logic_v": 3.3,
        "flash_kb": 8192,
        "sram_kb": 264,
        "psram_kb": 0,
        "frameworks": ["arduino", "micropython", "pico_sdk"],
        "protocols": ["usb_serial", "uart", "i2c", "spi"],
        "input_only_pins": [],
        "restricted_flash_pins": [],
        "boot_strap_pins": [],
        "default_pins": {
            "i2c_sda": 2,
            "i2c_scl": 3,
            "spi_mosi": 19,
            "spi_miso": 20,
            "spi_sck": 18,
            "spi_cs": 17,
            "uart_tx": 0,
            "uart_rx": 1,
            "led": 13,
            "pwm_motor": 9,
            "adc_sensor": 26,
        },
        "platformio_platform": "raspberrypi",
        "platformio_board": "adafruit_feather",
        "arduino_fqbn": "rp2040:rp2040:adafruit_feather",
        "required_tools": ["arm-none-eabi-gcc", "arduino-cli or picotool"],
        "notes": "Includes 8 MB QSPI Flash and STEMMA QT / LiPo charger support.",
    },
}


_EMBEDDED_HAL_SHIM_HPP = r"""#pragma once
#include <cstdint>
#include <cstddef>
#include <cmath>
#include <cstring>
#include <cstdio>

#ifndef __cplusplus
#include <stdbool.h>
#endif

#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define LED_BUILTIN 2
#define A0 14
#define IRAM_ATTR
using byte = uint8_t;
using boolean = bool;
struct String {
    const char* s = "";
    String() = default;
    String(const char* v) : s(v) {}
    const char* c_str() const { return s; }
    int length() const { return 0; }
};
struct StreamClass {
    void begin(unsigned long) {}
    void begin(int, int) {}
    void println(const char* = "") {}
    void println(int) {}
    void println(float) {}
    void print(const char*) {}
    void printf(const char*, ...) {}
    int available() { return 0; }
    int read() { return -1; }
    void beginTransmission(int) {}
    int endTransmission() { return 0; }
    int requestFrom(int, int) { return 0; }
};
inline StreamClass Serial;
inline StreamClass Wire;
inline void pinMode(int, int) {}
inline void digitalWrite(int, int) {}
inline int digitalRead(int) { return 0; }
inline int analogRead(int) { return 0; }
inline void analogWrite(int, int) {}
inline void delay(unsigned long) {}
inline void delayMicroseconds(unsigned int) {}
inline unsigned long millis() { return 0; }
inline unsigned long micros() { return 0; }
"""

_EMBEDDED_C_SHIM_H = r"""#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>

typedef uint32_t TickType_t;
typedef int esp_err_t;
#define ESP_OK 0
#define portTICK_PERIOD_MS 1
#define GPIO_MODE_OUTPUT 1
#define GPIO_MODE_INPUT 0
#define GPIO_OUT 1
#define GPIO_IN 0
#define GPIO_PIN_SET 1
#define GPIO_PIN_RESET 0
typedef struct { uint32_t Pin; uint32_t Mode; } GPIO_InitTypeDef;
typedef int GPIO_TypeDef;
#define GPIOA ((GPIO_TypeDef*)0)
#define GPIOB ((GPIO_TypeDef*)0)
#define GPIOC ((GPIO_TypeDef*)0)
static inline void vTaskDelay(TickType_t x) { (void)x; }
static inline void gpio_reset_pin(int p) { (void)p; }
static inline void gpio_set_direction(int p, int m) { (void)p; (void)m; }
static inline void gpio_set_level(int p, int l) { (void)p; (void)l; }
static inline void ESP_LOGI(const char* t, const char* fmt, ...) { (void)t; (void)fmt; }
static inline void HAL_Init(void) {}
static inline void HAL_Delay(uint32_t ms) { (void)ms; }
static inline void HAL_GPIO_TogglePin(GPIO_TypeDef* g, uint16_t p) { (void)g; (void)p; }
static inline void HAL_GPIO_WritePin(GPIO_TypeDef* g, uint16_t p, int s) { (void)g; (void)p; (void)s; }
static inline void stdio_init_all(void) {}
static inline void gpio_init(unsigned int p) { (void)p; }
static inline void gpio_set_dir(unsigned int p, bool out) { (void)p; (void)out; }
static inline void gpio_put(unsigned int p, bool val) { (void)p; (void)val; }
static inline void sleep_ms(uint32_t ms) { (void)ms; }
static inline void k_msleep(int32_t ms) { (void)ms; }
static inline void printk(const char* fmt, ...) { (void)fmt; }
"""


def _find_tool(candidates: List[str]) -> Optional[str]:
    for c in candidates:
        p = shutil.which(c)
        if p:
            return p
    return None


@functools.lru_cache(maxsize=32)
def _probe_binary_execution(path: Optional[str], version_arg: str = "--version") -> Dict[str, Any]:
    if not path:
        return {"installed": False, "runnable": False, "path": None, "version": None, "error": None}
    try:
        proc = subprocess.run([path, version_arg], capture_output=True, text=True, timeout=5)
        first_line = (proc.stdout or proc.stderr or "").strip().splitlines()[0] if (proc.stdout or proc.stderr) else ""
        if proc.returncode == 0 or first_line:
            return {
                "installed": True,
                "runnable": proc.returncode == 0,
                "path": path,
                "version": first_line[:120] if first_line else None,
                "error": None if proc.returncode == 0 else f"Exited with code {proc.returncode}",
            }
        return {"installed": True, "runnable": False, "path": path, "version": None, "error": f"Exit code {proc.returncode}"}
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "installed": True,
            "runnable": False,
            "path": path,
            "version": None,
            "error": str(exc).splitlines()[0][:200],
        }


def list_real_serial_ports() -> List[Dict[str, str]]:
    ports: List[Dict[str, str]] = []
    seen = set()
    if winreg is not None:
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM")
            i = 0
            while True:
                try:
                    dev_name, com_port, _ = winreg.EnumValue(key, i)
                    p_str = str(com_port)
                    if p_str not in seen:
                        seen.add(p_str)
                        ports.append({"port": p_str, "device": str(dev_name), "source": "windows_registry"})
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except OSError:
            pass
    try:
        import serial.tools.list_ports  # type: ignore

        for p in serial.tools.list_ports.comports():
            if p.device not in seen:
                seen.add(p.device)
                ports.append({"port": p.device, "device": p.description or p.device, "source": "pyserial"})
    except ImportError:
        pass
    return ports


def probe_toolchains() -> Dict[str, Any]:
    tool_specs = [
        ("gcc", ["gcc"], "--version"),
        ("g++", ["g++"], "--version"),
        ("python", ["python", "python3"], "--version"),
        ("arduino_cli", ["arduino-cli"], "version"),
        ("platformio", ["pio", "platformio"], "--version"),
        ("esptool", ["esptool", "esptool.py"], "version"),
        ("idf_py", ["idf.py"], "--version"),
        ("arm_none_eabi_gcc", ["arm-none-eabi-gcc"], "--version"),
        ("avr_gcc", ["avr-gcc"], "--version"),
        ("cmake", ["cmake"], "--version"),
        ("openocd", ["openocd"], "--version"),
        ("picotool", ["picotool"], "version"),
        ("st_flash", ["st-flash"], "--version"),
        ("cppcheck", ["cppcheck"], "--version"),
    ]
    tools: Dict[str, Dict[str, Any]] = {}
    for key, candidates, vflag in tool_specs:
        found = _find_tool(candidates)
        tools[key] = _probe_binary_execution(found, vflag)

    serial_ports = list_real_serial_ports()
    return {
        "tools": tools,
        "serial_ports": serial_ports,
        "physical_device_detected": len(serial_ports) > 0,
        "boards": list(BOARD_DEFINITIONS.values()),
        "supported_frameworks": [
            {"id": "arduino", "label": "Arduino C++ (.ino/.cpp)"},
            {"id": "esp_idf", "label": "ESP-IDF C (FreeRTOS)"},
            {"id": "micropython", "label": "MicroPython (.py)"},
            {"id": "stm32cube_hal", "label": "STM32Cube HAL C"},
            {"id": "pico_sdk", "label": "RP2040 Pico SDK C/C++"},
            {"id": "zephyr_rtos", "label": "Zephyr RTOS C"},
            {"id": "bare_metal_c", "label": "Bare-Metal C"},
        ],
        "install_notes": {
            "platformio": "pip install platformio  (enables full ESP32/STM32/AVR/RP2040 cross-compilation & ELF sizing)",
            "arduino_cli": "winget install ArduinoSA.CLI  (enables Arduino core builds & USB upload)",
            "arm_none_eabi_gcc": "ARM GNU Toolchain (winget install Arm.GnuArmEmbeddedToolchain) for STM32 / RP2040",
            "esptool": "pip install esptool  (enables ESP32/ESP8266 serial bootloader flashing)",
            "pyserial": "pip install pyserial  (enables live USB serial monitor read/write when COM device is attached)",
        },
    }


def scaffold_project_files(
    name: str,
    board_id: str,
    framework: str,
    circuit_doc: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    board = BOARD_DEFINITIONS.get(board_id, BOARD_DEFINITIONS["esp32_devkit"])
    pins = board["default_pins"]
    pin_lines = [
        f"#define PIN_LED {pins['led']}",
        f"#define PIN_I2C_SDA {pins['i2c_sda']}",
        f"#define PIN_I2C_SCL {pins['i2c_scl']}",
        f"#define PIN_SPI_MOSI {pins['spi_mosi']}",
        f"#define PIN_SPI_MISO {pins['spi_miso']}",
        f"#define PIN_SPI_SCK {pins['spi_sck']}",
        f"#define PIN_UART_TX {pins['uart_tx']}",
        f"#define PIN_UART_RX {pins['uart_rx']}",
        f"#define PIN_PWM_MOTOR {pins['pwm_motor']}",
        f"#define PIN_ADC_SENSOR {pins['adc_sensor']}",
    ]
    if "can_tx" in pins and "can_rx" in pins:
        pin_lines.append(f"#define PIN_CAN_TX {pins['can_tx']}")
        pin_lines.append(f"#define PIN_CAN_RX {pins['can_rx']}")
    if circuit_doc and (circuit_doc.get("wires") or []):
        pin_lines.append("// Derived from linked Step 5 schematic nets:")
        for idx, w in enumerate((circuit_doc.get("wires") or [])[:8]):
            net = re.sub(r"[^A-Za-z0-9_]", "_", str(w.get("net_name") or f"NET_{idx}")).upper()
            pin_lines.append(f"// Net {net}: {w.get('from_node')}.{w.get('from_pin')} -> {w.get('to_node')}.{w.get('to_pin')}")

    pins_h = "\n".join(["#pragma once", *pin_lines, ""])

    if framework == "micropython":
        main_py = (
            f'"""BARBARIK AI Firmware: {name} ({board["name"]})"""\n'
            "import time\n"
            "from machine import Pin\n\n"
            f"LED_PIN = {pins['led']}\n"
            "led = Pin(LED_PIN, Pin.OUT)\n\n"
            "def run_loop():\n"
            "    counter = 0\n"
            "    while True:\n"
            "        led.value(counter % 2)\n"
            "        print(f'BARBARIK_TELEMETRY seq={counter} board="
            + board["id"]
            + "')\n"
            "        counter += 1\n"
            "        time.sleep_ms(500)\n\n"
            "if __name__ == '__main__':\n"
            "    run_loop()\n"
        )
        pins_py = (
            f"# Pin definitions for {board['name']}\n"
            + "\n".join(f"{k.upper()} = {v}" for k, v in pins.items())
            + "\n"
        )
        return [
            {"path": "main.py", "language": "python", "content": main_py},
            {"path": "boot.py", "language": "python", "content": "# Hardware boot initialization\nimport gc\ngc.collect()\n"},
            {"path": "board_pins.py", "language": "python", "content": pins_py},
        ]

    pio_fw_map = {
        "arduino": "arduino",
        "esp_idf": "espidf",
        "stm32cube_hal": "stm32cube",
        "pico_sdk": "picosdk",
        "zephyr_rtos": "zephyr",
        "bare_metal_c": "arduino",
    }
    pio_ini = (
        f"; BARBARIK AI PlatformIO Configuration\n"
        f"[env:{board['id']}]\n"
        f"platform = {board['platformio_platform']}\n"
        f"board = {board['platformio_board']}\n"
        f"framework = {pio_fw_map.get(framework, 'arduino')}\n"
        "monitor_speed = 115200\n"
    )

    if framework == "esp_idf":
        main_c = (
            f"// BARBARIK AI ESP-IDF Firmware: {name}\n"
            f"// Target Board: {board['name']} ({board['mcu']})\n"
            '#include "pins.h"\n'
            '#include "freertos/FreeRTOS.h"\n'
            '#include "freertos/task.h"\n'
            '#include "driver/gpio.h"\n'
            '#include "esp_log.h"\n\n'
            'static const char *TAG = "BARBARIK_FW";\n\n'
            "void app_main(void) {\n"
            "    gpio_reset_pin(PIN_LED);\n"
            "    gpio_set_direction(PIN_LED, GPIO_MODE_OUTPUT);\n"
            '    ESP_LOGI(TAG, "ESP-IDF Boot Complete");\n'
            "    int state = 0;\n"
            "    while (1) {\n"
            "        state = !state;\n"
            "        gpio_set_level(PIN_LED, state);\n"
            "        vTaskDelay(500 / portTICK_PERIOD_MS);\n"
            "    }\n"
            "}\n"
        )
        cmake = (
            f"cmake_minimum_required(VERSION 3.16)\n"
            f"include($ENV{{IDF_PATH}}/tools/cmake/project.cmake)\n"
            f"project({re.sub(r'[^A-Za-z0-9_]', '_', name.lower())})\n"
        )
        return [
            {"path": "src/main.c", "language": "c", "content": main_c},
            {"path": "include/pins.h", "language": "c", "content": pins_h},
            {"path": "CMakeLists.txt", "language": "cmake", "content": cmake},
            {"path": "platformio.ini", "language": "ini", "content": pio_ini},
        ]

    if framework == "stm32cube_hal":
        main_c = (
            f"// BARBARIK AI STM32Cube HAL Firmware: {name}\n"
            f"// Target Board: {board['name']} ({board['mcu']})\n"
            '#include "pins.h"\n'
            '#include "stm32f4xx_hal.h"\n\n'
            "int main(void) {\n"
            "    HAL_Init();\n"
            "    while (1) {\n"
            "        HAL_GPIO_TogglePin(GPIOC, (1U << PIN_LED));\n"
            "        HAL_Delay(500);\n"
            "    }\n"
            "}\n"
        )
        return [
            {"path": "Core/Src/main.c", "language": "c", "content": main_c},
            {"path": "Core/Inc/pins.h", "language": "c", "content": pins_h},
            {"path": "platformio.ini", "language": "ini", "content": pio_ini},
        ]

    if framework == "pico_sdk":
        main_c = (
            f"// BARBARIK AI RP2040 Pico SDK Firmware: {name}\n"
            f"// Target Board: {board['name']} ({board['mcu']})\n"
            '#include "pins.h"\n'
            '#include "pico/stdlib.h"\n\n'
            "int main(void) {\n"
            "    stdio_init_all();\n"
            "    gpio_init(PIN_LED);\n"
            "    gpio_set_dir(PIN_LED, GPIO_OUT);\n"
            "    while (1) {\n"
            "        gpio_put(PIN_LED, 1);\n"
            "        sleep_ms(250);\n"
            "        gpio_put(PIN_LED, 0);\n"
            "        sleep_ms(250);\n"
            "    }\n"
            "}\n"
        )
        cmake = (
            "cmake_minimum_required(VERSION 3.13)\n"
            "include(pico_sdk_import.cmake)\n"
            f"project({re.sub(r'[^A-Za-z0-9_]', '_', name.lower())} C CXX ASM)\n"
            "pico_sdk_init()\n"
            "add_executable(firmware src/main.c)\n"
            "target_include_directories(firmware PRIVATE include)\n"
            "target_link_libraries(firmware pico_stdlib)\n"
            "pico_add_extra_outputs(firmware)\n"
        )
        return [
            {"path": "src/main.c", "language": "c", "content": main_c},
            {"path": "include/pins.h", "language": "c", "content": pins_h},
            {"path": "CMakeLists.txt", "language": "cmake", "content": cmake},
        ]

    if framework == "zephyr_rtos":
        main_c = (
            f"// BARBARIK AI Zephyr RTOS Firmware: {name}\n"
            f"// Target Board: {board['name']} ({board['mcu']})\n"
            '#include "pins.h"\n'
            "#include <zephyr/kernel.h>\n\n"
            "int main(void) {\n"
            "    uint32_t seq = 0;\n"
            "    while (1) {\n"
            '        printk("BARBARIK Zephyr tick=%u\\n", seq++);\n'
            "        k_msleep(500);\n"
            "    }\n"
            "    return 0;\n"
            "}\n"
        )
        return [
            {"path": "src/main.c", "language": "c", "content": main_c},
            {"path": "include/pins.h", "language": "c", "content": pins_h},
            {"path": "prj.conf", "language": "ini", "content": "CONFIG_PRINTK=y\nCONFIG_GPIO=y\n"},
            {"path": "platformio.ini", "language": "ini", "content": pio_ini},
        ]

    if framework == "bare_metal_c":
        main_c = (
            f"// BARBARIK AI Bare-Metal C Firmware: {name}\n"
            f"// Target Board: {board['name']} ({board['mcu']})\n"
            '#include "pins.h"\n'
            "#include <stdint.h>\n\n"
            "static volatile uint32_t g_tick_ms = 0;\n\n"
            "int main(void) {\n"
            "    while (1) {\n"
            "        g_tick_ms++;\n"
            "    }\n"
            "    return 0;\n"
            "}\n"
        )
        return [
            {"path": "src/main.c", "language": "c", "content": main_c},
            {"path": "include/pins.h", "language": "c", "content": pins_h},
        ]

    # Default: Arduino C++
    main_cpp = (
        f"// BARBARIK AI Firmware: {name}\n"
        f"// Target Board: {board['name']} ({board['mcu']})\n"
        "#include <Arduino.h>\n"
        '#include "pins.h"\n\n'
        "static unsigned long lastTickMs = 0;\n\n"
        "void setup() {\n"
        "    Serial.begin(115200);\n"
        "    pinMode(PIN_LED, OUTPUT);\n"
        '    Serial.println("BARBARIK Firmware Boot Complete");\n'
        "}\n\n"
        "void loop() {\n"
        "    unsigned long now = millis();\n"
        "    if (now - lastTickMs >= 500) {\n"
        "        lastTickMs = now;\n"
        "        digitalWrite(PIN_LED, (now / 500) % 2);\n"
        "    }\n"
        "}\n"
    )
    return [
        {"path": "src/main.cpp", "language": "cpp", "content": main_cpp},
        {"path": "include/pins.h", "language": "cpp", "content": pins_h},
        {"path": "platformio.ini", "language": "ini", "content": pio_ini},
    ]


def _run_cpp_structural_check(
    files: List[Dict[str, Any]], errors: List[Dict[str, Any]], logs: List[str]
) -> None:
    """Fallback structural syntax checker when native C/C++ compiler cannot be spawned."""
    for f in files:
        fpath = str(f.get("path") or "")
        if not fpath.endswith((".c", ".cpp", ".h", ".hpp", ".ino")):
            continue
        text = str(f.get("content") or "")
        opens = {"{": "}", "(": ")", "[": "]"}
        closes = {v: k for k, v in opens.items()}
        stack: List[Tuple[str, int]] = []
        in_str: Optional[str] = None
        in_block_comment = False
        for lineno, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line
            if in_block_comment:
                end_idx = line.find("*/")
                if end_idx == -1:
                    continue
                line = line[end_idx + 2 :]
                in_block_comment = False
            while "/*" in line:
                start_idx = line.find("/*")
                end_idx = line.find("*/", start_idx + 2)
                if end_idx == -1:
                    line = line[:start_idx]
                    in_block_comment = True
                    break
                line = line[:start_idx] + " " + line[end_idx + 2 :]
            line = line.split("//", 1)[0]
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            for idx, ch in enumerate(line):
                if in_str:
                    if ch == in_str and (idx == 0 or line[idx - 1] != "\\"):
                        in_str = None
                    continue
                if ch in ('"', "'"):
                    in_str = ch
                elif ch in opens:
                    stack.append((ch, lineno))
                elif ch in closes:
                    if not stack or stack[-1][0] != closes[ch]:
                        errors.append({"file": fpath, "line": lineno, "rule": "CPP_SYNTAX_ERROR", "message": f"Unmatched closing '{ch}'."})
                    else:
                        stack.pop()
            if in_str:
                errors.append({"file": fpath, "line": lineno, "rule": "CPP_SYNTAX_ERROR", "message": f"Unterminated string/char literal ({in_str})."})
                in_str = None
            if stripped.endswith("}") and "{" in stripped:
                inner = stripped[stripped.rfind("{") + 1 : stripped.rfind("}")].strip()
                if inner and not inner.endswith((";", "}")):
                    errors.append({"file": fpath, "line": lineno, "rule": "CPP_SYNTAX_ERROR", "message": f"Statement before '}}' appears to be missing ';' ({inner[-30:]})."})
            elif (
                len(stack) > 0
                and not stripped.endswith((";", "{", "}", ":", ",", "\\", "(", ")"))
                and not re.match(r"^(if|else|for|while|switch|case|default|struct|class|enum|namespace|public|private|protected)\b", stripped)
            ):
                # Catch dangling statement lines inside a function body missing a semicolon
                if re.search(r"[A-Za-z0-9_)\]]$", stripped):
                    errors.append({"file": fpath, "line": lineno, "rule": "CPP_SYNTAX_ERROR", "message": f"Possible missing ';' at end of statement: '{stripped[-40:]}'."})
        if in_block_comment:
            errors.append({"file": fpath, "line": len(text.splitlines()), "rule": "CPP_SYNTAX_ERROR", "message": "Unterminated '/*' block comment."})
        for ch, ln in stack:
            errors.append({"file": fpath, "line": ln, "rule": "CPP_SYNTAX_ERROR", "message": f"Unclosed '{ch}' opened on line {ln}."})
        if not any(e["file"] == fpath for e in errors):
            logs.append(f"[OK] Structural C/C++ syntax check passed: {fpath}")


def _try_run_target_cross_compiler(
    board: Dict[str, Any],
    framework: str,
    files: List[Dict[str, Any]],
    tools: Dict[str, Dict[str, Any]],
    logs: List[str],
    errors: List[Dict[str, Any]],
    warnings: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Run real PlatformIO or Arduino CLI when installed and runnable on host."""
    if tools.get("platformio", {}).get("runnable"):
        pio_path = str(tools["platformio"]["path"])
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            for f in files:
                rel = str(f.get("path") or "").lstrip("/\\")
                if not rel:
                    continue
                target_file = tmp_path / rel
                target_file.parent.mkdir(parents=True, exist_ok=True)
                target_file.write_text(str(f.get("content") or ""), encoding="utf-8")
            try:
                proc = subprocess.run([pio_path, "run", "-d", str(tmp_path)], capture_output=True, text=True, timeout=120)
                combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
                logs.extend(combined.splitlines()[-40:])
                if proc.returncode == 0:
                    ram_match = re.search(r"RAM:\s+\[.*?\]\s+[\d.]+%\s+\(used\s+(\d+)\s+bytes", combined)
                    flash_match = re.search(r"Flash:\s+\[.*?\]\s+[\d.]+%\s+\(used\s+(\d+)\s+bytes", combined)
                    return {
                        "compiler_used": f"PlatformIO CLI ({pio_path}) — Real Target MCU ELF Build",
                        "target_binary_produced": True,
                        "measured_ram_bytes": int(ram_match.group(1)) if ram_match else None,
                        "measured_flash_bytes": int(flash_match.group(1)) if flash_match else None,
                    }
                for line in combined.splitlines():
                    if ": error:" in line or "fatal error:" in line:
                        errors.append({"file": "platformio", "line": 0, "rule": "TARGET_COMPILE_ERROR", "message": line})
                return {
                    "compiler_used": f"PlatformIO CLI ({pio_path}) — Target Build Failed",
                    "target_binary_produced": False,
                }
            except (OSError, subprocess.SubprocessError) as exc:
                logs.append(f"[WARN] PlatformIO invocation error: {exc}")

    if framework == "arduino" and tools.get("arduino_cli", {}).get("runnable"):
        acli = str(tools["arduino_cli"]["path"])
        with tempfile.TemporaryDirectory() as tmp:
            sketch_dir = Path(tmp) / "barbarik_sketch"
            sketch_dir.mkdir(parents=True, exist_ok=True)
            for f in files:
                rel = str(f.get("path") or "")
                content = str(f.get("content") or "")
                if rel.endswith((".cpp", ".ino")):
                    (sketch_dir / "barbarik_sketch.ino").write_text(content, encoding="utf-8")
                elif rel.endswith((".h", ".hpp")):
                    (sketch_dir / Path(rel).name).write_text(content, encoding="utf-8")
            try:
                proc = subprocess.run(
                    [acli, "compile", "--fqbn", board["arduino_fqbn"], str(sketch_dir)],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
                logs.extend(combined.splitlines()[-30:])
                if proc.returncode == 0:
                    return {
                        "compiler_used": f"Arduino CLI ({acli}) [{board['arduino_fqbn']}]",
                        "target_binary_produced": True,
                    }
                for line in combined.splitlines():
                    if "error:" in line:
                        errors.append({"file": "arduino_sketch", "line": 0, "rule": "TARGET_COMPILE_ERROR", "message": line})
                return {
                    "compiler_used": f"Arduino CLI ({acli}) — Target Build Failed",
                    "target_binary_produced": False,
                }
            except (OSError, subprocess.SubprocessError) as exc:
                logs.append(f"[WARN] Arduino CLI invocation error: {exc}")

    return None


def validate_and_compile(
    board_id: str,
    framework: str,
    files: List[Dict[str, Any]],
    strict_target_build: bool = False,
) -> Dict[str, Any]:
    board = BOARD_DEFINITIONS.get(board_id, BOARD_DEFINITIONS["esp32_devkit"])
    tools = probe_toolchains()["tools"]
    logs: List[str] = []
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    dependencies: List[str] = []

    has_target_compiler = bool(tools["platformio"]["runnable"] or tools["arduino_cli"]["runnable"])
    if strict_target_build and not has_target_compiler:
        raise ServiceUnavailableError(
            "Target microcontroller cross-compiler (platformio or arduino-cli) is not installed/runnable on this host. "
            "No target .bin/.elf binary was fabricated.",
            code="TOOLCHAIN_UNAVAILABLE",
            details={"board": board["name"], "install_hint": "Install PlatformIO CLI (`pip install platformio`) or Arduino CLI."},
        )

    # 1. Dependency extraction & static analysis across all files
    total_loc = 0
    for f in files:
        fpath = str(f.get("path") or "")
        text = str(f.get("content") or "")
        lines = text.splitlines()
        total_loc += len(lines)

        for inc in re.findall(r'#include\s*[<"]([^>"]+)[>"]', text):
            if inc not in dependencies:
                dependencies.append(inc)
        for imp in re.findall(r'^\s*(?:import|from)\s+([A-Za-z0-9_]+)', text, flags=re.MULTILINE):
            if imp not in dependencies:
                dependencies.append(imp)

        for lineno, line in enumerate(lines, start=1):
            # Unsafe C buffer functions
            if re.search(r'\b(gets|strcpy|sprintf|strcat)\s*\(', line):
                warnings.append({"file": fpath, "line": lineno, "rule": "UNSAFE_C_BUFFER", "message": "Avoid unbounded gets/strcpy/sprintf/strcat; prefer strncpy/snprintf."})
            # Hardcoded credentials
            if re.search(r'(password|wifi_pass|api_key|mqtt_pass|secret)\s*=\s*"[^"]{4,}"', line, re.IGNORECASE):
                warnings.append({"file": fpath, "line": lineno, "rule": "HARDCODED_SECRET", "message": "Avoid hardcoding Wi-Fi/API credentials; store in NVS / provisioning storage."})
            # Check restricted, boot-strap, or input-only pins
            for out_match in re.finditer(r'(?:pinMode|gpio_set_direction)\s*\(\s*(\d+)\s*,\s*(?:OUTPUT|GPIO_MODE_OUTPUT)\s*\)', line):
                pnum = int(out_match.group(1))
                if pnum in board.get("input_only_pins", []):
                    errors.append({"file": fpath, "line": lineno, "rule": "UNSAFE_PIN_OUTPUT", "message": f"GPIO {pnum} is INPUT-ONLY on {board['name']} and cannot drive OUTPUT."})
                if pnum in board.get("restricted_flash_pins", []):
                    errors.append({"file": fpath, "line": lineno, "rule": "FLASH_PIN_CONFLICT", "message": f"GPIO {pnum} is connected to SPI Flash on {board['name']} and will crash MCU if toggled."})
                if pnum in board.get("boot_strap_pins", []):
                    warnings.append({"file": fpath, "line": lineno, "rule": "BOOT_STRAP_PIN", "message": f"GPIO {pnum} is a boot-strapping pin on {board['name']}; external pull-up/down may prevent booting."})
            # Blocking delay alongside ISR
            if "delay(" in line and ("IRAM_ATTR" in text or "ISR(" in text):
                warnings.append({"file": fpath, "line": lineno, "rule": "ISR_BLOCKING_DELAY", "message": "Blocking delay() detected alongside ISR; keep ISRs and timing non-blocking."})
            # Heap fragmentation on low-SRAM MCUs
            if board["sram_kb"] <= 80 and re.search(r'\bString\s+[A-Za-z_]', line):
                warnings.append({"file": fpath, "line": lineno, "rule": "HEAP_FRAGMENTATION_RISK", "message": f"Arduino String heap allocation on {board['sram_kb']} KB SRAM risks heap fragmentation; prefer fixed char[] buffers."})

    # 2. Real syntax / compiler invocation
    compiler_used = "None"
    target_binary_produced = False
    measured_ram_bytes: Optional[int] = None
    measured_flash_bytes: Optional[int] = None

    if framework == "micropython" or any(str(f.get("path", "")).endswith(".py") for f in files):
        compiler_used = "Python 3.x ast.parse + compile() Syntax Check (Host)"
        for f in files:
            fpath = str(f.get("path") or "")
            if not fpath.endswith(".py"):
                continue
            try:
                tree = ast.parse(str(f.get("content") or ""), filename=fpath)
                compile(tree, fpath, "exec")
                logs.append(f"[OK] Python AST & bytecode syntax check passed: {fpath}")
            except SyntaxError as exc:
                errors.append({"file": fpath, "line": exc.lineno or 1, "rule": "PYTHON_SYNTAX_ERROR", "message": f"{exc.msg} (col {exc.offset})"})
                logs.append(f"[ERR] {fpath}:{exc.lineno}: {exc.msg}")

    else:
        # First attempt real target cross-compiler if installed & runnable
        target_res = _try_run_target_cross_compiler(board, framework, files, tools, logs, errors, warnings)
        if target_res is not None:
            compiler_used = target_res["compiler_used"]
            target_binary_produced = bool(target_res["target_binary_produced"])
            measured_ram_bytes = target_res.get("measured_ram_bytes")
            measured_flash_bytes = target_res.get("measured_flash_bytes")
        elif tools["g++"]["runnable"] or tools["gcc"]["runnable"]:
            gpp = tools["g++"]["path"] if tools["g++"]["runnable"] else tools["gcc"]["path"]
            compiler_used = f"Host C/C++ ({gpp}) -fsyntax-only (with BARBARIK HAL shim; NOT target MCU binary link)"
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                inc_dir = tmp_path / "include"
                inc_dir.mkdir(exist_ok=True)
                (inc_dir / "barbarik_hal_shim.hpp").write_text(_EMBEDDED_HAL_SHIM_HPP, encoding="utf-8")
                (inc_dir / "barbarik_c_shim.h").write_text(_EMBEDDED_C_SHIM_H, encoding="utf-8")

                # Stub common embedded headers so #include <Arduino.h> / freertos / zephyr / pico compile cleanly
                for stub_rel in [
                    "Arduino.h",
                    "freertos/FreeRTOS.h",
                    "freertos/task.h",
                    "driver/gpio.h",
                    "esp_log.h",
                    "stm32f4xx_hal.h",
                    "pico/stdlib.h",
                    "zephyr/kernel.h",
                ]:
                    sp = inc_dir / stub_rel
                    sp.parent.mkdir(parents=True, exist_ok=True)
                    sp.write_text('#include "barbarik_c_shim.h"\n', encoding="utf-8")

                c_sources: List[Tuple[Path, str]] = []
                for f in files:
                    rel = str(f.get("path") or "").lstrip("/\\")
                    if not rel:
                        continue
                    target_file = tmp_path / rel
                    target_file.parent.mkdir(parents=True, exist_ok=True)
                    content = str(f.get("content") or "")
                    if rel.endswith((".cpp", ".ino")):
                        injected = '#include "barbarik_hal_shim.hpp"\n' + content
                        target_file.write_text(injected, encoding="utf-8")
                        c_sources.append((target_file, "c++"))
                    elif rel.endswith(".c"):
                        injected = '#include "barbarik_c_shim.h"\n' + content
                        target_file.write_text(injected, encoding="utf-8")
                        c_sources.append((target_file, "c"))
                    else:
                        target_file.write_text(content, encoding="utf-8")

                gpp_failed_to_spawn = False
                for src, lang_flag in c_sources:
                    cmd = [str(gpp), "-fsyntax-only", "-Wall", "-Wextra", "-I", str(inc_dir), "-I", str(tmp_path / "Core" / "Inc"), "-x", lang_flag, str(src)]
                    try:
                        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
                    except (OSError, subprocess.SubprocessError) as exc:
                        gpp_failed_to_spawn = True
                        logs.append(f"[WARN] Could not launch host compiler ({exc}); running built-in structural C/C++ syntax check.")
                        break
                    if proc.returncode == 0:
                        logs.append(f"[OK] {lang_flag} syntax & type check passed: {src.relative_to(tmp_path)}")
                    else:
                        for raw_err in proc.stderr.splitlines():
                            if ": error:" in raw_err or "fatal error:" in raw_err:
                                errors.append({"file": str(src.name), "line": 0, "rule": "CPP_COMPILE_ERROR", "message": raw_err})
                            elif ": warning:" in raw_err:
                                warnings.append({"file": str(src.name), "line": 0, "rule": "CPP_WARNING", "message": raw_err})
                        logs.append(proc.stderr[:2000])
                if gpp_failed_to_spawn:
                    compiler_used = "BARBARIK C/C++ Structural Syntax Analyzer (Host compiler unavailable/blocked in process env)"
                    _run_cpp_structural_check(files, errors, logs)
        else:
            reason = tools["g++"]["error"] or "No external C/C++ toolchain runnable"
            compiler_used = f"BARBARIK C/C++ Structural Syntax Analyzer ({reason})"
            logs.append(f"[INFO] External C/C++ compiler unavailable ({reason}); running structural syntax & static analyzer.")
            _run_cpp_structural_check(files, errors, logs)

    # 3. Memory/flash calculation (measured from ELF if real cross-compiler ran, otherwise source-level estimate)
    base_flash = 218000 if "esp32" in board_id else 24000 if framework == "micropython" else 14200
    est_flash = measured_flash_bytes if measured_flash_bytes is not None else (base_flash + total_loc * 64 + len(dependencies) * 1850)
    base_ram = 32768 if "esp32" in board_id else 18400 if framework == "micropython" else 640
    est_ram = measured_ram_bytes if measured_ram_bytes is not None else (base_ram + total_loc * 16 + len(dependencies) * 256)

    flash_cap_bytes = board["flash_kb"] * 1024
    sram_cap_bytes = board["sram_kb"] * 1024
    if est_ram > sram_cap_bytes:
        errors.append({"file": "memory_budget", "line": 0, "rule": "SRAM_OVERFLOW_ESTIMATE", "message": f"Estimated RAM {est_ram} B exceeds {board['name']} SRAM ({sram_cap_bytes} B)."})
    if est_flash > flash_cap_bytes:
        errors.append({"file": "memory_budget", "line": 0, "rule": "FLASH_OVERFLOW_ESTIMATE", "message": f"Estimated Flash {est_flash} B exceeds {board['name']} Flash ({flash_cap_bytes} B)."})

    status = "failed" if errors else ("passed_with_warnings" if warnings else "passed")
    return {
        "build_status": status,
        "board": board["name"],
        "board_id": board["id"],
        "framework": framework,
        "compiler_used": compiler_used,
        "target_binary_produced": target_binary_produced,
        "toolchain_note": (
            "Full target .bin/.elf linking requires PlatformIO/Arduino CLI/ARM GCC."
            if not target_binary_produced
            else "Target ELF built and sized from real cross-compiler."
        ),
        "dependencies": dependencies,
        "errors": errors,
        "warnings": warnings,
        "memory_usage": {
            "measurement_mode": "measured_elf" if (measured_ram_bytes is not None or target_binary_produced) else "source_level_estimate",
            "estimated_flash_bytes": est_flash,
            "flash_capacity_bytes": flash_cap_bytes,
            "flash_pct": round(est_flash / max(flash_cap_bytes, 1) * 100.0, 1),
            "estimated_ram_bytes": est_ram,
            "ram_capacity_bytes": sram_cap_bytes,
            "ram_pct": round(est_ram / max(sram_cap_bytes, 1) * 100.0, 1),
        },
        "logs": logs,
    }


def diagnose_firmware_local(
    board_id: str,
    framework: str,
    files: List[Dict[str, Any]],
    build_logs: Dict[str, Any],
    serial_logs: str = "",
    compiler_errors: str = "",
) -> Dict[str, Any]:
    """Deterministic embedded firmware diagnostic engine (offline-capable)."""
    board = BOARD_DEFINITIONS.get(board_id, BOARD_DEFINITIONS["esp32_devkit"])
    all_code = "\n".join(str(f.get("content") or "") for f in files)
    findings: List[Dict[str, str]] = []
    debug_steps: List[str] = []

    # 1. Architecture review
    uses_blocking_delay = bool(re.search(r'\b(delay|HAL_Delay|sleep_ms|time\.sleep)\s*\(', all_code))
    uses_nonblocking = bool(re.search(r'\b(millis|micros|vTaskDelay|k_msleep|ticks_ms)\b', all_code))
    has_sleep_mode = bool(re.search(r'\b(esp_deep_sleep|LowPower|deepsleep|__WFI)\b', all_code))

    arch_notes: List[str] = []
    if uses_blocking_delay and not uses_nonblocking:
        arch_notes.append("Loop relies on blocking delay(); replace with millis()/RTOS timer scheduling for responsive comms & sensors.")
        findings.append({"severity": "warning", "category": "architecture", "message": "Blocking delay() detected without non-blocking scheduler."})
    elif uses_nonblocking:
        arch_notes.append("Uses non-blocking timing primitives (millis/RTOS/ticks_ms), good for concurrent peripherals.")
    if not has_sleep_mode:
        arch_notes.append("No low-power sleep calls detected (active polling power profile). Add deep-sleep/WFI if battery-powered.")

    # 2. Compiler error explanations
    combined_err = (compiler_errors or "") + "\n" + "\n".join(e.get("message", "") for e in (build_logs.get("errors") or []))
    err_explanations: List[str] = []
    if "missing ';'" in combined_err or "expected ';'" in combined_err:
        err_explanations.append("Syntax error: A statement is missing its trailing semicolon ';' or has an unclosed brace.")
    if "UNSAFE_PIN_OUTPUT" in str(build_logs.get("errors") or "") or "INPUT-ONLY" in combined_err:
        err_explanations.append(f"Hardware Pin Conflict: An input-only GPIO on {board['name']} ({board['input_only_pins']}) was configured as OUTPUT.")
    if "FLASH_PIN_CONFLICT" in str(build_logs.get("errors") or ""):
        err_explanations.append(f"Critical Flash Pin Conflict: Pins {board['restricted_flash_pins']} are wired to internal SPI flash; using them causes boot loops/panics.")
    if "undefined reference" in combined_err or "No such file or directory" in combined_err:
        err_explanations.append("Linker/Include error: Ensure library dependencies are declared in platformio.ini `lib_deps` or installed via `arduino-cli lib install`.")

    # 3. Serial log crash diagnosis
    serial_insights: List[str] = []
    s_lower = (serial_logs or "").lower()
    if "guru meditation" in s_lower or "core  1 panic" in s_lower or "core 1 panic" in s_lower:
        serial_insights.append("ESP32 CPU Exception (Guru Meditation): Typically caused by null pointer dereference, stack overflow, or missing IRAM_ATTR on ISR.")
        debug_steps.append("Decode backtrace PC addresses using `xtensa-esp32-elf-addr2line -e firmware.elf <PC>`.")
    if "brownout" in s_lower:
        serial_insights.append("Brownout Detector Triggered: Supply rail dipped below threshold (often during Wi-Fi TX surge). Check 3.3V regulator current rating (>=500mA) and bulk decoupling caps.")
        debug_steps.append("Add 100uF + 10uF decoupling capacitors near MCU VCC and test with powered USB hub.")
    if "wdt" in s_lower or "watchdog" in s_lower:
        serial_insights.append("Watchdog Timer Reset: A tight loop blocked CPU longer than WDT timeout without yielding or feeding the watchdog.")
        debug_steps.append("Ensure long loops call `yield()` / `vTaskDelay(1)` and avoid heavy work inside ISRs.")
    if "hardfault" in s_lower:
        serial_insights.append("ARM Cortex-M HardFault: Check unaligned access, stack overflow, or uninitialized peripheral clock before register write.")

    if not debug_steps:
        debug_steps = [
            "Run Compile & Validate to resolve all syntax, include, and unsafe pin errors.",
            "Verify board logic voltage (3.3V vs 5V) and shared ground before powering peripherals.",
            "Capture boot logs at 115200 baud over USB serial and isolate peripherals one bus at a time.",
        ]

    mem = build_logs.get("memory_usage") or {}
    return {
        "board": board["name"],
        "framework": framework,
        "architecture_review": arch_notes,
        "error_explanations": err_explanations or ["No critical compiler errors currently active."],
        "serial_log_analysis": serial_insights or ["No crash signatures detected in provided serial logs."],
        "findings": findings + (build_logs.get("errors") or []) + (build_logs.get("warnings") or []),
        "memory_and_power": {
            "flash_pct": mem.get("flash_pct", 0),
            "ram_pct": mem.get("ram_pct", 0),
            "logic_voltage_v": board["logic_v"],
            "low_power_ready": has_sleep_mode,
            "recommendation": (
                "SRAM usage >75%: reduce static buffers."
                if float(mem.get("ram_pct", 0)) > 75
                else "Memory headroom looks healthy; monitor dynamic heap under Wi-Fi/BLE load."
            ),
        },
        "suggested_debug_steps": debug_steps,
    }


def attempt_hardware_flash(board_id: str, port_name: Optional[str]) -> None:
    board = BOARD_DEFINITIONS.get(board_id, BOARD_DEFINITIONS["esp32_devkit"])
    ports = list_real_serial_ports()
    tools = probe_toolchains()["tools"]
    if not ports or not port_name:
        raise ServiceUnavailableError(
            "No physical microcontroller / USB COM port detected on this host. "
            "Never claiming hardware flashing without an actual connected device.",
            code="NO_HARDWARE_CONNECTED",
            details={"detected_ports": ports, "board": board["name"]},
        )
    if not (
        tools["esptool"]["runnable"]
        or tools["arduino_cli"]["runnable"]
        or tools["platformio"]["runnable"]
        or tools["openocd"]["runnable"]
        or tools["picotool"]["runnable"]
    ):
        raise ServiceUnavailableError(
            f"COM port '{port_name}' found, but no runnable hardware flasher CLI (esptool, arduino-cli, pio, openocd, picotool) is installed.",
            code="FLASHER_UNAVAILABLE",
            details={"required_tools": board["required_tools"]},
        )
    raise ServiceUnavailableError(
        f"Direct automated flash over '{port_name}' requires board-specific bootloader sync confirmation.",
        code="FLASH_TOOL_READY_MANUAL",
    )
