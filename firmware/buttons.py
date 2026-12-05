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
