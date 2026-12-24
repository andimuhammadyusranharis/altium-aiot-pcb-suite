# Case Study Specification: ESP32-S3 AIoT Environmental Sensor Node

- **MCU:** ESP32-S3-WROOM-1 (Wi-Fi + BLE, Native USB D+/D-)
- **Power Input:** USB Type-C 5V (with 5.1k CC1/CC2 pull-downs, polyfuse, TVS ESD, and 3.3V 1A LDO/Buck)
- **On-board Sensors:** BME280 (I2C environmental sensor) + INA219 (I2C power monitor)
- **Constraints:** 2-Layer PCB, `<= 60 x 45 mm`, passive footprints `>= 0603` (hand-assemblable), JLCPCB LCSC part numbers included.
