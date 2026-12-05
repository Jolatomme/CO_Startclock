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
