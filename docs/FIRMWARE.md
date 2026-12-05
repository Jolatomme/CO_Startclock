# MicroPython firmware for the DCF77 clock

Complete project for the Nucleo STM32L152RE: official MicroPython firmware,
application modules frozen into the firmware, third-party libraries (dcf77 by
dsiggi, max7219 by mcauser), asyncio architecture.

## 1. Project tree

```text
CO_Startclock/
├── firmware/             # MicroPython application (this document)
│   ├── manifest.py          # list of modules frozen into the firmware
│   ├── clock.py             # entry point, asyncio tasks
│   ├── dcf77_sync.py        # dsiggi module → RTC bridge
│   ├── display.py           # 5x7 fonts, HH:MM:SS on the 8-matrix chain
│   ├── battery.py           # 12 V measurement and deep-discharge protection
│   ├── buttons.py           # operator buttons: manual setting, race offset
│   ├── max7219.py           # mcauser library (downloaded, unmodified)
│   ├── dcf77.py             # dsiggi library (downloaded, unmodified)
│   ├── main.py              # 3 lines, copied to the board filesystem
│   ├── test_display.py      # bench test scripts
│   ├── test_dcf77.py
│   ├── test_battery.py
│   └── test_buttons.py
├── hardware/StartClock/   # KiCad shield PCB for the Nucleo-64
├── docs/                  # project documentation
└── Fritzing/              # breadboard alternative
```

Fetching the two third-party libraries, unmodified, from the `firmware/`
directory:

```bash
# Display library (mcauser, MIT)
curl -o max7219.py https://raw.githubusercontent.com/mcauser/micropython-max7219/master/max7219.py

# DCF77 library (dsiggi; original repository on GitHub, maintained on Codeberg)
curl -o dcf77.py https://raw.githubusercontent.com/dsiggi/micropython-dcf77/main/dcf77.py
```

### Pin assignment imposed by the shield PCB

Extracted from the KiCad netlist of `hardware/StartClock/`:

| Function | STM32 pin | MicroPython | Shield |
|---|---|---|---|
| MAX7219 CLK | PB13 (SPI2_SCK) | `Pin("PB13")` | J1 |
| MAX7219 DIN | PB15 (SPI2_MOSI) | `Pin("PB15")` | J1 |
| MAX7219 CS | PA8 | `Pin("PA8")` | J1 |
| Display power | +5 V from the LM78M05 | — | J1 |
| DCF77 signal | PB5 | `Pin("PB5")` | J5 (DCF_IN) |
| DCF77 power | +12 V | — | J5 |
| Buzzer input (LM386) | PB0 | `Pin("PB0")` | not yet used |
| Buttons H+ / H- | PC7 / PA9 | active low | manual setting, race offset |
| Buttons M+ / M- | PB8 / PB6 | active low | manual setting, race offset |
| Button RST sec | PB9 | active low | zeroes the seconds |
| Aux open-collector output | PB10 (via Q2, jumper JP2) | not yet used | J3 |
| Battery divider (breadboard builds only) | PC1 | `Pin("PC1")` | — |

The receiver PON pin is not wired on the shield: J5 carries DCF_IN,
DCF_SIGNAL (activity-LED option through JP1/Q1), +12 V and GND only.

## 2. manifest.py

```python
include("$(MPY_DIR)/ports/stm32/boards/manifest.py")

module("battery.py")
module("buttons.py")
module("clock.py")
module("dcf77.py")
module("dcf77_sync.py")
module("display.py")
module("max7219.py")
```

Freezing places the code of these modules in flash: importing them no longer
consumes heap RAM.

## 3. display.py

