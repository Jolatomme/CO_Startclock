# Horloge temps réel DCF77 sur Nucleo STM32L152RE

## 1. Vue d'ensemble

Horloge murale autonome réglée par le signal radio DCF77 (77,5 kHz, émetteur de Mainflingen, Allemagne), alimentée par une batterie 12 V, affichant l'heure sur modules d'affichage à matrice de points. Le temps légal français correspond à l'heure transmise par DCF77 (CET = UTC+1, CEST = UTC+2), le basculement été/hiver étant inclus dans la trame.

Hypothèses retenues (modifiables sur demande) :

- Micrologiciel : MicroPython, firmware officiel disponible pour NUCLEO_L152RE (micropython.org/download/NUCLEO_L152RE).
- Affichage : 4 modules MAX7219 8x8 (HH:MM) ou 6 modules (HH:MM:SS).
- Batterie : plomb 12 V (type gel ou AGM), rechargeable.
- RTC : RTC interne du STM32L152 cadencé par un cristal LSE 32 768 kHz.
- Alimentation : régulateur linéaire 7805 (choix retenu : silence radioélectrique total, aucun bruit de découpage près du récepteur DCF77).

```mermaid
flowchart LR
  bat["Batterie 12 V"] --> prot["Protection, fusible, MOSFET"]
  prot --> reg["Regulateur lineaire 7805 + dissipateur"]
  prot --> div["Diviseur de mesure"]
  reg --> dio["Diode serie 4,3 V"] --> mat["4 a 6 x MAX7219 8x8"]
  reg --> nuc["Nucleo STM32L152RE, MicroPython"]
  dcf["Recepteur DCF77"] --> nuc
  nuc --> mat
  div --> nuc
  xtal["LSE 32768 Hz"] --> nuc
```

## 2. Nomenclature (BOM)

| Fonction | Composant | Remarques |
|---|---|---|
| Horloge DCF77 | Module récepteur DCF77 type Conrad 641138 ou HKW 589 | Sortie TTL, entrée PON de mise en veille |
| Microcontrôleur | Nucleo-64 STM32L152RE | RTC interne, mode basse consommation |
| Cristal | 32 768 Hz (LSE) | Déjà monté sur la Nucleo (empreinte X2) ; rien à souder |
| Affichage | 4 à 6 modules MAX7219 8x8 LED rouge | 5 V, bus SPI en cascade |
| Adaptation de niveau | Diode série 1N4007 (ou Schottky 1N5819) depuis le 5 V | Alimente les MAX7219 en ≈ 4,3 V : abaisse leur VIH sous les 3,3 V du STM32, remplace le 74AHCT125 |
| Conversion | Régulateur linéaire 7805 en boîtier TO-220 | Condensateurs 0,33 µF en entrée, 0,1 µF en sortie et 100 µF ; dissipation calculée ci-dessous |
| Dissipateur | Dissipateur pour TO-220, Rth ≈ 15 °C/W ou mieux | Indispensable, voir bilan thermique |
| Protection batterie | Fusible 2 A, MOSFET P inversé, coupure < 10,8 V | Protection décharge profonde du plomb |
| Mesure batterie | Pont diviseur 100 kΩ / 33 kΩ + condensateur 100 nF | Vers entrée ADC, protégée par diode zener 3,3 V |
| Divers | Ferrite, condensateurs de découplage, filtre RC 47 Ω + 100 µF pour le récepteur DCF77 | Filtrage du bruit des LED |

## 3. Alimentation depuis la batterie 12 V

