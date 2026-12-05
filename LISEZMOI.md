# Horloge DCF77 — Nucleo STM32L152RE, MicroPython

## Brochage
- PA0 : sortie DCF77 (collecteur ouvert + tirage 10 k vers 3,3 V)
- PA1 : PON du récepteur (actif bas)
- PA4 : CS des MAX7219, PA5 : SCK, PA7 : DIN
- PC1 : pont diviseur batterie (100 k / 33 k)
- Matrices alimentées en ~4,3 V par diode série depuis le 5 V du 7805
- PA2/PA3 : interdites (REPL UART2)

## Construire le firmware (modules gelés)

    git clone --recurse-submodules https://github.com/micropython/micropython.git
    cd micropython && make -C mpy-cross
    cd ports/stm32
    make BOARD=NUCLEO_L152RE FROZEN_MANIFEST=/chemin/absolu/vers/projet-horloge/manifest.py

Variante allégée : copier boards/NUCLEO_L152RE en boards/NUCLEO_L152RE_HORLOGE
et retirer dans mpconfigboard.h : BTREE, USSL/MBEDTLS, URE, UJSON, UHASHLIB,
UCRYPTOLIB, UZLIB, USELECT, SERVO, DAC. Ne pas toucher : FRAMEBUF, UASYNCIO,
UTIMEQ, MACHINE, système de fichiers. Puis : make BOARD=NUCLEO_L152RE_HORLOGE ...

## Flasher
STM32CubeProgrammer (firmware.hex, ST-LINK de la Nucleo) ou :

    st-flash --format ihex write build-NUCLEO_L152RE/firmware.hex

Déposer main.py :

    mpremote cp main.py :

## Mise en service (dans l'ordre)
1. REPL : import gc ; gc.mem_free()
2. essai_affichage.py (matrices seules)
3. essai_batterie.py (comparer au voltmètre, ajuster GAIN)
4. essai_dcf77.py (plusieurs minutes, ajuster inverted=True si nécessaire)
5. main.py, alimentation batterie 12 V, contrôle échauffement du 7805
6. Suivi 48 h : gc.mem_free() et dérive avant de refermer le boîtier

NB : pendant le développement, alimenter par USB OU par le 7805, jamais les deux.
