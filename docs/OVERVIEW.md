# DCF77 real-time clock on a Nucleo STM32L152RE

## 1. Overview

A self-contained wall clock set by the DCF77 radio signal (77.5 kHz, Mainflingen
transmitter, Germany), powered from a 12 V battery, displaying the time on
dot-matrix display modules. French legal time matches the time transmitted by
DCF77 (CET = UTC+1, CEST = UTC+2), the summer/winter changeover being included
in the frame.

Two hardware realizations are available: a dedicated shield PCB that plugs onto
the Nucleo-64 (`hardware/StartClock/`, KiCad project) and a solderless
breadboard build (`Fritzing/`) for makers who prefer simplicity.

Working assumptions (adjustable on request):

- Firmware: MicroPython, official build available for the NUCLEO_L152RE
  (micropython.org/download/NUCLEO_L152RE).
- Display: 4 MAX7219 8x8 modules (HH:MM) or 6 modules (HH:MM:SS).
- Battery: 12 V lead-acid (gel or AGM type), rechargeable.
- RTC: internal RTC of the STM32L152, clocked by a 32 768 kHz LSE crystal.
- Power supply: 7805 linear regulator (the retained choice: total radio
  silence, no switching noise near the DCF77 receiver).

```mermaid
flowchart LR
  bat["12 V battery"] --> prot["Protection, fuse, MOSFET"]
  prot --> reg["7805 linear regulator + heatsink"]
  prot --> div["Measurement divider"]
  reg --> dio["4.3 V series diode"] --> mat["4 to 6 x MAX7219 8x8"]
  reg --> nuc["Nucleo STM32L152RE, MicroPython"]
  dcf["DCF77 receiver"] --> nuc
  nuc --> mat
  div --> nuc
  xtal["LSE 32768 Hz"] --> nuc
```

## 2. Bill of materials (BOM)

| Function | Component | Notes |
|---|---|---|
| DCF77 clock | DCF77 receiver module, Conrad 641138 or HKW 589 type | TTL output, PON power-down input |
| Microcontroller | Nucleo-64 STM32L152RE | Internal RTC, low-power modes |
| Crystal | 32 768 Hz (LSE) | Already fitted on the Nucleo (X2 footprint); nothing to solder |
| Display | 4 to 6 MAX7219 8x8 red LED modules | 5 V, cascaded SPI bus |
| Level adaptation | 1N4007 series diode (or 1N5819 Schottky) from the 5 V rail | Feeds the MAX7219 at ≈ 4.3 V: brings their VIH below the STM32's 3.3 V, replaces the 74AHCT125 |
| Conversion | 7805 linear regulator in a TO-220 package | 0.33 µF input capacitor, 0.1 µF and 100 µF output capacitors; dissipation computed below |
| Heatsink | TO-220 heatsink, Rth ≈ 15 °C/W or better | Mandatory, see the thermal budget |
| Battery protection | 2 A fuse, reverse-polarity P-channel MOSFET, cut-off below 10.8 V | Lead-acid deep-discharge protection |
| Battery measurement | 100 kΩ / 33 kΩ divider + 100 nF capacitor | To an ADC input, protected by a 3.3 V zener diode |
| Miscellaneous | Ferrite bead, decoupling capacitors, 47 Ω + 100 µF RC filter for the DCF77 receiver | Filtering of the LED noise |

## 3. Power supply from the 12 V battery

- Chain: battery, 2 A fuse holder, reverse-polarity protection by a P-channel
  MOSFET (IRF9540 or AO3401 depending on the current), then the 7805 linear
  regulator.
- The linear regulator choice is relevant here: it generates no switching
  noise, which preserves the 77.5 kHz receiver, and its own consumption is
  nil (only ≈ 5 mA quiescent).
- The 3.3 V rail comes from the regulator on board the Nucleo, fed with 5 V
  on the 5 V pin (never connect USB and the external 5 V supply at the same
  time without disconnecting one of the two).
- Deep-discharge protection: divider to the ADC, watched by the firmware;
  below 10.8 V the matrices are switched off and an alert is raised, below
  10.5 V the load is cut through a controlled high-side MOSFET.