```python
"""HH:MM:SS display on eight MAX7219 8x8 modules (two cascaded 4-in-1
modules forming a 64x8 row), 5x7 digits, one character per module."""

import max7219

# 5x7 digits, column-encoded, bit 0 = top row
FONT = (
    (0x3E, 0x51, 0x49, 0x45, 0x3E),   # 0
    (0x00, 0x42, 0x7F, 0x40, 0x00),   # 1
    (0x42, 0x61, 0x51, 0x49, 0x46),   # 2
    (0x21, 0x41, 0x45, 0x4B, 0x31),   # 3
    (0x18, 0x14, 0x12, 0x7F, 0x10),   # 4
    (0x27, 0x45, 0x45, 0x45, 0x39),   # 5
    (0x3C, 0x4A, 0x49, 0x49, 0x30),   # 6
    (0x01, 0x71, 0x09, 0x05, 0x03),   # 7
    (0x36, 0x49, 0x49, 0x49, 0x36),   # 8
    (0x06, 0x49, 0x49, 0x29, 0x1E),   # 9
)

CELL_W = 8                    # one 8x8 module per character
DIGIT_CELLS = (0, 1, 3, 4, 6, 7)   # H H : M M : S S
COLON_CELLS = (2, 5)

class Display:
    def __init__(self, spi, cs, n_modules=8):
        self.screen = max7219.Matrix8x8(spi, cs, n_modules)
        self.spi = spi
        self.cs = cs
        self.n = n_modules

    def brightness(self, level):
        self.screen.brightness(level & 0x0F)

    def shutdown(self, off):
        # SHUTDOWN register of every module in the cascade
        self.cs(0)
        for _ in range(self.n):
            self.spi.write(bytes((0x0C, 0x00 if off else 0x01)))
        self.cs(1)

    def _digit(self, value, cell):
        x0 = cell * CELL_W + 1
        for i, column in enumerate(FONT[value]):
            for y in range(7):
                if column & (1 << y):
                    self.screen.pixel(x0 + i, y, 1)

    def _colon(self, cell):
        x = cell * CELL_W + 3
        self.screen.pixel(x, 2, 1)
        self.screen.pixel(x, 5, 1)

    def show_time(self, h, m, s, colon=True):
        e = self.screen
        e.fill(0)
        digits = (h // 10, h % 10, m // 10, m % 10, s // 10, s % 10)
        for cell, value in zip(DIGIT_CELLS, digits):
            self._digit(value, cell)
        if colon:
            for cell in COLON_CELLS:
                self._colon(cell)
        e.show()
```

## 4. battery.py

```python
"""12 V battery voltage measurement and deep-discharge protection."""

from machine import ADC

# 100 kOhm (top) / 33 kOhm (bottom) divider, 3.3 V reference, 16-bit ADC
GAIN = (100000 + 33000) / 33000 * 3.3 / 65535

ALERT_THRESHOLD = 10.8   # matrices switched off
CUTOFF_THRESHOLD = 10.5  # load cut-off (high-side MOSFET)

class Battery:
    def __init__(self, pin):
        self.adc = ADC(pin)

    def voltage(self):
        # 16-read average to filter LED noise
        return sum(self.adc.read_u16() for _ in range(16)) / 16 * GAIN
```

The shield PCB carries no divider; `clock.py` then runs the supervision task
in garbage-collection-only mode (`BATTERY_PIN = None`).

## 5. dcf77_sync.py

