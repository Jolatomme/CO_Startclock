# Micrologiciel MicroPython de l'horloge DCF77

Projet complet pour Nucleo STM32L152RE : firmware officiel MicroPython, modules applicatifs gelés dans le firmware, bibliothèques tierces (dcf77 de dsiggi, max7219 de mcauser), architecture asyncio.

## 1. Arborescence du projet

```text
projet-horloge/
├── manifest.py          # liste des modules gelés dans le firmware
├── horloge.py           # point d'entrée, tâches asyncio
├── dcf77_sync.py        # pont module dsiggi → RTC
├── affichage.py         # polices 5x7 et rendu HH:MM sur MAX7219
├── batterie.py          # mesure 12 V et protection décharge profonde
├── max7219.py           # bibliothèque mcauser (téléchargée, non modifiée)
├── dcf77.py             # bibliothèque dsiggi (téléchargée, non modifiée)
├── main.py              # 3 lignes, déposées sur le système de fichiers de la carte
├── essai_affichage.py   # tests unitaires au banc
├── essai_dcf77.py
└── essai_batterie.py
```

Récupération des deux bibliothèques tierces, sans modification :

```bash
# Bibliothèque d'affichage (mcauser, MIT)
curl -o max7219.py https://raw.githubusercontent.com/mcauser/micropython-max7219/master/max7219.py

# Bibliothèque DCF77 (dsiggi ; dépôt d'origine sur GitHub, maintenance sur Codeberg)
curl -o dcf77.py https://raw.githubusercontent.com/dsiggi/micropython-dcf77/main/dcf77.py
```

## 2. manifest.py

```python
include("$(MPY_DIR)/ports/stm32/boards/manifest.py")

module("affichage.py")
module("batterie.py")
module("dcf77.py")
module("dcf77_sync.py")
module("horloge.py")
module("max7219.py")
```

Le gel place le code de ces modules en flash : leur import ne consomme plus de tas RAM.

## 3. affichage.py

```python
"""Affichage HH:MM sur 4 modules MAX7219 8x8, chiffres 5x7."""

import max7219

# Chiffres 5x7, encodage par colonnes, bit 0 = ligne du haut
POLICE = (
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

X_CHIFFRES = (0, 6, 16, 22)   # colonne de départ des quatre chiffres
X_COLON = 13                  # colonne des deux-points

class Afficheur:
    def __init__(self, spi, cs, n_modules=4):
        self.ecran = max7219.Matrix8x8(spi, cs, n_modules)
        self.spi = spi
        self.cs = cs
        self.n = n_modules

    def luminosite(self, niveau):
        self.ecran.brightness(niveau & 0x0F)

    def extinction(self, off):
        # Registre SHUTDOWN de tous les modules en cascade
        self.cs(0)
        for _ in range(self.n):
            self.spi.write(bytes((0x0C, 0x00 if off else 0x01)))
        self.cs(1)

    def _chiffre(self, valeur, x):
        for i, colonne in enumerate(POLICE[valeur]):
            for y in range(7):
                if colonne & (1 << y):
                    self.ecran.pixel(x + i, y, 1)

    def heure(self, h, m, deux_points=True):
        e = self.ecran
        e.fill(0)
        self._chiffre(h // 10, X_CHIFFRES[0])
        self._chiffre(h % 10, X_CHIFFRES[1])
        self._chiffre(m // 10, X_CHIFFRES[2])
        self._chiffre(m % 10, X_CHIFFRES[3])
        if deux_points:
            e.pixel(X_COLON, 2, 1)
            e.pixel(X_COLON, 5, 1)
        e.show()
```

## 4. batterie.py

```python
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
```

## 5. dcf77_sync.py

```python
"""Pont entre le module micropython-dcf77 (dsiggi) et le RTC interne.

Le module dsiggi installe lui-même l'interruption sur les deux fronts de
PA0 et mesure les impulsions avec un timer matériel ; cette couche se
contente de réveiller la tâche asyncio à chaque trame valide.
"""

import asyncio
import time
from machine import RTC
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
```

## 6. horloge.py

```python
"""Horloge DCF77 sur Nucleo STM32L152RE — point d'entrée.

Tâches asyncio : affichage (4 Hz), batterie (1/minute), synchronisation
DCF77 (réveillée par interruption). Modules gelés dans le firmware.
"""

import asyncio
import gc
import time
from machine import Pin, SPI, RTC

from affichage import Afficheur
from batterie import Batterie, SEUIL_ALERTE, SEUIL_COUPE
from dcf77_sync import Synchroniseur

LUM_JOUR, LUM_NUIT = 8, 2          # brida le courant du rail 5 V (7805)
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
```

## 7. main.py (déposé sur le système de fichiers de la carte)

```python
import horloge
horloge.demarrer()
```

## 8. Scripts d'essai (au banc, dans le REPL)

`essai_affichage.py` :

```python
from machine import Pin, SPI
from affichage import Afficheur

spi = SPI(1, baudrate=1_000_000, polarity=0, phase=0,
          sck=Pin("A5"), mosi=Pin("A7"))
aff = Afficheur(spi, Pin("A4", Pin.OUT, value=1))
aff.heure(12, 34)        # attendu : 12:34 allumé en permanence
```

`essai_dcf77.py` (laisser tourner plusieurs minutes, fenêtre loin des perturbations) :

```python
import asyncio
from machine import Pin, RTC
from dcf77_sync import Synchroniseur

rtc = RTC()
sync = Synchroniseur(Pin("A0"))

async def essai():
    while True:
        await sync.flag.wait()
        print("trame reçue :", len(sync.dcf.get_LastSignal()), "bits")
        print("tuple :", sync.dcf.get_datetime())

asyncio.run(essai())
```