- Chaîne : batterie, porte-fusible 2 A, protection inverseur par MOSFET canal P (type IRF9540 ou AO3401 selon courant), puis régulateur linéaire 7805.
- Le choix du régulateur linéaire est pertinent ici : il ne génère aucun bruit de découpage, ce qui préserve le récepteur 77,5 kHz, et sa consommation propre est nulle (quiescence ≈ 5 mA seulement).
- Le 3,3 V est fourni par le régulateur embarqué de la Nucleo, alimenté en 5 V sur la broche 5 V (ne jamais brancher USB et l'alimentation 5 V externe simultanément sans avoir débranché l'un des deux).
- Protection décharge profonde : diviseur vers ADC, surveillé par le micrologiciel ; sous 10,8 V, extinction des matrices et alerte, sous 10,5 V, coupure de la charge via un MOSFET haut côté commandé.

Bilan de dissipation du 7805 (chute de 7 V aux bornes du régulateur, tension 12 V nominale ; jusqu'à 9 V de chute sur batterie chargée à 14 V) :

| Courant délivré en 5 V | Puissance dissipée | Conséquence |
|---|---|---|
| 50 mA (nuit, intensité 2/15) | 0,35 à 0,45 W | Acceptable avec dissipateur léger |
| 150 mA (jour, intensité 8/15) | 1,05 à 1,35 W | Dissipateur 15 °C/W requis |
| 300 mA (6 matrices, luminosité élevée) | 2,1 à 2,7 W | Dissipateur 10 °C/W ou réduction de la luminosité maximale imposée par le micrologiciel |

Règle de conception : limiter le courant total du rail 5 V à 150 mA en service continu, donc brider la luminosité des MAX7219 dans le micrologiciel (intensité 8/15 maximum, 2/15 la nuit) ; la température du boîtier doit rester inférieure à 70 °C au toucher.

Estimation de consommation (le 7805 est en série : le courant batterie égale le courant 5 V) :

| Élément | Courant typique |
|---|---|
| Nucleo STM32L152, MicroPython en exécution | 15 à 30 mA |
| MAX7219, 4 à 6 matrices, intensité 8/15 | 100 à 250 mA |
| MAX7219, atténué la nuit (intensité 2/15) | 30 à 60 mA |
| Récepteur DCF77 actif en continu (resynchronisation à chaque trame) | 5 à 10 mA |

Avec une batterie plomb 12 V de 7 Ah : environ 20 à 30 heures en régime jour continu, 60 à 100 heures avec atténuation nocturne. Le rendement global (5 V délivrés sur 12 V consommés, soit 42 %) est l'arbitrage assumé du choix linéaire : il perd environ deux fois plus d'autonomie qu'un convertisseur à découpage mais élimine tout risque de brouillage du DCF77 et simplifie la carte. La mise en veille automatique du microcontrôleur entre les secondes peut être ajoutée ultérieurement pour allonger ces chiffres.

## 4. Récepteur DCF77 et décodage

Le signal DCF77 code un bit par seconde : absence d'amplitude pendant 100 ms = 0, pendant 200 ms = 1 ; la frontière de seconde est la fin de la coupure. La trame d'une minute porte minutes, heures, jour, jour de semaine, mois, année (2 chiffres), avec bits de parité P1, P2 et P3, drapeau CEST (heure d'été) et annonce de changement d'heure (A2).

Câblage :

- Sortie du récepteur : collecteur ouvert bipolaire (NPN), donc à relever par une résistance de 10 kΩ vers 3,3 V, puis vers PA0. Les niveaux deviennent 0 V (porteuse présente, transistor conducteur) et 3,3 V (réduction d'amplitude, transistor bloqué), sans aucun risque de 5 V sur le microcontrôleur. Si le module intègre déjà un tirage interne vers son 5 V (le vérifier au multimètre : niveau haut mesuré), le neutraliser si possible ou s'assurer que PA0 est tolérante 5 V ; la solution propre reste le tirage externe à 3,3 V.
- Polarité qui en découle : le front utile (début de la réduction d'amplitude de 100 ou 200 ms) est un front montant, et la frontière de seconde un front descendant. L'option `inverted` du module dsiggi permet de configurer cette convention ; à valider au banc avec `essai_dcf77.py` (une trame doit se lire avec 59 bits et les bits 0 et 20 imposés).
- Broche PON du module vers une GPIO : niveau bas = réception active ; elle permet de couper la réception si besoin (dépannage, mesure de bruit), mais en régime permanent le récepteur reste actif puisque le RTC est resynchronisé à chaque trame.
- Masses reliées en un seul point côté récepteur.

Stratégie de décodage (recommandée) :

1. Sur MicroPython, raccorder la sortie du récepteur à une broche EXTI et utiliser `Pin.irq` sur les deux fronts ; horodater chaque front avec `time.ticks_us()`. La latence d'interruption de MicroPython (quelques dizaines de microsecondes) est sans effet devant des impulsions de 100 et 200 ms.
2. Accumuler les 59 bits de la minute, puis valider : bits 0 toujours 0, bit 20 toujours 1, parités P1, P2, P3 correctes.
3. N'accepter une trame que si elle est valide (bits imposés et parités corrects) ; exiger la concordance de deux trames successives lors de la toute première mise à l'heure, puis, en régime permanent, régler le RTC à chaque trame valide reçue : la dérive du cristal est ainsi effacée chaque minute et ne peut plus s'accumuler.
4. Garder le récepteur actif en permanence (PON au niveau bas) puisque la resynchronisation est continue ; la surconsommation de 5 à 10 mA reste négligeable devant celle des matrices. En cas de signal perdu plus d'une heure, clignoter les deux-points et réessayer sans cesse ; le RTC conserve l'heure entre-temps.
5. Indicateur de qualité : compter les secondes marquées R (bit 15) et les trames invalides, affichable via un clignotement du deux-points en cas de perte prolongée de signal.

Extrait de structure du décodeur :

```python
import time
from machine import Pin

class Dcf77:
    def __init__(self, pin_irq):
        self.last = time.ticks_us()
        self.bits = []
        pin_irq.irq(trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING,
                    handler=self.edge)

    def edge(self, p):
        now = time.ticks_us()
        width = time.ticks_diff(now, self.last)
        self.last = now
        if p.value():                      # front montant : fin de l'impulsion
            if 30000 < width < 150000:
                self.bits.append(0)        # 100 ms de silence = 0
            elif 150000 <= width < 300000:
                self.bits.append(1)        # 200 ms = 1
            # hors bornes : parasite ignore
        else:                              # front descendant : nouvelle seconde
            if width > 1500000:
                self.end_of_frame()        # pause > 1,5 s : fin de minute
```

## 5. RTC du STM32L152

- Le cristal LSE 32 768 kHz est déjà monté sur la Nucleo, sur PC14/PC15 (empreinte X2) : RTC précis à quelques ppm, dérive typique inférieure à 1 s par jour ; avec la resynchronisation à chaque trame DCF77, cette dérive devient en pratique sans effet.
- Sous MicroPython, l'heure se lit et se règle avec `machine.RTC()` (`rtc.datetime()` renvoie un tuple année, mois, jour, jour de semaine, heures, minutes, secondes, sous-secondes) ; le réglage réel est fait par le décodeur DCF77.
- Vérifier dans le REPL que le RTC est bien cadencé par le LSE et non par le LSI interne (dérive bien supérieure) ; si le firmware distribué utilise le LSI, le reconstruire depuis les sources du port stm32 en activant l'option `MICROPY_HW_RTC_USE_LSE = 1` pour la carte NUCLEO_L152RE.
- Conserver l'heure pendant une coupure brève : domaine Backup (VBAT possible si l'on ajoute une pile bouton sur la broche VBAT de la Nucleo, connecteur CN1).

## 6. Affichage matrice de points

- Chaîne SPI : MOSI PA7 vers DIN du premier module, SCK PA5 vers CLK, PA4 en CS commun ; DIN/CLK se propagent de module en module en cascade. Raccordement direct aux GPIO du STM32, sans transceiver.
- Alimentation des matrices en ≈ 4,3 V par une diode série depuis le 5 V : le STM32 n'a pas de sorties 5 V (sa « tolérance 5 V » ne concerne que ses entrées), et le MAX7219 sous 5 V spécifie un VIH de 3,5 V, hors de portée des 3,3 V. La diode ramène son seuil sous 3,3 V avec de la marge, supprime le 74AHCT125 et réduit le courant des LED, donc la dissipation du 7805. Vérifier au banc que les quatre niveaux d'intensité utilisés restent corrects.
- Police 5x7 par chiffre : chaque chiffre occupe une matrice 8x8 ; découper les secondes ou atténuer les deux-points si l'on veut HH:MM:SS sur 6 matrices. Avec le pilote mcauser (voir section 7), la police 8x8 intégrée de `framebuf` constitue une alternative immédiate, un chiffre par module.
- Luminosité : registre d'intensité du MAX7219 (0 à 15), piloté selon la tension batterie, l'heure (atténuation nocturne) et éventuellement une photo-résistance sur ADC.
- Limiter le balayage : le MAX7219 scanne 8 chiffres en interne ; chaque module supplémentaire ne majore pas le courant de crête du MCU mais bien celui du 5 V.

Pins SPI retenus (récapitulatif) :

| Signal | Broche Nucleo | Destination |
|---|---|---|
| SPI1_SCK | PA5 | CLK du premier module (raccordement direct) |
| SPI1_MOSI | PA7 | DIN du premier module (raccordement direct) |
| GPIO CS | PA4 | CS des MAX7219 (raccordement direct) |
| EXTI0 | PA0 | Sortie du récepteur DCF77 |
| GPIO PON | PA1 | Entrée PON du récepteur |
| ADC (batterie) | PC1 | Pont diviseur ; PA2/PA3 interdites (REPL UART2), PA0 occupée |
| LSE | PC14/PC15 | Cristal 32 768 Hz |

## 7. Structure du micrologiciel

Firmware : télécharger la version officielle MicroPython pour NUCLEO_L152RE (micropython.org/download/NUCLEO_L152RE) et la flasher avec STM32CubeProgrammer ou st-flash (fichier .bin à l'adresse 0x08000000, ST-LINK embarqué sur la Nucleo). Les scripts sont ensuite déposés sur la carte avec `mpremote cp` ou par glisser-déposer sur le lecteur PYBFLASH.

Modules proposés :

1. `horloge.py` (point d'entrée) : boucle principale, mise à jour de l'affichage chaque seconde à partir de `machine.RTC`.
2. `dcf77.py` : décodage et réglage du RTC. Deux voies possibles :
   - réutiliser le module micropython-dcf77 de dsiggi, référencé par la liste awesome-micropython (dépôt d'origine sur GitHub, désormais maintenu sur Codeberg : codeberg.org/dsiggi/micropython-dcf77). Il gère lui-même les interruptions sur les deux fronts, mesure les impulsions à l'aide d'un timer matériel (par exemple TIM2), valide la trame et expose `get_datetime()` dont le tuple de huit éléments s'affecte directement à `machine.RTC.datetime()` ; il offre aussi des interruptions applicatives (`IRQ_DAY`, `IRQ_YEAR`, etc.) et une option pour module à signal inversé ;
   - conserver l'extrait ci-dessous comme repli ou comme base d'apprentissage si l'on préfère une version réduite.
3. `max7219.py` : pilote des matrices. Deux voies possibles :
   - réutiliser le module micropython-max7219 de mcauser, référencé par la liste awesome-micropython (licence MIT, GitHub : github.com/mcauser/micropython-max7219). Il pilote une cascade de modules sur `machine.SPI`, s'appuie sur `framebuf` (primitives de dessin et texte) et expose `brightness(0-15)`, `fill(0)`, `text()`, `show()` ;
   - conserver le squelette minimal ci-dessous si l'on préfère un pilote réduit sans dépendance.
4. `power.py` : lecture ADC du pont diviseur, seuils de décharge profonde, extinction des matrices.

Utilisation type du module dsiggi :

```python
import machine
import dcf77

dcf77.dcf77.timer = 2                     # timer materiel de mesure des impulsions
dcf = dcf77.dcf77(machine.Pin(0))         # sortie du recepteur sur PA0
dcf.start()

rtc = machine.RTC()

def sur_trame_valide():                   # appelee a chaque trame valide
    rtc.datetime(dcf.get_datetime())      # resynchronisation minute par minute

dcf.irq([dcf.IRQ_MINUTE, dcf.IRQ_HOUR, dcf.IRQ_DST], sur_trame_valide)
```

Utilisation type du module mcauser (chaîne de 4 matrices, affichage HH:MM) :

```python
from machine import Pin, SPI
import max7219

spi = SPI(1, baudrate=1000000, polarity=0, phase=0,
          sck=Pin('A5'), mosi=Pin('A7'))
cs = Pin('A4', Pin.OUT, value=1)

display = max7219.Matrix8x8(spi, cs, 4)   # tampon 32x8 pixels
display.brightness(8)                     # 0 a 15, bride selon le 7805
display.fill(0)
display.text('14', 0, 0, 1)               # police 8x8 de framebuf
display.text('37', 16, 0, 1)
display.fill_rect(8, 3, 1, 1, 1)          # deux-points, point superieur
display.fill_rect(8, 5, 1, 1, 1)          # deux-points, point inferieur
display.show()
```

Remarques sur ce pilote : le texte s'appuie sur la police 8x8 intégrée de `framebuf` (un chiffre par module, sans composition particulière) ; si l'on préfère des chiffres élégants en 5x7, on remplacera `text()` par une table de colonnes par chiffre. La fonction `brightness()` met à jour le registre d'intensité des MAX7219, qui sert aussi à l'atténuation nocturne et au bridage thermique du 7805.

Squelette minimal de repli :

```python
from machine import SPI, Pin

class Max7219:
    DECODE_MODE, INTENSITY, SCAN_LIMIT, SHUTDOWN = 0x09, 0x0A, 0x0B, 0x0C

    def __init__(self, spi, cs, n_modules=4):
        self.spi, self.cs, self.n = spi, cs, n_modules
        cs.init(Pin.OUT, value=1)
        self.write_all(self.SHUTDOWN, 0x01)     # mode normal
        self.write_all(self.SCAN_LIMIT, 0x07)   # 8 chiffres
        self.write_all(self.DECODE_MODE, 0x00)  # colonnes brutes

    def write_all(self, reg, val):
        self.cs(0)
        for _ in range(self.n):
            self.spi.write(bytes((reg, val)))
        self.cs(1)

    def brightness(self, level):                # 0 a 15
        self.write_all(self.INTENSITY, level & 0x0F)
```

## 7 bis. Empreinte mémoire et architecture asynchrone

Contrainte : le STM32L152RE ne dispose que de 80 Ko de RAM ; après démarrage de MicroPython, le tas disponible se réduit à une fraction de cette valeur. Les règles suivantes s'imposent :

1. Geler les modules dans le firmware (fichiers déclarés dans `manifest.py`, compilation en bytecode figé) : le code des bibliothèques réside alors en flash et ne consomme plus de tas RAM à l'import. À défaut, compiler les fichiers en `.mpy` avec `mpy-cross` avant dépôt.
2. Ne jamais allouer de mémoire dans les routines d'interruption : les ISR (fronts DCF77, timer) se limitent à horodater et à réveiller une tâche.
3. Nettoyer régulièrement avec `gc.collect()` et surveiller `gc.mem_free()` ; limiter les chaînes de caractères formatées à l'affichage (une seule par seconde au maximum).
4. Taux de rafraîchissement faible : 4 à 8 mises à jour de l'affichage par seconde suffisent, ce qui laisse le processeur dormant la quasi-totalité du temps.

Architecture en tâches asynchrones (`asyncio` intégré à MicroPython) : trois coroutines coopératives suffisent, le décodage DCF77 demeurant piloté par interruptions.

```python
import asyncio, gc
import dcf77, max7219
from machine import Pin, RTC

rtc = RTC()
flag = asyncio.ThreadSafeFlag()          # pont ISR vers asyncio

def irq_dcf77(p):                        # ISR minimale, aucune allocation
    flag.set()

async def tache_affichage():
    while True:
        afficher_heure(rtc.datetime())
        await asyncio.sleep_ms(250)      # 4 rafraichissements par seconde

async def tache_synchronisation():
    while True:
        await flag.wait()                # reveillee par chaque front
        if dcf.trame_valide():
            rtc.datetime(dcf.get_datetime())

async def tache_batterie():
    while True:
        surveiller_batterie()            # seuils 10,8 V / 10,5 V
        await asyncio.sleep(60)

async def main():
    asyncio.create_task(tache_affichage())
    asyncio.create_task(tache_batterie())
    await tache_synchronisation()

gc.collect()
asyncio.run(main())
```

Le surcoût mémoire de `asyncio` est de l'ordre de quelques kilo-octets pour trois tâches : acceptable sur cette carte à condition de geler les modules. Si le tas devient critique, le repli est une super-boucle classique (`while True` avec `time.sleep_ms`), l'interruption DCF77 restant alors le seul mécanisme d'événement.

Machine à états de synchronisation :

```mermaid
stateDiagram-v2
  [*] --> Premiere_acquisition
  Premiere_acquisition --> Validation : 59 bits recus
  Validation --> Reglage : 2 trames concordantes
  Validation --> Premiere_acquisition : trame invalide, nouvelle minute
  Reglage --> Resynchro_continue : RTC mis a jour
  Resynchro_continue --> Validation : nouvelle minute recue
  Resynchro_continue --> Resynchro_continue : RTC conserve, deux-points clignotent
```

## 8. Points de vigilance

- RAM : le STM32L152RE ne dispose que de 80 Ko ; geler les modules dans le firmware, proscrire les allocations dans les ISR et surveiller `gc.mem_free()` dès la maquette (voir section 7 bis).
- Échauffement du 7805 : c'est le principal point de conception après le choix du linéaire ; prévoir le dissipateur dès la maquette et brider la luminosité des matrices dans le micrologiciel.
- Bruit : le récepteur DCF77 reste sensible ; le tester d'abord à l'écart des LED et qualifier la réception sur 24 h avant d'intégrer le boîtier ; conserver le filtre RC sur son alimentation.
- MicroPython : la configuration officielle de la carte utilise déjà le LSE pour le RTC ; respecter les broches réservées (PA2/PA3 pour le REPL UART2) et les broches du projet (PA0, PA1, PA4, PA5, PA7, PC1).
- VIH du MAX7219 : raccorder les signaux SPI 3,3 V uniquement à des matrices alimentées par la diode série (≈ 4,3 V), jamais à un rail 5 V direct ; le réguler au banc si l'intensité lumineuse varie trop avec la diode utilisée.
- LSE : le cristal X2 étant déjà monté, vérifier seulement dans le REPL que le RTC l'utilise bien comme source (voir section 5) ; le reste, condensateurs de charge compris, est déjà câblé en usine.
- USB : ne pas alimenter la Nucleo simultanément par USB et par le 5 V externe sans avoir débranché l'un des deux.
- Décharge profonde : sans coupure sous 10,8 V, une batterie plomb est irrémédiablement endommagée.
- Heure d'été : ne pas coder le basculement soi-même, utiliser le drapeau CEST de la trame après validation.
