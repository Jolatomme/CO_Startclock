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