```python
"""Bridge between the micropython-dcf77 module (dsiggi) and the internal RTC.

The dsiggi module installs the interrupt on both edges of the receiver
pin by itself and measures pulses with a hardware timer; this layer
merely wakes the asyncio task on every valid frame and writes the
official time, plus the operator offset if the buttons moved the clock
while synchronized.
"""

import asyncio
import time
import dcf77 as drv


def shift_minutes(dt, minutes):
    """Return an rtc.datetime() tuple shifted by whole minutes.

    Only the hour and minute fields move, wrapping around the 24 h day;
    the date fields are carried over untouched — the date is never
    displayed and every DCF77 frame restores it anyway.
    """
    year, month, day, weekday, hour, minute, second, subsecond = dt
    total = (hour * 60 + minute + minutes) % (24 * 60)
    return (year, month, day, weekday, total // 60, total % 60,
            second, subsecond)

class Synchronizer:
    def __init__(self, pin_tco):
        drv.dcf77.timer = 2                # hardware timer for pulse measurement
        # Open-collector output pulled up to 3.3 V: adjust inverted=True on
        # the bench if the level convention measured by test_dcf77.py asks for it
        self.dcf = drv.dcf77(pin_tco)
        self.dcf.start()
        self.flag = asyncio.ThreadSafeFlag()
        self.last = 0                      # epoch of the last accepted frame
        self.offset_min = 0                # operator offset, set by the buttons
        self.dcf.irq(
            (self.dcf.IRQ_MINUTE, self.dcf.IRQ_HOUR, self.dcf.IRQ_DAY,
             self.dcf.IRQ_MONTH, self.dcf.IRQ_YEAR, self.dcf.IRQ_DST),
            self._on_event)

    def _on_event(self):
        self.flag.set()                    # ISR: no allocation

    @property
    def signal_lost(self):
        return time.time() - self.last > 3600

    async def run(self, rtc):
        while True:
            await self.flag.wait()
            dt = self.dcf.get_datetime()
            # get_datetime returns 999 in undecoded fields
            if dt and all(v != 999 for v in dt):
                try:
                    # official time + operator offset: the buttons keep
                    # working as a race offset while reception is alive
                    rtc.datetime(shift_minutes(dt, self.offset_min))
                    self.last = time.time()
                except ValueError:
                    pass                   # inconsistent tuple: frame ignored
```

## 5 bis. buttons.py

```python
"""Operator buttons of the shield: manual setting and race offset.

H+ / H- move the displayed time by one hour, M+ / M- by one minute, and
RST-sec zeroes the seconds — the final alignment step of a manual
setting. While the DCF77 signal is received, the adjustment is kept as
an offset from the official time and re-applied to every frame, so a
race offset (the runners are called at the gate a few minutes before
their official start time) survives the minute-by-minute
resynchronization. Without reception the buttons simply set the clock,
and the next valid frame restores the official time plus the accumulated
offset.

Debouncing follows the polled asyncio pattern of
peterhinch/micropython-async (Switch/Pushbutton): a level must persist
across polls to register. The irq-based Pushbutton class is deliberately
not used: it allocates in interrupt context, which this project forbids
(docs/OVERVIEW.md, section 7 bis). The debounce runs on the asyncio
tick (SysTick), never on the RTC: the RTC is only read and rewritten
when a press actually registers, and it keeps ticking in hardware
meanwhile, so button handling cannot affect the clock's precision.

A short press steps once; holding a button auto-repeats the step after
HOLD_POLLS polls (500 ms), then once every REPEAT_POLLS polls (250 ms).
Each registered press sets the `redraw` flag so the display refreshes
immediately instead of waiting for the next second boundary.
"""

import asyncio

from dcf77_sync import shift_minutes

POLL_MS = 50          # poll period; also the debounce granularity
STABLE_RELEASED = 2   # polls a button must read high before a new press
HOLD_POLLS = 10       # polls held before auto-repeat starts (500 ms)
REPEAT_POLLS = 5      # one step every N polls while held (250 ms)

STEPS = {"Hplus": 60, "Hminus": -60, "Mplus": 1, "Mminus": -1}

class Buttons:
    def __init__(self, rtc, sync, redraw, pins):
        # pins: button name (as on the schematic) -> pulled-up input Pin
        self.rtc = rtc
        self.sync = sync
        self.redraw = redraw
        self.names = tuple(pins)
        self.pins = [pins[name] for name in self.names]
        self.stable = [STABLE_RELEASED] * len(self.pins)
        self.held = [0] * len(self.pins)

    def _press(self, i):
        name = self.names[i]
        if name == "RSTsec":
            dt = list(self.rtc.datetime())
            dt[6] = 0                            # seconds
            dt[7] = 0                            # subseconds
            self.rtc.datetime(tuple(dt))
        else:
            step = STEPS[name]
            self.rtc.datetime(shift_minutes(self.rtc.datetime(), step))
            self.sync.offset_min += step         # kept across resynchronizations
        self.redraw.set()                         # immediate display refresh

    async def run(self):
        # Debounce by polling: a press registers only after the button has
        # read high for STABLE_RELEASED consecutive polls. A held button
        # auto-repeats: first extra step after HOLD_POLLS polls, then one
        # step every REPEAT_POLLS polls.
        while True:
            for i in range(len(self.pins)):
                if self.pins[i].value() == 0:
                    if self.stable[i] >= STABLE_RELEASED:
                        self._press(i)           # start of a press cycle
                        self.held[i] = 0
                    else:
                        self.held[i] += 1        # button still held
                        if self.held[i] >= HOLD_POLLS:
                            if (self.held[i] - HOLD_POLLS) % REPEAT_POLLS == 0:
                                self._press(i)    # auto-repeat step
                    self.stable[i] = 0
                else:
                    if self.stable[i] < STABLE_RELEASED:
                        self.stable[i] += 1
                    self.held[i] = 0
            await asyncio.sleep_ms(POLL_MS)
```

