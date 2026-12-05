from machine import Pin
from battery import Battery
b = Battery(Pin("C1"))
print("V_bat =", round(b.voltage(), 2), "V")   # compare with a voltmeter
