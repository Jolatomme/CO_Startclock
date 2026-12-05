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
