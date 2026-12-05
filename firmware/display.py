"""HH:MM display on four MAX7219 8x8 modules, 5x7 digits."""

import max7219

# 5x7 digits, column-encoded, bit 0 = top row
FONT = (
    (0x3E, 0x51, 0x49, 0x45, 0x3E),   # 0
    (0x00, 0x42, 0x7F, 0x40, 0x00),   # 1
    (0x42, 0x61, 0x51, 0x49, 0x46),   # 2
    (0x21, 0x41, 0x45, 0x4B, 0x31),   # 3
    (0x18, 0x14, 0x12, 0x7F, 0x10),   # 4
    (0x27, 0x45, 0x45, 0x45, 0x39),   # 5
    (0x3C, 0x4A, 0x49, 0x49, 0x30),   # 6
    (0x01, 0x71, 0x09, 0x05, 0x03),   # 7
    (0x36, 0x49, 0x49, 0x49, 0x36),   # 8
    (0x06, 0x49, 0x49, 0x29, 0x1E),   # 9
)

DIGIT_X = (0, 6, 16, 22)   # start column of the four digits
COLON_X = 13               # column of the colon

class Display:
    def __init__(self, spi, cs, n_modules=4):
        self.screen = max7219.Matrix8x8(spi, cs, n_modules)
        self.spi = spi
        self.cs = cs
        self.n = n_modules

    def brightness(self, level):
        self.screen.brightness(level & 0x0F)

    def shutdown(self, off):
        # SHUTDOWN register of every module in the cascade
        self.cs(0)
        for _ in range(self.n):
            self.spi.write(bytes((0x0C, 0x00 if off else 0x01)))
        self.cs(1)

    def _digit(self, value, x):
        for i, column in enumerate(FONT[value]):
            for y in range(7):
                if column & (1 << y):
                    self.screen.pixel(x + i, y, 1)

    def show_time(self, h, m, colon=True):
        e = self.screen
        e.fill(0)
        self._digit(h // 10, DIGIT_X[0])
        self._digit(h % 10, DIGIT_X[1])
        self._digit(m // 10, DIGIT_X[2])
        self._digit(m % 10, DIGIT_X[3])
        if colon:
            e.pixel(COLON_X, 2, 1)
            e.pixel(COLON_X, 5, 1)
        e.show()
