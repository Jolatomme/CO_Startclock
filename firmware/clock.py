"""DCF77 clock on a Nucleo STM32L152RE — entry point.

asyncio tasks: display (4 Hz), battery (1/min), DCF77 synchronization
(woken by interrupt). Modules frozen into the firmware.
"""

import asyncio
import gc
from machine import Pin, SPI, RTC

from display import Display
from battery import Battery, ALERT_THRESHOLD, CUTOFF_THRESHOLD
from dcf77_sync import Synchronizer

DAY_BRIGHTNESS, NIGHT_BRIGHTNESS = 8, 2   # caps the 5 V rail current (7805)
LOW_BATTERY_BRIGHTNESS = 4
DIM_VOLTAGE = 11.3
NIGHT_HOURS = (22, 23, 0, 1, 2, 3, 4, 5, 6)

def brightness_level(hour, v_bat):
    maxi = NIGHT_BRIGHTNESS if hour in NIGHT_HOURS else DAY_BRIGHTNESS
    if v_bat < DIM_VOLTAGE:
        maxi = min(maxi, LOW_BATTERY_BRIGHTNESS)
    return maxi

async def display_task(disp, rtc, sync, state):
    while True:
        _, _, _, _, h, mi, s, _ = rtc.datetime()
        if not state["display_off"]:
            disp.brightness(brightness_level(h, state["v_bat"]))
            blink = sync.signal_lost and (s % 2)
            disp.show_time(h, mi, colon=not blink)
        await asyncio.sleep_ms(250)

async def battery_task(bat, state):
    while True:
        state["v_bat"] = bat.voltage()
        if state["v_bat"] < ALERT_THRESHOLD:
            state["display_off"] = True    # off until restart
        if state["v_bat"] < CUTOFF_THRESHOLD:
            state["cutoff"] = True         # the high-side MOSFET opens
        gc.collect()                      # memory hygiene: once per minute
        await asyncio.sleep(60)

def start():
    spi = SPI(1, baudrate=1_000_000, polarity=0, phase=0,
              sck=Pin("A5"), mosi=Pin("A7"))
    disp = Display(spi, Pin("A4", Pin.OUT, value=1))
    bat = Battery(Pin("C1"))   # NOT PA3: reserved by the REPL (UART2)
    Pin("A1", Pin.OUT, value=0)           # PON: reception always active
    rtc = RTC()
    sync = Synchronizer(Pin("A0"))
    state = {"display_off": False, "cutoff": False, "v_bat": 12.0}

    async def main():
        asyncio.create_task(display_task(disp, rtc, sync, state))
        asyncio.create_task(battery_task(bat, state))
        await sync.run(rtc)

    asyncio.run(main())