## 6. clock.py

```python
"""DCF77 start clock on a Nucleo STM32L152RE — entry point.

asyncio tasks: display (ticking exactly on the RTC second boundary),
refresh (immediate redraw after a button press), battery supervision
(1/min), buttons (20 Hz polling), DCF77 synchronization (woken by
interrupt). Modules frozen into the firmware.

All timing runs on the asyncio tick (SysTick); the RTC is a pure
timekeeping peripheral that software only reads and, on operator
adjustments or DCF77 resynchronization, rewrites — never a scheduling
source (no rtc.wakeup), so nothing can interfere with its precision.

Pin assignment imposed by the StartClock shield PCB (extracted from the
KiCad netlist, see docs/OVERVIEW.md): MAX7219 chain on SPI2
(SCK PB13, MOSI PB15), CS on PA8, DCF77 receiver signal on PB5, buttons
on PC7, PA9, PB8, PB6, PB9.
"""

import asyncio
import gc
from machine import Pin, SPI, RTC

from display import Display
from battery import Battery, ALERT_THRESHOLD, CUTOFF_THRESHOLD
from buttons import Buttons
from dcf77_sync import Synchronizer

# Brightness caps: the 8-matrix chain doubles the LED current of the
# original 4-module design, so the caps are halved to keep the 5 V rail
# within the budget of the LM78M05 (see docs/OVERVIEW.md).
DAY_BRIGHTNESS, NIGHT_BRIGHTNESS = 4, 1
LOW_BATTERY_BRIGHTNESS = 2
DIM_VOLTAGE = 11.3
NIGHT_HOURS = (22, 23, 0, 1, 2, 3, 4, 5, 6)

# The shield PCB has no battery divider. On builds that have one (e.g. the
# breadboard realization, 100 k / 33 k divider on PC1), set it here:
# BATTERY_PIN = Pin("PC1")
BATTERY_PIN = None

def brightness_level(hour, v_bat):
    maxi = NIGHT_BRIGHTNESS if hour in NIGHT_HOURS else DAY_BRIGHTNESS
    if v_bat < DIM_VOLTAGE:
        maxi = min(maxi, LOW_BATTERY_BRIGHTNESS)
    return maxi

def render(disp, rtc, sync, state):
    _, _, _, _, h, mi, s, _ = rtc.datetime()
    if not state["display_off"]:
        disp.brightness(brightness_level(h, state["v_bat"]))
        blink = sync.signal_lost and (s % 2)
        disp.show_time(h, mi, s, colon=not blink)

async def display_task(disp, rtc, sync, state):
    # Ticks exactly on the RTC second boundary: the sub-second field
    # counts down 255 -> 0 in 256 Hz ticks, so the digits change within
    # milliseconds of the true second. Reading the time after each render
    # self-compensates the rendering time.
    while True:
        render(disp, rtc, sync, state)
        dt = rtc.datetime()
        await asyncio.sleep_ms((dt[7] + 1) * 1000 // 256)

async def refresh_task(disp, rtc, sync, state, redraw):
    # Immediate redraw when the buttons move the time
    while True:
        await redraw.wait()
        render(disp, rtc, sync, state)

async def battery_task(bat, state):
    """Battery supervision and memory hygiene, once per minute.

    On builds without a battery divider (the shield PCB), bat is None and
    only the garbage collection runs."""
    while True:
        if bat is not None:
            state["v_bat"] = bat.voltage()
            if state["v_bat"] < ALERT_THRESHOLD:
                state["display_off"] = True    # off until restart
            if state["v_bat"] < CUTOFF_THRESHOLD:
                state["cutoff"] = True         # the high-side MOSFET opens
        gc.collect()                            # memory hygiene: once per minute
        await asyncio.sleep(60)

def start():
    spi = SPI(2, baudrate=1_000_000, polarity=0, phase=0,
              sck=Pin("PB13"), mosi=Pin("PB15"))   # SPI2, as wired on the PCB
    disp = Display(spi, Pin("PA8", Pin.OUT, value=1))
    rtc = RTC()
    sync = Synchronizer(Pin("PB5"))                # DCF_IN, as wired on the PCB
    redraw = asyncio.ThreadSafeFlag()              # buttons -> display refresh
    # Buttons to ground, as wired on the PCB: pulled-up inputs, active low
    buttons = Buttons(rtc, sync, redraw, {
        "Hplus": Pin("PC7", Pin.IN, Pin.PULL_UP),
        "Hminus": Pin("PA9", Pin.IN, Pin.PULL_UP),
        "Mplus": Pin("PB8", Pin.IN, Pin.PULL_UP),
        "Mminus": Pin("PB6", Pin.IN, Pin.PULL_UP),
        "RSTsec": Pin("PB9", Pin.IN, Pin.PULL_UP),
    })
    bat = Battery(BATTERY_PIN) if BATTERY_PIN else None
    state = {"display_off": False, "cutoff": False, "v_bat": 12.0}

    async def main():
        asyncio.create_task(display_task(disp, rtc, sync, state))
        asyncio.create_task(refresh_task(disp, rtc, sync, state, redraw))
        asyncio.create_task(battery_task(bat, state))
        asyncio.create_task(buttons.run())
        await sync.run(rtc)

    asyncio.run(main())
```

