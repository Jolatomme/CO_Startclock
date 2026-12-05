"""Pont entre le module micropython-dcf77 (dsiggi) et le RTC interne.

Le module dsiggi installe lui-même l'interruption sur les deux fronts de
PA0 et mesure les impulsions avec un timer matériel ; cette couche se
contente de réveiller la tâche asyncio à chaque trame valide.
"""

import asyncio
import time
import dcf77 as drv

class Synchroniseur:
    def __init__(self, pin_tco):
        drv.dcf77.timer = 2                # timer matériel de mesure des impulsions
        # Sortie à collecteur ouvert relevée à 3,3 V : ajuster inverted=True
        # au banc si la convention de niveau mesurée par essai_dcf77.py l'exige
        self.dcf = drv.dcf77(pin_tco)
        self.dcf.start()
        self.flag = asyncio.ThreadSafeFlag()
        self.derniere = 0                  # epoch de la dernière trame acceptée
        self.dcf.irq(
            (self.dcf.IRQ_MINUTE, self.dcf.IRQ_HOUR, self.dcf.IRQ_DAY,
             self.dcf.IRQ_MONTH, self.dcf.IRQ_YEAR, self.dcf.IRQ_DST),
            self._sur_evenement)

    def _sur_evenement(self):
        self.flag.set()                    # ISR : aucune allocation

    @property
    def signal_perdu(self):
        return time.time() - self.derniere > 3600

    async def boucle(self, rtc):
        while True:
            await self.flag.wait()
            dt = self.dcf.get_datetime()
            # get_datetime renvoie 999 dans les champs non décodés
            if dt and all(v != 999 for v in dt):
                try:
                    rtc.datetime(dt)       # resynchronisation minute par minute
                    self.derniere = time.time()
                except ValueError:
                    pass                   # tuple incohérent : trame ignorée
