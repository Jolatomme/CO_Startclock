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