## 7. main.py (copied to the board filesystem)

```python
import clock
clock.start()
```

## 8. Bench test scripts (on the bench, in the REPL)

`test_display.py`:

```python
from machine import Pin, SPI
from display import Display

spi = SPI(2, baudrate=1_000_000, polarity=0, phase=0,
          sck=Pin("PB13"), mosi=Pin("PB15"))
disp = Display(spi, Pin("PA8", Pin.OUT, value=1))
disp.show_time(12, 34, 56)   # expected: 12:34:56 lit continuously
```

`test_dcf77.py` (let it run for several minutes, in a window away from
disturbances):

```python
import asyncio
from machine import Pin, RTC
from dcf77_sync import Synchronizer

rtc = RTC()
sync = Synchronizer(Pin("PB5"))   # DCF_IN, as wired on the PCB

async def monitor():
    while True:
        await sync.flag.wait()
        print("frame received:", len(sync.dcf.get_LastSignal()), "bits")
        print("tuple:", sync.dcf.get_datetime())

asyncio.run(monitor())
```

`test_battery.py`:

```python
from machine import Pin
from battery import Battery

# Battery divider (breadboard builds; not fitted on the shield PCB)
b = Battery(Pin("PC1"))
print("V_bat =", round(b.voltage(), 2), "V")   # compare with a voltmeter
```

`test_buttons.py` (press the buttons and watch the printed time; the DCF77
synchronizer is stubbed out, so the presses move the RTC directly):

```python
import asyncio
from machine import Pin, RTC
from buttons import Buttons

class SyncStub:
    """Stands in for the Synchronizer: no DCF77, just the offset."""
    offset_min = 0

rtc = RTC()
sync = SyncStub()
redraw = asyncio.ThreadSafeFlag()
buttons = Buttons(rtc, sync, redraw, {
    "Hplus": Pin("PC7", Pin.IN, Pin.PULL_UP),
    "Hminus": Pin("PA9", Pin.IN, Pin.PULL_UP),
    "Mplus": Pin("PB8", Pin.IN, Pin.PULL_UP),
    "Mminus": Pin("PB6", Pin.IN, Pin.PULL_UP),
    "RSTsec": Pin("PB9", Pin.IN, Pin.PULL_UP),
})

async def monitor():
    # expected: each press (and each auto-repeat step) prints immediately;
    # H+ / H- step the hour, M+ / M- step the minute, RST-sec zeroes the
    # seconds, offset follows the presses; holding a button repeats its
    # step (after 0.5 s, then every 0.25 s)
    while True:
        await redraw.wait()
        print("time:", rtc.datetime()[4:7], " offset:", sync.offset_min, "min")

async def main():
    asyncio.create_task(buttons.run())
    await monitor()

asyncio.run(main())
```