Dissipation budget of the 7805 (7 V drop across the regulator at a nominal
12 V battery; up to 9 V of drop on a battery charged to 14 V):

| Current delivered on the 5 V rail | Dissipated power | Consequence |
|---|---|---|
| 50 mA (night, intensity 2/15) | 0.35 to 0.45 W | Acceptable with a light heatsink |
| 150 mA (day, intensity 8/15) | 1.05 to 1.35 W | 15 °C/W heatsink required |
| 300 mA (6 matrices, high brightness) | 2.1 to 2.7 W | 10 °C/W heatsink, or a lower maximum brightness enforced by the firmware |

Design rule: keep the total 5 V rail current below 150 mA in continuous
service, i.e. cap the MAX7219 brightness in the firmware (intensity 8/15
maximum, 2/15 at night); the case temperature must stay below 70 °C to the
touch.

Consumption estimate (the 7805 is in series: battery current equals the
5 V current):

| Item | Typical current |
|---|---|
| Nucleo STM32L152, MicroPython running | 15 to 30 mA |
| MAX7219, 4 to 6 matrices, intensity 8/15 | 100 to 250 mA |
| MAX7219, dimmed at night (intensity 2/15) | 30 to 60 mA |
| DCF77 receiver active continuously (resynchronization at every frame) | 5 to 10 mA |

With a 12 V 7 Ah lead-acid battery: about 20 to 30 hours in the continuous day
regime, 60 to 100 hours with night dimming. The overall efficiency (5 V
delivered from 12 V consumed, i.e. 42 %) is the accepted trade-off of the
linear choice: it loses about twice as much battery life as a switching
converter but removes any risk of jamming the DCF77 and simplifies the board.
Automatic microcontroller sleep between seconds can be added later to extend
these figures.

## 4. DCF77 receiver and decoding

The DCF77 signal encodes one bit per second: amplitude absent for 100 ms = 0,
for 200 ms = 1; the second boundary is the end of the cut. The one-minute
frame carries minutes, hours, day, weekday, month, year (2 digits), with
parity bits P1, P2 and P3, the CEST flag (summer time) and the changeover
announcement (A2).

Wiring:

- Receiver output: bipolar open-collector (NPN), so pull it up with a 10 kΩ
  resistor to 3.3 V, then to PA0. The levels become 0 V (carrier present,
  transistor conducting) and 3.3 V (amplitude reduction, transistor blocked),
  with no risk of 5 V on the microcontroller. If the module already has an
  internal pull-up to its own 5 V (check with a multimeter: high level
  measured), neutralize it if possible or make sure PA0 is 5 V tolerant; the
  clean solution remains the external 3.3 V pull-up.
- Resulting polarity: the useful edge (start of the 100 or 200 ms amplitude
  reduction) is a rising edge, and the second boundary a falling edge. The
  `inverted` option of the dsiggi module configures this convention; to be
  validated on the bench with `test_dcf77.py` (a frame must be read with
  59 bits and bits 0 and 20 forced).
- PON pin of the module to a GPIO: low level = reception active; it allows
  cutting reception if needed (troubleshooting, noise measurement), but in
  steady state the receiver stays active since the RTC is resynchronized at
  every frame.
- Grounds tied at a single point on the receiver side.

Decoding strategy (recommended):

1. On MicroPython, connect the receiver output to an EXTI pin and use
   `Pin.irq` on both edges; timestamp each edge with `time.ticks_us()`. The
   interrupt latency of MicroPython (a few tens of microseconds) has no
   effect against 100 and 200 ms pulses.
2. Accumulate the 59 bits of the minute, then validate: bit 0 always 0,
   bit 20 always 1, parities P1, P2, P3 correct.
3. Only accept a frame if it is valid (forced bits and parities correct);
   require two consecutive matching frames for the very first time setting,
   then, in steady state, set the RTC at every valid frame received: the
   crystal drift is erased every minute and can no longer accumulate.
4. Keep the receiver permanently active (PON low) since resynchronization is
   continuous; the extra 5 to 10 mA stays negligible against the matrices'.
   If the signal is lost for more than an hour, blink the colon and keep
   retrying; the RTC keeps the time in the meantime.
