# Orienteering Start Clock synchronized to DCF77

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Equity in sport is really a key point during a competition. In orienteering
competition, equity is not guaranteed. Start time is different for every
category and for every racer in the category. The race start for a competitor
is managed through a start clock, which has no synchronization with the race
finish clock, managed by a punching system. As we all know, two clocks which
are not synchronized will deviate from each other and will introduce
uncertainty on the effective race time. This project tries to correct this
problem by keeping the start clock on the absolute time delivered by the
DCF77 signal.

More theoretical details on the project
[Wiki](https://github.com/Jolatomme/CO_Startclock/wiki)

## Features

- Synchronizes to the DCF77 time signal (Mainflingen longwave transmitter,
  77.5 kHz), with the RTC resynchronized at every valid minute frame
- Falls back to the internal RTC (32 768 kHz LSE crystal) when the DCF77
  signal is unavailable; the colon blinks to report the signal loss
- Manual setting and race offset on the five shield buttons: H± and M±
  shift the displayed time by one hour or minute — kept as an offset from
  the official time while DCF77 is received, so runners can be called at
  the gate a few minutes before their official start — and RST-sec
  zeroes the seconds; holding a button repeats its step
- Time display HH:MM:SS on two cascaded 4-in-1 MAX7219 modules (eight 8x8
  matrices forming a 64x8 row), as expected from a start clock; the
  digits tick exactly on the RTC second boundary, and button debouncing
  runs on the asyncio tick — the RTC is never used for scheduling, so
  nothing can interfere with its precision
- Automatic summer/winter changeover, taken from the CEST flag of the frame
- Night dimming, plus low-battery dimming and deep-discharge protection on
  builds fitted with the battery divider
- Built on MicroPython, with the application frozen into a trimmed firmware
  build

## Repository layout

| Path | Content |
|---|---|
| `docs/` | Project documentation: [system overview](docs/OVERVIEW.md), [firmware guide](docs/FIRMWARE.md), original French design study (`horloge_DCF77.pdf`) |
| `firmware/` | MicroPython application: DCF77 decoding, MAX7219 display, battery supervision, asyncio tasks |
| `hardware/StartClock/` | KiCad project of the shield PCB that plugs onto the Nucleo-64 |
| `Fritzing/` | Breadboard alternative for makers who prefer not to manufacture the PCB |

## Hardware

The clock is built around a **Nucleo-64 STM32L152RE** (internal RTC on a
32 768 Hz LSE crystal), a **DCF77 receiver module** and **two cascaded
4-in-1 MAX7219 modules** (eight 8x8 matrices, a 64x8 row showing
HH:MM:SS), powered from a 12 V battery through a linear regulator (chosen
for total radio silence near the 77.5 kHz receiver). The pin assignment is
imposed by the shield PCB and documented in
[docs/OVERVIEW.md](docs/OVERVIEW.md).

Two realizations are available:

- **Shield PCB** (`hardware/StartClock/`): a KiCad-designed board that plugs
  directly onto the Nucleo-64 Morpho connector.
- **Breadboard** (`Fritzing/`): a single-sided solderless build of the same
  schematic.

![Breadboard realization](Fritzing/CO_Clock_bb.png)

## Firmware

The application is written in MicroPython and follows a two-step strategy
detailed in the [firmware guide](docs/FIRMWARE.md):

1. the application modules are **frozen** into the firmware image
   (`firmware/manifest.py`), so their code lives in flash and does not
   consume the limited heap RAM of the STM32L152RE;
2. the MicroPython kernel itself is **stripped down** (btree, ssl, re, json,
   … removed) in a dedicated board variant, to save flash and RAM.

The DCF77 signal is decoded in interrupts and resynchronizes the RTC at
every valid minute frame, so the displayed time can never drift from the
absolute time.

## Documentation

- [docs/OVERVIEW.md](docs/OVERVIEW.md) — architecture, bill of materials,
  power budget, DCF77 decoding strategy, display wiring, memory constraints.
- [docs/FIRMWARE.md](docs/FIRMWARE.md) — building the firmware with frozen
  modules, trimming the kernel, flashing, commissioning procedure.

## License

This project is licensed under the [MIT License](LICENSE).
