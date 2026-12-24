---
name: pcb-01-concept-arch
description: >-
  Phase 1 Embedded/AIoT PCB Architecture Skill. Use when defining board requirements,
  power tree budget (Buck/LDO), logic voltage levels, and ESP32/STM32 MCU pin-mux
  constraints before schematic capture in Altium Designer.
---

# Phase 1: Concept, Power Budget & MCU Pin Architecture

1. Define board mechanical envelope (target `<= 100 x 100 mm` prototype envelope).
2. Establish power tree & thermal margin (`Vin -> Protection -> Buck/LDO -> 3.3V Rail`).
3. Verify MCU pin assignments (avoid prohibited ESP32 strapping/SPI-flash pins and reserve SWD/UART debug headers).
4. Gate 1 criteria: All ambiguous hardware constraints resolved and documented in `spec_prompt.md`.