5. Quality indicator: count the R-marked seconds (bit 15) and the invalid
   frames, displayable by blinking the colon on prolonged signal loss.

Decoder structure excerpt:

```python
import time
from machine import Pin

class Dcf77:
    def __init__(self, pin_irq):
        self.last = time.ticks_us()
        self.bits = []
        pin_irq.irq(trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING,
                    handler=self.edge)

    def edge(self, p):
        now = time.ticks_us()
        width = time.ticks_diff(now, self.last)
        self.last = now
        if p.value():                      # rising edge: end of pulse
            if 30000 < width < 150000:
                self.bits.append(0)        # 100 ms of silence = 0
            elif 150000 <= width < 300000:
                self.bits.append(1)        # 200 ms = 1
            # out of bounds: spurious pulse ignored
        else:                              # falling edge: new second
            if width > 1500000:
                self.end_of_frame()        # pause > 1.5 s: end of minute
```

## 5. RTC of the STM32L152

- The 32 768 kHz LSE crystal is already fitted on the Nucleo, on PC14/PC15
  (X2 footprint): RTC accurate to a few ppm, typical drift below 1 s per day;
  with resynchronization at every DCF77 frame, this drift becomes
  practically irrelevant.
- Under MicroPython, the time is read and set with `machine.RTC()`
  (`rtc.datetime()` returns a tuple year, month, day, weekday, hours,
  minutes, seconds, subseconds); the actual setting is done by the DCF77
  decoder.
- Check in the REPL that the RTC is indeed clocked by the LSE and not by the
  internal LSI (a much higher drift); if the distributed firmware uses the
  LSI, rebuild it from the stm32 port sources with the
  `MICROPY_HW_RTC_USE_LSE = 1` option for the NUCLEO_L152RE board.
- Keeping the time across a short outage: Backup domain (VBAT possible if a
  coin cell is added on the VBAT pin of the Nucleo, connector CN1).

## 6. Dot-matrix display

- SPI chain: MOSI PA7 to the DIN of the first module, SCK PA5 to CLK, PA4 as
  the common CS; DIN/CLK propagate from module to module in cascade. Direct
  connection to the STM32 GPIOs, no transceiver.
- Feeding the matrices at ≈ 4.3 V through a series diode from the 5 V rail:
  the STM32 has no 5 V outputs (its "5 V tolerance" concerns only its
  inputs), and the MAX7219 at 5 V specifies a VIH of 3.5 V, out of reach of
  3.3 V. The diode brings its threshold below 3.3 V with margin, removes the
  74AHCT125 and reduces the LED current, hence the 7805 dissipation. Check on
  the bench that the four intensity levels in use remain correct.
- 5x7 font per digit: each digit occupies one 8x8 matrix; drop the seconds
  or dim the colon if HH:MM:SS on 6 matrices is wanted. With the mcauser
  driver (see section 7), the built-in 8x8 font of `framebuf` is an immediate
  alternative, one digit per module.
- Brightness: MAX7219 intensity register (0 to 15), driven from the battery
  voltage, the time of day (night dimming) and possibly a photoresistor on
  an ADC.
- Limit the scanning: the MAX7219 scans 8 digits internally; each
  additional module does not raise the MCU peak current but does raise the
  5 V one.

Retained SPI pins (summary):

| Signal | Nucleo pin | Destination |
|---|---|---|
| SPI1_SCK | PA5 | CLK of the first module (direct connection) |
| SPI1_MOSI | PA7 | DIN of the first module (direct connection) |
| GPIO CS | PA4 | CS of the MAX7219s (direct connection) |
| EXTI0 | PA0 | DCF77 receiver output |
| GPIO PON | PA1 | PON input of the receiver |
| ADC (battery) | PC1 | Divider bridge; PA2/PA3 forbidden (REPL UART2), PA0 taken |
| LSE | PC14/PC15 | 32 768 Hz crystal |

## 7. Firmware structure

