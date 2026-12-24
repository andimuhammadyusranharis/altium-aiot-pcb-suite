"""Generate the sample ESP32-S3 AIoT Sensor Node Altium project files.

Creates:
- `hardware/02_MCU_Sensors.SchDoc` (OLE2 Compound Binary schematic)
- `hardware/ESP32S3_SensorNode.PcbDoc` (OLE2 Compound Binary 55x40mm 2-layer PCB)
- `hardware/ESP32S3_SensorNode.PrjPcb` (Altium PCB Project linking all documents)
"""

from __future__ import annotations

from pathlib import Path

from cli_anything.altium.core import project as project_mod
from cli_anything.altium.tests.ole_builder import pack_altium_blocks, write_ole2_file


HERE = Path(__file__).resolve().parent
HW_DIR = HERE / "hardware"


def build_demo() -> None:
    HW_DIR.mkdir(parents=True, exist_ok=True)

    # 1. OLE2 Schematic: 02_MCU_Sensors.SchDoc (ESP32-S3 + BME280 + I2C pull-ups + 100nF decoupling)
    mcu_records = [
        "|HEADER=Protel for Windows - Schematic Capture Binary File Version 5.0|WEIGHT=28|",
        # idx 0: U1 ESP32-S3-WROOM-1
        "|RECORD=1|LIBREFERENCE=ESP32-S3-WROOM-1|COMPONENTDESCRIPTION=Wi-Fi + BLE AIoT SoC Module|CURRENTPARTID=1|",
        "|RECORD=34|OWNERINDEX=0|NAME=Designator|TEXT=U1|",
        "|RECORD=41|OWNERINDEX=0|NAME=Value|TEXT=ESP32-S3-WROOM-1-N8R2|",
        "|RECORD=41|OWNERINDEX=0|NAME=LCSC|TEXT=C2913202|",
        "|RECORD=2|OWNERINDEX=0|DESIGNATOR=1|NAME=GND|ELECTRICAL=7|",
        "|RECORD=2|OWNERINDEX=0|DESIGNATOR=2|NAME=3V3|ELECTRICAL=7|",
        "|RECORD=2|OWNERINDEX=0|DESIGNATOR=3|NAME=EN|ELECTRICAL=0|",
        "|RECORD=2|OWNERINDEX=0|DESIGNATOR=8|NAME=IO8_SDA|ELECTRICAL=1|",
        "|RECORD=2|OWNERINDEX=0|DESIGNATOR=9|NAME=IO9_SCL|ELECTRICAL=1|",
        "|RECORD=44|OWNERINDEX=0|",
        "|RECORD=45|OWNERINDEX=9|MODELNAME=MODULE_ESP32-S3-WROOM-1|MODELTYPE=PCBLIB|ISCURRENT=T|",
        # idx 11: U3 BME280 Environmental Sensor
        "|RECORD=1|LIBREFERENCE=BME280|COMPONENTDESCRIPTION=Digital Humidity Pressure Temp Sensor|CURRENTPARTID=1|",
        "|RECORD=34|OWNERINDEX=11|NAME=Designator|TEXT=U3|",
        "|RECORD=41|OWNERINDEX=11|NAME=Value|TEXT=BME280|",
        "|RECORD=41|OWNERINDEX=11|NAME=LCSC|TEXT=C92489|",
        "|RECORD=44|OWNERINDEX=11|",
        "|RECORD=45|OWNERINDEX=15|MODELNAME=LGA-8_2.5x2.5mm_P0.65mm|MODELTYPE=PCBLIB|ISCURRENT=T|",
        # idx 17: C3 100nF MCU VDD Decoupling
        "|RECORD=1|LIBREFERENCE=Cap|COMPONENTDESCRIPTION=MCU 3V3 Decoupling Capacitor|CURRENTPARTID=1|",
        "|RECORD=34|OWNERINDEX=17|NAME=Designator|TEXT=C3|",
        "|RECORD=41|OWNERINDEX=17|NAME=Value|TEXT=100nF|",
        "|RECORD=41|OWNERINDEX=17|NAME=LCSC|TEXT=C14663|",
        "|RECORD=44|OWNERINDEX=17|",
        "|RECORD=45|OWNERINDEX=21|MODELNAME=C_0603_1608Metric|MODELTYPE=PCBLIB|ISCURRENT=T|",
        # idx 23: C4 100nF Sensor Decoupling
        "|RECORD=1|LIBREFERENCE=Cap|COMPONENTDESCRIPTION=BME280 VDD Decoupling Capacitor|CURRENTPARTID=1|",
        "|RECORD=34|OWNERINDEX=23|NAME=Designator|TEXT=C4|",
        "|RECORD=41|OWNERINDEX=23|NAME=Value|TEXT=100nF|",
        "|RECORD=41|OWNERINDEX=23|NAME=LCSC|TEXT=C14663|",
        "|RECORD=44|OWNERINDEX=23|",
        "|RECORD=45|OWNERINDEX=27|MODELNAME=C_0603_1608Metric|MODELTYPE=PCBLIB|ISCURRENT=T|",
        # idx 29: R3 4.7k I2C_SDA Pull-Up
        "|RECORD=1|LIBREFERENCE=Res|COMPONENTDESCRIPTION=I2C SDA Pull-Up Resistor|CURRENTPARTID=1|",
        "|RECORD=34|OWNERINDEX=29|NAME=Designator|TEXT=R3|",
        "|RECORD=41|OWNERINDEX=29|NAME=Value|TEXT=4.7k|",
        "|RECORD=41|OWNERINDEX=29|NAME=LCSC|TEXT=C23162|",
        "|RECORD=44|OWNERINDEX=29|",
        "|RECORD=45|OWNERINDEX=33|MODELNAME=R_0603_1608Metric|MODELTYPE=PCBLIB|ISCURRENT=T|",
        # idx 35: R4 4.7k I2C_SCL Pull-Up
        "|RECORD=1|LIBREFERENCE=Res|COMPONENTDESCRIPTION=I2C SCL Pull-Up Resistor|CURRENTPARTID=1|",
        "|RECORD=34|OWNERINDEX=35|NAME=Designator|TEXT=R4|",
        "|RECORD=41|OWNERINDEX=35|NAME=Value|TEXT=4.7k|",
        "|RECORD=41|OWNERINDEX=35|NAME=LCSC|TEXT=C23162|",
        "|RECORD=44|OWNERINDEX=35|",
        "|RECORD=45|OWNERINDEX=39|MODELNAME=R_0603_1608Metric|MODELTYPE=PCBLIB|ISCURRENT=T|",
        # Power rails & Signal nets
        "|RECORD=17|TEXT=GND|STYLE=2|",
        "|RECORD=17|TEXT=+3V3|STYLE=1|",
        "|RECORD=25|TEXT=I2C_SDA|",
        "|RECORD=25|TEXT=I2C_SCL|",
        "|RECORD=25|TEXT=MCU_EN|",
        "|RECORD=27|LOCATIONCOUNT=2|X1=100|Y1=100|X2=300|Y2=100|",
    ]
    write_ole2_file(HW_DIR / "02_MCU_Sensors.SchDoc", {"FileHeader": pack_altium_blocks(mcu_records)})

    # 2. OLE2 PCB Layout: ESP32S3_SensorNode.PcbDoc (55 x 40 mm, 2-layer, >=0603 hand-solderable)
    write_ole2_file(
        HW_DIR / "ESP32S3_SensorNode.PcbDoc",
        {
            "Board6/Data": pack_altium_blocks(
                [
                    "|VX0=0mm|VY0=0mm|VX1=55mm|VY1=40mm|"
                    "V9_STACK_LAYER1_NAME=Top Layer|V9_STACK_LAYER2_NAME=Bottom Layer|"
                ]
            ),
            "Components6/Data": pack_altium_blocks(
                [
                    "|SOURCEDESIGNATOR=J1|PATTERN=USB-C-SMD_TYPE-C-31-M-12|COMMENT=TYPE-C|LAYER=TOP|X=4.5mm|Y=20mm|ROTATION=90|",
                    "|SOURCEDESIGNATOR=R1|PATTERN=R_0603_1608Metric|COMMENT=5.1k|LAYER=TOP|X=11mm|Y=17mm|ROTATION=0|",
                    "|SOURCEDESIGNATOR=R2|PATTERN=R_0603_1608Metric|COMMENT=5.1k|LAYER=TOP|X=11mm|Y=23mm|ROTATION=0|",
                    "|SOURCEDESIGNATOR=U2|PATTERN=SOT-223-3_TabPin2|COMMENT=AMS1117-3.3|LAYER=TOP|X=18mm|Y=20mm|ROTATION=0|",
                    "|SOURCEDESIGNATOR=C1|PATTERN=C_0805_2012Metric|COMMENT=10uF|LAYER=TOP|X=14mm|Y=20mm|ROTATION=90|",
                    "|SOURCEDESIGNATOR=C2|PATTERN=C_0805_2012Metric|COMMENT=22uF|LAYER=TOP|X=23mm|Y=20mm|ROTATION=90|",
                    "|SOURCEDESIGNATOR=U1|PATTERN=MODULE_ESP32-S3-WROOM-1|COMMENT=ESP32-S3|LAYER=TOP|X=36mm|Y=20mm|ROTATION=0|",
                    "|SOURCEDESIGNATOR=C3|PATTERN=C_0603_1608Metric|COMMENT=100nF|LAYER=TOP|X=28mm|Y=26mm|ROTATION=0|",
                    "|SOURCEDESIGNATOR=U3|PATTERN=LGA-8_2.5x2.5mm_P0.65mm|COMMENT=BME280|LAYER=TOP|X=48mm|Y=8mm|ROTATION=0|",
                    "|SOURCEDESIGNATOR=C4|PATTERN=C_0603_1608Metric|COMMENT=100nF|LAYER=TOP|X=45mm|Y=8mm|ROTATION=90|",
                    "|SOURCEDESIGNATOR=R3|PATTERN=R_0603_1608Metric|COMMENT=4.7k|LAYER=TOP|X=45mm|Y=12mm|ROTATION=0|",
                    "|SOURCEDESIGNATOR=R4|PATTERN=R_0603_1608Metric|COMMENT=4.7k|LAYER=TOP|X=48mm|Y=12mm|ROTATION=0|",
                ]
            ),
            "Nets6/Data": pack_altium_blocks(
                [
                    "|NAME=GND|",
                    "|NAME=+5V_VBUS|",
                    "|NAME=+3V3|",
                    "|NAME=USB_CC1|",
                    "|NAME=USB_CC2|",
                    "|NAME=I2C_SDA|",
                    "|NAME=I2C_SCL|",
                    "|NAME=MCU_EN|",
                ]
            ),
            "Rules6/Data": pack_altium_blocks(
                [
                    "|NAME=Clearance_JLCPCB_2L|RULEKIND=Clearance|ENABLED=TRUE|GAP=0.1524mm|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|",
                    "|NAME=Width_Signal|RULEKIND=Width|ENABLED=TRUE|MINLIMIT=0.1524mm|PREFEREDLIMIT=0.254mm|MAXLIMIT=1.0mm|SCOPE1EXPRESSION=All|",
                    "|NAME=Width_Power_Rails|RULEKIND=Width|ENABLED=TRUE|MINLIMIT=0.4mm|PREFEREDLIMIT=0.6mm|MAXLIMIT=1.5mm|SCOPE1EXPRESSION=InNet('+3V3') Or InNet('+5V_VBUS')|",
                ],
                u16_prefix=True,
            ),
        },
    )

    # 3. Project File: ESP32S3_SensorNode.PrjPcb
    proj = project_mod.create_project(
        name="ESP32S3_SensorNode",
        output_dir="Project Outputs for ESP32S3_SensorNode",
        documents=[
            "01_Power_USB.SchDoc",
            "02_MCU_Sensors.SchDoc",
            "ESP32S3_SensorNode.PcbDoc",
            "JLCPCB_Release.OutJob",
        ],
        parameters={
            "ProjectTitle": "ESP32-S3 AIoT Environmental Sensor Node",
            "Author": "Andi Muh. Yusran H",
            "Revision": "v1.0",
            "TargetFab": "JLCPCB 2-Layer Standard",
        },
    )
    project_mod.save_project(proj, HW_DIR / "ESP32S3_SensorNode.PrjPcb")


if __name__ == "__main__":
    build_demo()
    print(f"Demo project created in: {HW_DIR}")
