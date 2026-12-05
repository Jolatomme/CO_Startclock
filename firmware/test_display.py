from machine import Pin, SPI
from display import Display

spi = SPI(2, baudrate=1_000_000, polarity=0, phase=0,
          sck=Pin("PB13"), mosi=Pin("PB15"))
disp = Display(spi, Pin("PA8", Pin.OUT, value=1))
disp.show_time(12, 34, 56)   # expected: 12:34:56 lit continuously