Firmware: download the official MicroPython build for the NUCLEO_L152RE
(micropython.org/download/NUCLEO_L152RE) and flash it with STM32CubeProgrammer
or st-flash (.bin file at address 0x08000000, ST-LINK embedded in the Nucleo).
Scripts are then copied to the board with `mpremote cp` or by drag-and-drop on
the PYBFLASH drive.

Proposed modules:

1. `clock.py` (entry point): main loop, display refreshed every second from
   `machine.RTC`.
2. `dcf77.py`: decoding and RTC setting. Two possible routes:
   - reuse the micropython-dcf77 module by dsiggi, referenced by the
     awesome-micropython list (original repository on GitHub, now maintained
     on Codeberg: codeberg.org/dsiggi/micropython-dcf77). It handles the
     interrupts on both edges by itself, measures pulses with a hardware
     timer (TIM2 for example), validates the frame and exposes
     `get_datetime()` whose eight-element tuple assigns directly to
     `machine.RTC.datetime()`; it also offers application interrupts
     (`IRQ_DAY`, `IRQ_YEAR`, etc.) and an option for inverted-signal modules;
   - keep the excerpt above as a fallback or as a learning base if a reduced
     version is preferred.
3. `max7219.py`: driver for the matrices. Two possible routes:
   - reuse the micropython-max7219 module by mcauser, referenced by the
     awesome-micropython list (MIT licence, GitHub:
     github.com/mcauser/micropython-max7219). It drives a cascade of modules
     over `machine.SPI`, builds on `framebuf` (drawing and text primitives)
     and exposes `brightness(0-15)`, `fill(0)`, `text()`, `show()`;
   - keep the minimal skeleton below if a reduced driver without dependencies
     is preferred.
4. `battery.py`: ADC reading of the divider, deep-discharge thresholds,
   switching the matrices off.

Typical use of the dsiggi module:

```python
import machine
import dcf77

dcf77.dcf77.timer = 2                     # hardware timer for pulse measurement
dcf = dcf77.dcf77(machine.Pin(0))         # receiver output on PA0
dcf.start()

rtc = machine.RTC()

def on_valid_frame():                     # called on every valid frame
    rtc.datetime(dcf.get_datetime())      # minute-by-minute resynchronization

dcf.irq([dcf.IRQ_MINUTE, dcf.IRQ_HOUR, dcf.IRQ_DST], on_valid_frame)
```

Typical use of the mcauser module (chain of 4 matrices, HH:MM display):

```python
from machine import Pin, SPI
import max7219

spi = SPI(1, baudrate=1000000, polarity=0, phase=0,
          sck=Pin('A5'), mosi=Pin('A7'))
cs = Pin('A4', Pin.OUT, value=1)

display = max7219.Matrix8x8(spi, cs, 4)   # 32x8 pixel buffer
display.brightness(8)                     # 0 to 15, capped for the 7805
display.fill(0)
display.text('14', 0, 0, 1)               # framebuf 8x8 font
display.text('37', 16, 0, 1)
display.fill_rect(8, 3, 1, 1, 1)          # colon, upper dot
display.fill_rect(8, 5, 1, 1, 1)          # colon, lower dot
display.show()
```

Notes on this driver: the text relies on the 8x8 font built into `framebuf`
(one digit per module, no particular composition); if nicer 5x7 digits are
preferred, replace `text()` with a per-digit column table. The `brightness()`
function updates the MAX7219 intensity register, which also serves the night
dimming and the 7805 thermal capping.

Minimal fallback skeleton:

```python
from machine import SPI, Pin

class Max7219:
    DECODE_MODE, INTENSITY, SCAN_LIMIT, SHUTDOWN = 0x09, 0x0A, 0x0B, 0x0C

    def __init__(self, spi, cs, n_modules=4):
        self.spi, self.cs, self.n = spi, cs, n_modules
        cs.init(Pin.OUT, value=1)
        self.write_all(self.SHUTDOWN, 0x01)     # normal mode
        self.write_all(self.SCAN_LIMIT, 0x07)   # 8 digits
        self.write_all(self.DECODE_MODE, 0x00)  # raw columns

    def write_all(self, reg, val):
        self.cs(0)
        for _ in range(self.n):
            self.spi.write(bytes((reg, val)))
        self.cs(1)

    def brightness(self, level):                # 0 to 15
        self.write_all(self.INTENSITY, level & 0x0F)
```