`essai_batterie.py` :

```python
from machine import Pin
from batterie import Batterie
b = Batterie(Pin("C1"))
print("V_bat =", round(b.tension(), 2), "V")   # comparer au voltmètre
```

## 9. Construction du firmware avec modules gelés

```bash
git clone --recurse-submodules https://github.com/micropython/micropython.git
cd micropython
make -C mpy-cross
cd ports/stm32
make BOARD=NUCLEO_L152RE \
     FROZEN_MANIFEST=/chemin/absolu/vers/projet-horloge/manifest.py
```

Produit : `build-NUCLEO_L152RE/firmware.hex` (ou `firmware.bin`).

## 9 bis. Réduction des modules du firmware

La recompilation permet de retirer les modules inutiles. La procédure recommandée consiste à copier la définition de la carte puis à la modifier, plutôt que d'éditer les sources officielles :

```bash
cp -r ports/stm32/boards/NUCLEO_L152RE ports/stm32/boards/NUCLEO_L152RE_HORLOGE
```

Renommer dans `mpconfigboard.mk` et `mpconfigboard.h` si nécessaire, puis construire avec `make BOARD=NUCLEO_L152RE_HORLOGE`. Ajouter à la fin de `mpconfigboard.h` :

```c
// Modules retirés pour l'horloge DCF77
#define MICROPY_PY_BTREE        (0)   // base de données embarquée
#define MICROPY_PY_USSL         (0)   // TLS, aucun réseau sur cette carte
#define MICROPY_SSL_MBEDTLS     (0)
#define MICROPY_PY_URE          (0)   // expressions régulières
#define MICROPY_PY_UJSON        (0)
#define MICROPY_PY_UHASHLIB     (0)
#define MICROPY_PY_UCRYPTOLIB   (0)
#define MICROPY_PY_UZLIB        (0)
#define MICROPY_PY_USELECT      (0)
// Périphériques matériels non utilisés par ce projet
#define MICROPY_HW_ENABLE_SERVO (0)
#define MICROPY_HW_ENABLE_DAC   (0)
```

Ne surtout pas désactiver : `MICROPY_PY_FRAMEBUF` (pilote max7219), `MICROPY_PY_UASYNCIO`, `MICROPY_PY_UTIMEQ` (utilisé par asyncio), `MICROPY_PY_MACHINE`, ni le système de fichiers. Les threads sont déjà désactivés par défaut sur cette carte (aucun `MICROPY_PY_THREAD` dans `mpconfigboard.mk`).

Nature du gain, à garder en tête : ces coupes libèrent surtout de la flash (plusieurs dizaines de kilo-octets sur 512 Ko, déjà confortable) et peu de RAM ; le gain de RAM provient d'abord du gel des modules et de l'absence d'allocation dans les ISR. Mesurer avant/après avec la taille de `firmware.bin` et `gc.mem_free()`.

## 10. Flashage

- Via STM32CubeProgrammer : connecter le ST-LINK embarqué (câble USB sur le port ST-LINK de la Nucleo), ouvrir `firmware.hex`, Download, Verify.
- Via st-flash sous Linux :

```bash
st-flash --format ihex write build-NUCLEO_L152RE/firmware.hex
# ou : st-flash write build-NUCLEO_L152RE/firmware.bin 0x08000000
```

Déposer ensuite `main.py` sur la carte :

```bash
mpremote cp main.py :
```

Attention : pendant le développement, alimenter par USB et débrancher le rail 5 V du 7805 ; ne jamais brancher les deux simultanément.

## 11. Vérifications en REPL après flash

```python
import gc
gc.mem_free()        # consigner la valeur ; à surveiller après 24 h
import horloge       # doit s'importer sans MemoryError
horloge.demarrer()
```

LSE : la configuration officielle de la carte NUCLEO_L152RE définit déjà `MICROPY_HW_RTC_USE_LSE (1)` et précise que le cristal 32 kHz est monté : le firmware standard utilise donc le LSE sans aucune modification. Un simple test de dérive sur 24 h (relever `rtc.datetime()`, laisser la carte sans réception DCF77, relire) permet de le confirmer.

Conflits de broches relevés dans la configuration officielle, à respecter :

- PA2 et PA3 sont réservées par le REPL sur UART2 (port ST-LINK) : aucune broche du projet ne doit les occuper, d'où le pont diviseur sur PC1 ;
- PA5 porte la LED verte LD2 en plus de SPI1_SCK : la LED scintillera avec l'horloge SPI, sans conséquence électrique ;
- PA4 est le NSS par défaut de SPI3 : sans effet puisque SPI3 n'est pas initialisé.

## 12. Mise en service (ordre recommandé)

1. Flasher le firmware, vérifier le REPL et `gc.mem_free()`.
2. Essai affichage seul (matrices alimentées en ≈ 4,3 V par la diode série) : `essai_affichage.py`.
3. Mesure batterie : `essai_batterie.py`, comparer au voltmètre, ajuster `GAIN` si nécessaire.
4. Récepteur DCF77 alimenté par son filtre RC, à l'écart des LED : `essai_dcf77.py` jusqu'à obtenir des trames valides sur plusieurs minutes.
5. Déposer `main.py`, alimentation finale sur batterie 12 V, contrôle de l'échauffement du 7805 au toucher après une heure.
6. Suivi de `gc.mem_free()` et de la dérive sur 48 h avant de refermer le boîtier.
