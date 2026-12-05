from machine import Pin
from batterie import Batterie
b = Batterie(Pin("C1"))
print("V_bat =", round(b.tension(), 2), "V")   # comparer au voltmètre