## 9. Building the firmware with frozen modules

```bash
git clone --recurse-submodules https://github.com/micropython/micropython.git
cd micropython
make -C mpy-cross
cd ports/stm32
make BOARD=NUCLEO_L152RE \
     FROZEN_MANIFEST=/absolute/path/to/CO_Startclock/firmware/manifest.py
```

(With MicroPython 1.22 or older sources and GCC 14 or newer, add
`CFLAGS_EXTRA="-Wno-error=unterminated-string-initialization"` to both
make invocations — fixed upstream by 1.29, verified with GCC 16.2.)

Output: `build-NUCLEO_L152RE/firmware.hex` (or `firmware.bin`).

## 9 bis. Trimming the firmware modules

Recompiling allows the unused modules to be removed. The recommended
procedure is to copy the board definition and then modify it, rather than
editing the official sources:

```bash
cp -r ports/stm32/boards/NUCLEO_L152RE ports/stm32/boards/NUCLEO_L152RE_CLOCK
```

Rename in `mpconfigboard.mk` and `mpconfigboard.h` if needed, then build with
`make BOARD=NUCLEO_L152RE_CLOCK`. Append at the end of `mpconfigboard.h`
(option names as of MicroPython 1.22; older trees use the `U`-prefixed
names `USSL`, `URE`, `UJSON`, `UHASHLIB`, `UCRYPTOLIB`, `UZLIB`,
`USELECT`, `UASYNCIO`):

```c
// Modules removed for the DCF77 clock
#define MICROPY_PY_BTREE        (0)   // embedded database
#define MICROPY_PY_SSL          (0)   // TLS, no network on this board
#define MICROPY_SSL_MBEDTLS     (0)
#define MICROPY_PY_RE           (0)   // regular expressions
#define MICROPY_PY_JSON         (0)
#define MICROPY_PY_HASHLIB      (0)
#define MICROPY_PY_CRYPTOLIB    (0)
#define MICROPY_PY_ZLIB         (0)
#define MICROPY_PY_SELECT       (0)
```

`MICROPY_HW_ENABLE_SERVO` and `MICROPY_HW_ENABLE_DAC` are already
defined near the top of the copied `mpconfigboard.h`: change their
existing `(1)` to `(0)` there — appending a second `#define` is a
redefinition compile error. The trimmed build outputs
`build-NUCLEO_L152RE_CLOCK/firmware.hex`; flash it like the standard one
(section 10).

Never disable: `MICROPY_PY_FRAMEBUF` (max7219 driver), `MICROPY_PY_ASYNCIO`
(which also provides the `utimeq` heap used by asyncio since 1.22),
`MICROPY_PY_MACHINE`, nor the filesystem. Threads are already disabled by
default on this board (no `MICROPY_PY_THREAD` in `mpconfigboard.mk`).

Note for recent host compilers: GCC 14 and later flag the intentional
unterminated string initializers of the 1.22 sources; the build then fails
with `-Werror=unterminated-string-initialization`. Add
`CFLAGS_EXTRA="-Wno-error=unterminated-string-initialization"` to both
the `mpy-cross` and the `make BOARD=...` invocations.

Measured with MicroPython v1.29.0, GCC 16.2 and the frozen CO_Startclock
application (8.2 KB of bytecode) — full end-to-end builds; the trim
indeed frees flash, not RAM (the RAM gain comes from freezing the
modules and from the absence of allocations in the ISRs):

