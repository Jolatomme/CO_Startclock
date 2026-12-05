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
