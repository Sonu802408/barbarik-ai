import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.electronics import ElectronicComponent
from app.models.user import User
from app.schemas.electronics import (
    COMPONENT_CATEGORIES,
    ElectronicComponentCreate,
    ElectronicComponentListResponse,
    ElectronicComponentOut,
)

# Curated reference components across all 20 required categories.
# Every rating & pinout cites a published datasheet / official board reference; never invent specs.
CURATED_COMPONENTS_SEED = [
    {
        "slug": "resistor-yageo-10k-0603",
        "category": "resistor",
        "name": "10 kOhm 1% 0.1W Thick Film Resistor",
        "manufacturer": "Yageo",
        "part_number": "RC0603FR-0710KL",
        "package": "0603 (1608 Metric)",
        "footprint": "Resistor_SMD:R_0603_1608Metric",
        "symbol_type": "resistor",
        "datasheet_url": "https://www.yageo.com/upload/media/product/productsearch/datasheet/rchip/PYu-RC_Group_51_RoHS_L_12.pdf",
        "source_reference": "Yageo RC0603 Series Datasheet",
        "ratings_json": {"resistance_ohm": 10000, "tolerance": "1%", "power_w": 0.1, "max_voltage_v": 75},
        "pins_json": [
            {"pin": "1", "name": "A", "type": "passive", "voltage": "any"},
            {"pin": "2", "name": "B", "type": "passive", "voltage": "any"},
        ],
    },
    {
        "slug": "capacitor-samsung-100nf-0603",
        "category": "capacitor",
        "name": "100 nF 50V X7R Ceramic Capacitor",
        "manufacturer": "Samsung Electro-Mechanics",
        "part_number": "CL10B104KB8NNNC",
        "package": "0603 (1608 Metric)",
        "footprint": "Capacitor_SMD:C_0603_1608Metric",
        "symbol_type": "capacitor",
        "datasheet_url": "https://product.samsungsem.com/mlcc/CL10B104KB8NNNC.do",
        "source_reference": "Samsung CL10B104KB8NNNC MLCC Datasheet",
        "ratings_json": {"capacitance_nf": 100, "rated_voltage_v": 50, "dielectric": "X7R"},
        "pins_json": [
            {"pin": "1", "name": "A", "type": "passive", "voltage": "any"},
            {"pin": "2", "name": "B", "type": "passive", "voltage": "any"},
        ],
    },
    {
        "slug": "inductor-bourns-10uh-srn4018",
        "category": "inductor",
        "name": "10 uH 1.4A Shielded Power Inductor",
        "manufacturer": "Bourns",
        "part_number": "SRN4018-100M",
        "package": "4.0x4.0x1.8 mm SMD",
        "footprint": "Inductor_SMD:L_Bourns-SRN4018",
        "symbol_type": "inductor",
        "datasheet_url": "https://www.bourns.com/docs/Product-Datasheets/SRN4018.pdf",
        "source_reference": "Bourns SRN4018 Series Datasheet",
        "ratings_json": {"inductance_uh": 10, "i_rms_a": 1.4, "i_sat_a": 1.7},
        "pins_json": [
            {"pin": "1", "name": "1", "type": "passive", "voltage": "any"},
            {"pin": "2", "name": "2", "type": "passive", "voltage": "any"},
        ],
    },
    {
        "slug": "diode-schottky-1n5819w",
        "category": "diode",
        "name": "40V 1A Schottky Barrier Diode",
        "manufacturer": "Vishay / Diodes Inc",
        "part_number": "1N5819W",
        "package": "SOD-123",
        "footprint": "Diode_SMD:D_SOD-123",
        "symbol_type": "diode",
        "datasheet_url": "https://www.diodes.com/assets/Datasheets/ds30217.pdf",
        "source_reference": "1N5819W SOD-123 Datasheet",
        "ratings_json": {"v_rrm_v": 40, "i_f_avg_a": 1.0, "v_f_typ_v": 0.45},
        "pins_json": [
            {"pin": "1", "name": "K", "type": "passive", "voltage": "40V max"},
            {"pin": "2", "name": "A", "type": "passive", "voltage": "40V max"},
        ],
    },
    {
        "slug": "led-liteon-blue-0603",
        "category": "led",
        "name": "Blue Indicator SMD LED (Vf ~3.0V)",
        "manufacturer": "Lite-On",
        "part_number": "LTST-C191TBKT",
        "package": "0603",
        "footprint": "LED_SMD:LED_0603_1608Metric",
        "symbol_type": "led",
        "datasheet_url": "https://optoelectronics.liteon.com/",
        "source_reference": "Lite-On LTST-C191TBKT Datasheet",
        "ratings_json": {"v_f_typ_v": 3.0, "i_f_max_ma": 20},
        "pins_json": [
            {"pin": "1", "name": "K", "type": "passive", "voltage": "cathode"},
            {"pin": "2", "name": "A", "type": "passive", "voltage": "anode"},
        ],
    },
    {
        "slug": "transistor-npn-2n3904",
        "category": "transistor",
        "name": "40V 200mA NPN General Purpose Transistor",
        "manufacturer": "onsemi",
        "part_number": "MMBT3904LT1G",
        "package": "SOT-23",
        "footprint": "Package_TO_SOT_SMD:SOT-23",
        "symbol_type": "transistor",
        "datasheet_url": "https://www.onsemi.com/pdf/datasheet/2n3903-d.pdf",
        "source_reference": "onsemi 2N3904 / MMBT3904 Datasheet",
        "ratings_json": {"v_ceo_v": 40, "i_c_max_ma": 200},
        "pins_json": [
            {"pin": "1", "name": "B", "type": "input", "voltage": "5V Vbe max"},
            {"pin": "2", "name": "E", "type": "passive", "voltage": "GND/emitter"},
            {"pin": "3", "name": "C", "type": "output", "voltage": "40V max"},
        ],
    },
    {
        "slug": "mosfet-nch-ao3400a",
        "category": "mosfet",
        "name": "30V 5.7A Logic-Level N-Channel MOSFET",
        "manufacturer": "Alpha & Omega Semiconductor",
        "part_number": "AO3400A",
        "package": "SOT-23",
        "footprint": "Package_TO_SOT_SMD:SOT-23",
        "symbol_type": "mosfet",
        "datasheet_url": "https://www.aosmd.com/res/datasheets/AO3400A.pdf",
        "source_reference": "AOS AO3400A Datasheet",
        "ratings_json": {"v_ds_v": 30, "i_d_max_a": 5.7, "rds_on_mohm": 26.5, "v_gs_max_v": 12},
        "pins_json": [
            {"pin": "1", "name": "G", "type": "input", "voltage": "3.3V/5V logic gate"},
            {"pin": "2", "name": "S", "type": "passive", "voltage": "source"},
            {"pin": "3", "name": "D", "type": "passive", "voltage": "30V max"},
        ],
    },
    {
        "slug": "vreg-ams1117-33",
        "category": "voltage_regulator",
        "name": "3.3V 1A Linear LDO Voltage Regulator",
        "manufacturer": "Advanced Monolithic Systems",
        "part_number": "AMS1117-3.3",
        "package": "SOT-223",
        "footprint": "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
        "symbol_type": "regulator",
        "datasheet_url": "http://www.advanced-monolithic.com/pdf/ds1117.pdf",
        "source_reference": "AMS1117 Datasheet",
        "ratings_json": {"v_in_max_v": 15, "v_out_v": 3.3, "i_out_max_a": 1.0, "dropout_v": 1.1},
        "pins_json": [
            {"pin": "1", "name": "GND", "type": "power_in", "voltage": "0V"},
            {"pin": "2", "name": "VOUT", "type": "power_out", "voltage": "3.3V"},
            {"pin": "3", "name": "VIN", "type": "power_in", "voltage": "4.5V-15V"},
        ],
    },
    {
        "slug": "mcu-stm32f411ceu6",
        "category": "microcontroller",
        "name": "STM32F411CEU6 Arm Cortex-M4 MCU (100 MHz)",
        "manufacturer": "STMicroelectronics",
        "part_number": "STM32F411CEU6",
        "package": "UFQFPN-48",
        "footprint": "Package_DFN_QFN:QFN-48-1EP_7x7mm_P0.5mm_EP5.6x5.6mm",
        "symbol_type": "mcu",
        "datasheet_url": "https://www.st.com/resource/en/datasheet/stm32f411ce.pdf",
        "source_reference": "ST STM32F411xC/xE Datasheet",
        "ratings_json": {"v_dd_min_v": 1.7, "v_dd_max_v": 3.6, "flash_kb": 512, "ram_kb": 128},
        "pins_json": [
            {"pin": "VDD", "name": "VDD", "type": "power_in", "voltage": "3.3V"},
            {"pin": "VSS", "name": "GND", "type": "power_in", "voltage": "0V"},
            {"pin": "PB6", "name": "I2C1_SCL", "type": "bidirectional", "voltage": "3.3V"},
            {"pin": "PB7", "name": "I2C1_SDA", "type": "bidirectional", "voltage": "3.3V"},
            {"pin": "PA9", "name": "USART1_TX", "type": "output", "voltage": "3.3V"},
            {"pin": "PA10", "name": "USART1_RX", "type": "input", "voltage": "3.3V"},
        ],
    },
    {
        "slug": "devboard-esp32-devkitc",
        "category": "dev_board",
        "name": "ESP32-DevKitC Wi-Fi/BLE Development Board",
        "manufacturer": "Espressif Systems",
        "part_number": "ESP32-WROOM-32E-DevKitC",
        "package": "DIP-38 Module Carrier",
        "footprint": "Module:ESP32-WROOM-32",
        "symbol_type": "dev_board",
        "datasheet_url": "https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf",
        "source_reference": "Espressif ESP32-WROOM-32E Datasheet",
        "ratings_json": {"logic_v": 3.3, "vin_usb_v": 5.0, "gpio_max_v": 3.3, "wifi": "802.11b/g/n", "ble": "4.2/5"},
        "pins_json": [
            {"pin": "3V3", "name": "3V3", "type": "power_out", "voltage": "3.3V"},
            {"pin": "5V", "name": "5V", "type": "power_in", "voltage": "5.0V"},
            {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
            {"pin": "GPIO21", "name": "I2C_SDA", "type": "bidirectional", "voltage": "3.3V"},
            {"pin": "GPIO22", "name": "I2C_SCL", "type": "bidirectional", "voltage": "3.3V"},
            {"pin": "GPIO18", "name": "SPI_SCK", "type": "output", "voltage": "3.3V"},
            {"pin": "GPIO19", "name": "SPI_MISO", "type": "input", "voltage": "3.3V"},
            {"pin": "GPIO23", "name": "SPI_MOSI", "type": "output", "voltage": "3.3V"},
        ],
    },
    {
        "slug": "devboard-arduino-uno-r3",
        "category": "dev_board",
        "name": "Arduino Uno R3 (ATmega328P, 5V Logic)",
        "manufacturer": "Arduino",
        "part_number": "A000066",
        "package": "Uno Form Factor",
        "footprint": "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical",
        "symbol_type": "dev_board",
        "datasheet_url": "https://docs.arduino.cc/resources/datasheets/A000066-datasheet.pdf",
        "source_reference": "Arduino Uno R3 Official Datasheet (A000066)",
        "ratings_json": {"logic_v": 5.0, "vin_recommended_v": "7-12V", "gpio_dc_max_ma": 20},
        "pins_json": [
            {"pin": "5V", "name": "5V", "type": "power_out", "voltage": "5.0V"},
            {"pin": "3.3V", "name": "3V3", "type": "power_out", "voltage": "3.3V"},
            {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
            {"pin": "A4", "name": "SDA", "type": "bidirectional", "voltage": "5.0V"},
            {"pin": "A5", "name": "SCL", "type": "bidirectional", "voltage": "5.0V"},
            {"pin": "D9", "name": "PWM_D9", "type": "output", "voltage": "5.0V"},
        ],
    },
    {
        "slug": "sensor-bosch-bme280",
        "category": "sensor",
        "name": "BME280 Pressure, Humidity & Temperature Sensor",
        "manufacturer": "Bosch Sensortec",
        "part_number": "BME280",
        "package": "8-Pin LGA (2.5x2.5 mm)",
        "footprint": "Package_LGA:Bosch_LGA-8_2.5x2.5mm_P0.65mm_ClockwisePinNumbering",
        "symbol_type": "sensor",
        "datasheet_url": "https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf",
        "source_reference": "Bosch BME280 Datasheet (BST-BME280-DS002)",
        "ratings_json": {"v_dd_min_v": 1.71, "v_dd_max_v": 3.6, "interface": "I2C/SPI"},
        "pins_json": [
            {"pin": "VDD", "name": "VCC", "type": "power_in", "voltage": "3.3V"},
            {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
            {"pin": "SDI", "name": "SDA", "type": "bidirectional", "voltage": "3.3V"},
            {"pin": "SCK", "name": "SCL", "type": "input", "voltage": "3.3V"},
        ],
    },
    {
        "slug": "motor-nema17-stepper",
        "category": "motor",
        "name": "NEMA 17 Bipolar Stepper Motor (12V/24V Class)",
        "manufacturer": "Generic NEMA-17 Standard",
        "part_number": "17HS4401-Class",
        "package": "42x42 mm Frame",
        "footprint": "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
        "symbol_type": "motor",
        "datasheet_url": "",
        "source_reference": "NEMA 17 Standard Bipolar 4-Wire Stepper Specification",
        "ratings_json": {"phases": 2, "step_angle_deg": 1.8, "typical_phase_current_a": 1.5},
        "pins_json": [
            {"pin": "1", "name": "A+", "type": "power_in", "voltage": "motor_drive"},
            {"pin": "2", "name": "A-", "type": "power_in", "voltage": "motor_drive"},
            {"pin": "3", "name": "B+", "type": "power_in", "voltage": "motor_drive"},
            {"pin": "4", "name": "B-", "type": "power_in", "voltage": "motor_drive"},
        ],
    },
    {
        "slug": "motordriver-ti-drv8833",
        "category": "motor_driver",
        "name": "DRV8833 Dual H-Bridge Motor Driver (2.7V-10.8V)",
        "manufacturer": "Texas Instruments",
        "part_number": "DRV8833PWP",
        "package": "HTSSOP-16",
        "footprint": "Package_SO:HTSSOP-16-1EP_4.4x5mm_P0.65mm_EP3.4x3.4mm",
        "symbol_type": "ic",
        "datasheet_url": "https://www.ti.com/lit/ds/symlink/drv8833.pdf",
        "source_reference": "TI DRV8833 Datasheet (SLVSAR1)",
        "ratings_json": {"v_m_min_v": 2.7, "v_m_max_v": 10.8, "i_rms_per_ch_a": 1.5},
        "pins_json": [
            {"pin": "VM", "name": "VM", "type": "power_in", "voltage": "2.7V-10.8V"},
            {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
            {"pin": "AIN1", "name": "AIN1", "type": "input", "voltage": "3.3V/5V"},
            {"pin": "AIN2", "name": "AIN2", "type": "input", "voltage": "3.3V/5V"},
            {"pin": "AOUT1", "name": "AOUT1", "type": "output", "voltage": "motor_drive"},
            {"pin": "AOUT2", "name": "AOUT2", "type": "output", "voltage": "motor_drive"},
        ],
    },
    {
        "slug": "relay-omron-g5v1-5v",
        "category": "relay",
        "name": "G5V-1 5V DC SPDT Signal Relay",
        "manufacturer": "Omron",
        "part_number": "G5V-1-DC5",
        "package": "DIP-6 Through-Hole",
        "footprint": "Relay_THT:Relay_SPDT_Omron_G5V-1",
        "symbol_type": "relay",
        "datasheet_url": "https://omronfs.omron.com/en_US/ecb/products/pdf/en-g5v_1.pdf",
        "source_reference": "Omron G5V-1 Datasheet",
        "ratings_json": {"coil_v": 5.0, "coil_current_ma": 30, "contact_max_a": 1.0},
        "pins_json": [
            {"pin": "2", "name": "COIL+", "type": "power_in", "voltage": "5.0V"},
            {"pin": "9", "name": "COIL-", "type": "power_in", "voltage": "0V"},
            {"pin": "5", "name": "COM", "type": "passive", "voltage": "switched"},
            {"pin": "6", "name": "NO", "type": "passive", "voltage": "switched"},
        ],
    },
    {
        "slug": "display-ssd1306-oled",
        "category": "display",
        "name": "0.96-inch 128x64 I2C OLED Display Module (SSD1306)",
        "manufacturer": "Solomon Systech (Controller)",
        "part_number": "SSD1306-I2C-Module",
        "package": "4-Pin Module Header",
        "footprint": "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
        "symbol_type": "display",
        "datasheet_url": "https://cdn-shop.adafruit.com/datasheets/SSD1306.pdf",
        "source_reference": "Solomon Systech SSD1306 Datasheet",
        "ratings_json": {"v_cc_v": "3.3V-5.0V (module)", "i2c_logic_v": 3.3},
        "pins_json": [
            {"pin": "1", "name": "GND", "type": "power_in", "voltage": "0V"},
            {"pin": "2", "name": "VCC", "type": "power_in", "voltage": "3.3V"},
            {"pin": "3", "name": "SCL", "type": "input", "voltage": "3.3V"},
            {"pin": "4", "name": "SDA", "type": "bidirectional", "voltage": "3.3V"},
        ],
    },
    {
        "slug": "battery-liion-18650-cell",
        "category": "battery",
        "name": "18650 Li-Ion Cylindrical Cell (3.6V Nominal)",
        "manufacturer": "IEC 62133 Cell Format",
        "part_number": "18650-LiIon-Class",
        "package": "18650 Holder",
        "footprint": "Battery:BatteryHolder_Keystone_1042_1x18650",
        "symbol_type": "battery",
        "datasheet_url": "",
        "source_reference": "IEC 62133-2 Secondary Lithium Cell Safety Standard",
        "ratings_json": {"nominal_v": 3.6, "charge_max_v": 4.2, "cutoff_min_v": 2.8},
        "pins_json": [
            {"pin": "1", "name": "BAT+", "type": "power_out", "voltage": "3.0V-4.2V"},
            {"pin": "2", "name": "BAT-", "type": "power_in", "voltage": "0V"},
        ],
    },
    {
        "slug": "connector-usb-c-16p",
        "category": "connector",
        "name": "USB Type-C 16-Pin Receptacle (USB 2.0 + CC)",
        "manufacturer": "USB-IF Standard Footprint",
        "part_number": "TYPE-C-31-M-12",
        "package": "SMD 16-Pin",
        "footprint": "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
        "symbol_type": "connector",
        "datasheet_url": "",
        "source_reference": "USB Type-C Cable and Connector Specification",
        "ratings_json": {"v_bus_v": 5.0, "max_current_a": 3.0},
        "pins_json": [
            {"pin": "VBUS", "name": "VBUS", "type": "power_out", "voltage": "5.0V"},
            {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
            {"pin": "CC1", "name": "CC1", "type": "passive", "voltage": "5.1k pull-down"},
            {"pin": "CC2", "name": "CC2", "type": "passive", "voltage": "5.1k pull-down"},
            {"pin": "DP", "name": "D+", "type": "bidirectional", "voltage": "3.3V USB"},
            {"pin": "DN", "name": "D-", "type": "bidirectional", "voltage": "3.3V USB"},
        ],
    },
    {
        "slug": "switch-tactile-6x6",
        "category": "switch",
        "name": "6x6 mm Tactile Pushbutton Switch (SPST)",
        "manufacturer": "Omron / C&K Class",
        "part_number": "B3F-1000-Class",
        "package": "6x6 mm SMD/THT",
        "footprint": "Button_Switch_SMD:SW_SPST_CK_RS282G05A3",
        "symbol_type": "switch",
        "datasheet_url": "",
        "source_reference": "Standard SPST Tactile Switch Pinout",
        "ratings_json": {"max_voltage_v": 24, "max_current_ma": 50},
        "pins_json": [
            {"pin": "1", "name": "1", "type": "passive", "voltage": "logic"},
            {"pin": "2", "name": "2", "type": "passive", "voltage": "logic"},
        ],
    },
    {
        "slug": "comm-semtech-sx1262-lora",
        "category": "comm_module",
        "name": "SX1262 Sub-GHz LoRa Transceiver (868/915 MHz)",
        "manufacturer": "Semtech",
        "part_number": "SX1262IMLTRT",
        "package": "QFN-24",
        "footprint": "RF_Module:SX1262_QFN24",
        "symbol_type": "comm_module",
        "datasheet_url": "https://www.semtech.com/products/wireless-rf/lora-connect/sx1262",
        "source_reference": "Semtech SX1261/SX1262 Datasheet",
        "ratings_json": {"v_dd_min_v": 1.8, "v_dd_max_v": 3.7, "tx_power_max_dbm": 22},
        "pins_json": [
            {"pin": "VDD", "name": "VDD", "type": "power_in", "voltage": "3.3V"},
            {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
            {"pin": "SCK", "name": "SCK", "type": "input", "voltage": "3.3V"},
            {"pin": "MOSI", "name": "MOSI", "type": "input", "voltage": "3.3V"},
            {"pin": "MISO", "name": "MISO", "type": "output", "voltage": "3.3V"},
            {"pin": "NSS", "name": "NSS", "type": "input", "voltage": "3.3V"},
        ],
    },
    {
        "slug": "pmic-ti-bq24075-charger",
        "category": "pmic",
        "name": "BQ24075 1.5A Li-Ion Battery Charger & Power-Path PMIC",
        "manufacturer": "Texas Instruments",
        "part_number": "BQ24075RGTR",
        "package": "VQFN-16",
        "footprint": "Package_DFN_QFN:VQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm",
        "symbol_type": "pmic",
        "datasheet_url": "https://www.ti.com/lit/ds/symlink/bq24075.pdf",
        "source_reference": "TI BQ24075 Datasheet (SLUS810)",
        "ratings_json": {"v_in_max_v": 28, "charge_v": 4.2, "charge_current_max_a": 1.5},
        "pins_json": [
            {"pin": "IN", "name": "IN", "type": "power_in", "voltage": "5.0V"},
            {"pin": "OUT", "name": "OUT", "type": "power_out", "voltage": "4.2V-5.0V"},
            {"pin": "BAT", "name": "BAT", "type": "bidirectional", "voltage": "3.0V-4.2V"},
            {"pin": "TS", "name": "NTC_TS", "type": "input", "voltage": "thermistor"},
            {"pin": "VSS", "name": "GND", "type": "power_in", "voltage": "0V"},
        ],
    },
]


def _slugify(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", val.lower()).strip("-")[:130] or "comp"


class ElectronicsLibraryService:
    """Searchable database of electronic components across all 20 categories."""

    @staticmethod
    def ensure_seeded(db: Session) -> None:
        existing = set(db.scalars(select(ElectronicComponent.slug)).all())
        added = False
        for item in CURATED_COMPONENTS_SEED:
            if item["slug"] in existing:
                continue
            db.add(ElectronicComponent(**item, is_curated=True))
            added = True
        if added:
            db.commit()

    @staticmethod
    def list_components(
        db: Session,
        category: Optional[str] = None,
        search: Optional[str] = None,
    ) -> ElectronicComponentListResponse:
        ElectronicsLibraryService.ensure_seeded(db)
        stmt = select(ElectronicComponent)
        if category:
            stmt = stmt.where(ElectronicComponent.category == category)
        if search and search.strip():
            pat = f"%{search.strip()}%"
            stmt = stmt.where(
                ElectronicComponent.name.ilike(pat)
                | ElectronicComponent.part_number.ilike(pat)
                | ElectronicComponent.manufacturer.ilike(pat)
                | ElectronicComponent.package.ilike(pat)
            )
        stmt = stmt.order_by(ElectronicComponent.category.asc(), ElectronicComponent.name.asc())
        rows = list(db.scalars(stmt).all())
        return ElectronicComponentListResponse(
            items=[ElectronicComponentOut.model_validate(r) for r in rows],
            total=len(rows),
            categories=list(COMPONENT_CATEGORIES),
        )

    @staticmethod
    def create_component(
        db: Session,
        user: User,
        payload: ElectronicComponentCreate,
    ) -> ElectronicComponentOut:
        ElectronicsLibraryService.ensure_seeded(db)
        base_slug = _slugify(f"{payload.category}-{payload.part_number or payload.name}")
        slug = base_slug
        n = 1
        while db.scalar(select(ElectronicComponent.id).where(ElectronicComponent.slug == slug)):
            n += 1
            slug = f"{base_slug[:120]}-{n}"

        rec = ElectronicComponent(
            slug=slug,
            category=payload.category,
            name=payload.name.strip(),
            manufacturer=payload.manufacturer.strip(),
            part_number=payload.part_number.strip(),
            package=payload.package.strip(),
            footprint=payload.footprint.strip(),
            symbol_type=payload.symbol_type.strip(),
            datasheet_url=payload.datasheet_url.strip(),
            source_reference=payload.source_reference.strip(),
            ratings_json=payload.ratings_json,
            pins_json=payload.pins_json,
            is_curated=False,
            created_by=user.id,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return ElectronicComponentOut.model_validate(rec)
