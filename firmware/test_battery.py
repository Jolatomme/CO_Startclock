from machine import Pin
from battery import Battery

# Battery divider (breadboard builds; not fitted on the shield PCB)
b = Battery(Pin("PC1"))
print("V_bat =", round(b.voltage(), 2), "V")   # compare with a voltmeter
