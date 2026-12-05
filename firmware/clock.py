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
