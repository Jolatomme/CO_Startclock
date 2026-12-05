from machine import Pin, SPI
from affichage import Afficheur

spi = SPI(1, baudrate=1_000_000, polarity=0, phase=0,
          sck=Pin("A5"), mosi=Pin("A7"))
aff = Afficheur(spi, Pin("A4", Pin.OUT, value=1))
aff.heure(12, 34)        # attendu : 12:34 allumé en permanence
