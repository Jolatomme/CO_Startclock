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

The shield wires each button between its GPIO and ground, so the pins
are pulled up and a press reads low.
"""

import asyncio

from dcf77_sync import shift_minutes

POLL_MS = 50          # poll period; also the debounce granularity
STABLE_RELEASED = 2   # polls a button must read high before a new press

STEPS = {"Hplus": 60, "Hminus": -60, "Mplus": 1, "Mminus": -1}

class Buttons:
    def __init__(self, rtc, sync, pins):
        # pins: button name (as on the schematic) -> pulled-up input Pin
        self.rtc = rtc
        self.sync = sync
        self.names = tuple(pins)
        self.pins = [pins[name] for name in self.names]
        self.stable = [STABLE_RELEASED] * len(self.pins)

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

    async def run(self):
        # Debounce by polling: a press registers only after the button has
        # read high for STABLE_RELEASED consecutive polls; each press steps
        # the time once (no auto-repeat on hold).
        while True:
            for i in range(len(self.pins)):
                if self.pins[i].value() == 0:
                    if self.stable[i] >= STABLE_RELEASED:
                        self._press(i)
                    self.stable[i] = 0
                elif self.stable[i] < STABLE_RELEASED:
                    self.stable[i] += 1
            await asyncio.sleep_ms(POLL_MS)
