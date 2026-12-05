import asyncio
from machine import Pin, RTC
from dcf77_sync import Synchroniseur

rtc = RTC()
sync = Synchroniseur(Pin("A0"))

async def essai():
    while True:
        await sync.flag.wait()
        print("trame reçue :", len(sync.dcf.get_LastSignal()), "bits")
        print("tuple :", sync.dcf.get_datetime())

asyncio.run(essai())
