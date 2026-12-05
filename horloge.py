"""Horloge DCF77 sur Nucleo STM32L152RE — point d'entrée.

Tâches asyncio : affichage (4 Hz), batterie (1/minute), synchronisation
DCF77 (réveillée par interruption). Modules gelés dans le firmware.
"""

import asyncio
import gc
from machine import Pin, SPI, RTC

from affichage import Afficheur
from batterie import Batterie, SEUIL_ALERTE, SEUIL_COUPE
from dcf77_sync import Synchroniseur

LUM_JOUR, LUM_NUIT = 8, 2          # bride le courant du rail 5 V (7805)
LUM_BATTERIE_FAIBLE = 4
TENSION_DIM = 11.3
HEURES_NUIT = (22, 23, 0, 1, 2, 3, 4, 5, 6)

def niveau_luminosite(heure, v_bat):
    maxi = LUM_NUIT if heure in HEURES_NUIT else LUM_JOUR
    if v_bat < TENSION_DIM:
        maxi = min(maxi, LUM_BATTERIE_FAIBLE)
    return maxi

async def tache_affichage(aff, rtc, sync, etat):
    while True:
        _, _, _, _, h, mi, s, _ = rtc.datetime()
        if not etat["extinction"]:
            aff.luminosite(niveau_luminosite(h, etat["v_bat"]))
            clignote = sync.signal_perdu and (s % 2)
            aff.heure(h, mi, deux_points=not clignote)
        await asyncio.sleep_ms(250)

async def tache_batterie(bat, etat):
    while True:
        etat["v_bat"] = bat.tension()
        if etat["v_bat"] < SEUIL_ALERTE:
            etat["extinction"] = True     # extinction jusqu'au redémarrage
        if etat["v_bat"] < SEUIL_COUPE:
            etat["coupure"] = True        # le MOSFET haut côté s'ouvre
        gc.collect()                      # hygiène mémoire : 1 par minute
        await asyncio.sleep(60)

def demarrer():
    spi = SPI(1, baudrate=1_000_000, polarity=0, phase=0,
              sck=Pin("A5"), mosi=Pin("A7"))
    aff = Afficheur(spi, Pin("A4", Pin.OUT, value=1))
    bat = Batterie(Pin("C1"))   # PAS PA3 : réservée par le REPL (UART2)
    Pin("A1", Pin.OUT, value=0)           # PON : réception active en continu
    rtc = RTC()
    sync = Synchroniseur(Pin("A0"))
    etat = {"extinction": False, "coupure": False, "v_bat": 12.0}

    async def principal():
        asyncio.create_task(tache_affichage(aff, rtc, sync, etat))
        asyncio.create_task(tache_batterie(bat, etat))
        await sync.boucle(rtc)

    asyncio.run(principal())