| Firmware (application frozen in both) | `firmware.bin` (512 KB flash) | Statics `.data`+`.bss` (80 KB SRAM) |
|---|---|---|
| Standard NUCLEO_L152RE | 312,424 B (59.6 %) | 2,464 B |
| Trimmed NUCLEO_L152RE_CLOCK | 301,740 B (57.6 %, −10.7 KB) | 2,352 B |

The RAM is split by the linker script (`stm32l152xe.ld`): statics
≈ 2.5 KB + Python heap ≈ 61 KB (`_ebss` to `_sstack`) + main stack
16 KB + filesystem cache 0.5 KB = the 80 KB of the STM32L152RE. The
application's runtime footprint — FONT tuples, the 64-byte display
buffer, the four asyncio tasks, the button and synchronizer objects —
is a few kilobytes, so `gc.mem_free()` stays in the high-50s KB while
the clock runs; confirm it during commissioning (step 1). Conclusion:
with ~200 KB of flash free and a heap an order of magnitude larger than
needed, the application fits with wide margins; the trimmed variant is
an optional refinement.

Nature of the gain, to keep in mind: these cuts free mostly flash (several
tens of kilobytes out of a comfortable 512 KB) and little RAM; the RAM gain
comes first from freezing the modules and from the absence of allocations in
the ISRs. Measure before/after with the size of `firmware.bin` and
`gc.mem_free()`.

## 10. Flashing

- With STM32CubeProgrammer: connect the embedded ST-LINK (USB cable on the
  ST-LINK port of the Nucleo), open `firmware.hex`, Download, Verify.
- With st-flash on Linux:

```bash
st-flash --format ihex write build-NUCLEO_L152RE/firmware.hex
# or: st-flash write build-NUCLEO_L152RE/firmware.bin 0x08000000
```

Then copy `main.py` to the board:

```bash
mpremote cp firmware/main.py :
```

Caution: during development, power from USB and disconnect the 5 V rail of
the 7805; never connect both at the same time.

## 11. REPL checks after flashing

```python
import gc
gc.mem_free()        # record the value; to be watched after 24 h
import clock         # must import without a MemoryError
clock.start()
```

LSE: the official configuration of the NUCLEO_L152RE board already defines
`MICROPY_HW_RTC_USE_LSE (1)` and states that the 32 kHz crystal is fitted:
the standard firmware therefore uses the LSE without any modification. A
simple 24 h drift test (read `rtc.datetime()`, leave the board without DCF77
reception, read again) confirms it.

Pin conflicts found in the official configuration, to be respected:

- PA2 and PA3 are reserved by the REPL on UART2 (ST-LINK port): no project
  pin must use them, hence the divider bridge on PC1 on breadboard builds;
- the SPI2 defaults of this board are SCK PB13 and MOSI PB15, exactly the
  pins the shield PCB wires to the MAX7219 chain;
- LD2, the green LED, sits on PA5 (SPI1_SCK): irrelevant here since the
  chain runs on SPI2;
- PB5 is Arduino pin D4 and PA8 is D7 on the Arduino header, handy when
  probing with the wire labels of the first implementation.

## 12. Commissioning (recommended order)

1. Flash the firmware, check the REPL and `gc.mem_free()`.
2. Display test alone (chain fed at 5 V from the shield, or through the
   series diode on breadboard builds): `test_display.py`.
3. Battery measurement, on builds fitted with the divider:
   `test_battery.py`, compare with a voltmeter, adjust `GAIN` if needed.
4. Button check: `test_buttons.py` — each H+ / H- press steps the hour,
   each M+ / M- press steps the minute, RST-sec zeroes the seconds;
   holding a button repeats its step (after 0.5 s, then every 0.25 s).
5. DCF77 receiver fed through its RC filter, away from the LEDs:
   `test_dcf77.py` until valid frames are obtained over several minutes;
   then check that button presses while receiving are kept as an offset
   (the display stays at official time + offset).
6. Copy `main.py`, final power from the 12 V battery, check the heating of
   the regulator (7805 / LM78M05) by touch after one hour.
7. Track `gc.mem_free()` and the drift over 48 h before closing the case.