## 7 bis. Memory footprint and asynchronous architecture

Constraint: the STM32L152RE has only 80 KB of RAM; after MicroPython starts,
the available heap shrinks to a fraction of that. The following rules apply:

1. Freeze the modules into the firmware (files declared in `manifest.py`,
   compiled as frozen bytecode): the library code then lives in flash and no
   longer consumes heap RAM at import. Failing that, compile the files to
   `.mpy` with `mpy-cross` before copying them over.
2. Never allocate memory in interrupt routines: the ISRs (DCF77 edges, timer)
   limit themselves to timestamping and waking a task.
3. Clean up regularly with `gc.collect()` and watch `gc.mem_free()`; limit
   the formatted strings for the display (at most one per second).
4. Low refresh rate: 4 to 8 display updates per second are enough, leaving
   the processor dormant almost all of the time.

Asynchronous task architecture (`asyncio` built into MicroPython): three
cooperative coroutines are enough, DCF77 decoding remaining interrupt-driven.

```python
import asyncio, gc
import dcf77, max7219
from machine import Pin, RTC

rtc = RTC()
flag = asyncio.ThreadSafeFlag()          # ISR to asyncio bridge

def irq_dcf77(p):                        # minimal ISR, no allocation
    flag.set()

async def display_task():
    while True:
        show_time(rtc.datetime())
        await asyncio.sleep_ms(250)      # 4 refreshes per second

async def sync_task():
    while True:
        await flag.wait()                # woken by every edge
        if dcf.valid_frame():
            rtc.datetime(dcf.get_datetime())

async def battery_task():
    while True:
        monitor_battery()                # thresholds 10.8 V / 10.5 V
        await asyncio.sleep(60)

async def main():
    asyncio.create_task(display_task())
    asyncio.create_task(battery_task())
    await sync_task()

gc.collect()
asyncio.run(main())
```

The memory overhead of `asyncio` is of the order of a few kilobytes for three
tasks: acceptable on this board provided the modules are frozen. If the heap
becomes critical, the fallback is a classic super-loop (`while True` with
`time.sleep_ms`), the DCF77 interrupt remaining the only event mechanism.

Synchronization state machine:

```mermaid
stateDiagram-v2
  [*] --> First_acquisition
  First_acquisition --> Validation : 59 bits received
  Validation --> Setting : 2 matching frames
  Validation --> First_acquisition : invalid frame, new minute
  Setting --> Continuous_resync : RTC updated
  Continuous_resync --> Validation : new minute received
  Continuous_resync --> Continuous_resync : RTC kept, colon blinks
```

## 8. Watch-outs

- RAM: the STM32L152RE has only 80 KB; freeze the modules into the firmware,
  ban allocations in the ISRs and watch `gc.mem_free()` from the first
  prototype onwards (see section 7 bis).
- Heating of the 7805: this is the main design point after the linear choice;
  fit the heatsink from the prototype onwards and cap the matrix brightness
  in the firmware.
- Noise: the DCF77 receiver stays sensitive; test it first away from the
  LEDs and qualify reception over 24 h before closing the case; keep the RC
  filter on its supply.
- MicroPython: the official board configuration already uses the LSE for
  the RTC; respect the reserved pins (PA2/PA3 for the REPL UART2) and the
  project pins (PA0, PA1, PA4, PA5, PA7, PC1).
- MAX7219 VIH: connect the 3.3 V SPI signals only to matrices fed through
  the series diode (≈ 4.3 V), never to a direct 5 V rail; adjust on the
  bench if the light intensity varies too much with the diode used.
- LSE: since the X2 crystal is already fitted, only check in the REPL that
  the RTC uses it as its source (see section 5); the rest, loading
  capacitors included, is already wired at the factory.
- USB: never power the Nucleo from both USB and the external 5 V at the
  same time without disconnecting one of the two.
- Deep discharge: without a cut-off below 10.8 V, a lead-acid battery is
  irreversibly damaged.
- Summer time: do not code the changeover yourself; use the CEST flag of the
  frame after validation.
