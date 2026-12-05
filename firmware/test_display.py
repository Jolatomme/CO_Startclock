from machine import Pin, SPI
from display import Display

spi = SPI(1, baudrate=1_000_000, polarity=0, phase=0,
          sck=Pin("A5"), mosi=Pin("A7"))
disp = Display(spi, Pin("A4", Pin.OUT, value=1))
disp.show_time(12, 34)     # expected: 12:34 lit continuously
