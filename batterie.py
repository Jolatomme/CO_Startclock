"""Mesure de la tension batterie 12 V et protection décharge profonde."""

from machine import ADC

# Pont 100 kOhm (haut) / 33 kOhm (bas), référence 3,3 V, ADC 16 bits
GAIN = (100000 + 33000) / 33000 * 3.3 / 65535

SEUIL_ALERTE = 10.8   # extinction des matrices
SEUIL_COUPE = 10.5    # coupure de la charge (MOSFET haut côté)

class Batterie:
    def __init__(self, pin):
        self.adc = ADC(pin)

    def tension(self):
        # Moyenne de 16 lectures pour filtrer le bruit des LED
        return sum(self.adc.read_u16() for _ in range(16)) / 16 * GAIN
