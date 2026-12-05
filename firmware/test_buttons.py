import asyncio
from machine import Pin, RTC
from buttons import Buttons

class SyncStub:
    """Stands in for the Synchronizer: no DCF77, just the offset."""
    offset_min = 0

rtc = RTC()
sync = SyncStub()
buttons = Buttons(rtc, sync, {
    "Hplus": Pin("PC7", Pin.IN, Pin.PULL_UP),
    "Hminus": Pin("PA9", Pin.IN, Pin.PULL_UP),
    "Mplus": Pin("PB8", Pin.IN, Pin.PULL_UP),
    "Mminus": Pin("PB6", Pin.IN, Pin.PULL_UP),
    "RSTsec": Pin("PB9", Pin.IN, Pin.PULL_UP),
})

async def monitor():
    # expected: H+ / H- step the hour, M+ / M- step the minute,
    # RST-sec zeroes the seconds, offset follows the presses;
    # holding a button repeats its step (after 0.5 s, then every 0.25 s)
    prev = None
    while True:
        now = rtc.datetime()[4:7]
        if now != prev:
            print("time:", now, " offset:", sync.offset_min, "min")
            prev = now
        await asyncio.sleep_ms(100)

async def main():
    asyncio.create_task(buttons.run())
    await monitor()

asyncio.run(main())
