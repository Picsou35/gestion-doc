# -*- coding: utf-8 -*-
"""
Génère fond_satellite.png : image de fond discrète (dégradé bleu nuit,
étoiles, satellite stylisé) écrite en pur Python (zlib + struct, donc
aucun paquet externe). Lancement :  python generer_fond.py
"""

import os
import random
import struct
import zlib

LARGEUR, HAUTEUR = 1200, 675
DOSSIER = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(DOSSIER, "fond_satellite.png")


def hex_rgb(code):
    code = code.lstrip("#")
    return tuple(int(code[i:i + 2], 16) for i in (0, 2, 4))


def melanger(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def creer_image():
    haut = hex_rgb("#0b1e3a")     # bleu nuit en haut
    bas = hex_rgb("#16345e")      # un peu plus clair en bas
    pixels = [[melanger(haut, bas, y / (HAUTEUR - 1)) for x in range(LARGEUR)]
              for y in range(HAUTEUR)]

    rng = random.Random(42)
    # Étoiles discrètes.
    for _ in range(220):
        x, y = rng.randrange(LARGEUR), rng.randrange(HAUTEUR)
        v = rng.randrange(120, 210)
        pixels[y][x] = (v, v, min(255, v + 20))

    def rect(x0, y0, x1, y1, coul):
        for y in range(max(0, y0), min(HAUTEUR, y1)):
            for x in range(max(0, x0), min(LARGEUR, x1)):
                pixels[y][x] = coul

    def ligne(x0, y0, x1, y1, coul):
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            if 0 <= x0 < LARGEUR and 0 <= y0 < HAUTEUR:
                pixels[y0][x0] = coul
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    # Satellite stylisé, à droite, tons assourdis.
    cx, cy = 950, 200
    panneau = hex_rgb("#274b7a")
    panneau_ligne = hex_rgb("#33598c")
    coque = hex_rgb("#8fa8cf")
    coque_ombre = hex_rgb("#5d739a")
    antenne = hex_rgb("#8fa8cf")
    # Panneaux solaires.
    rect(cx - 190, cy - 22, cx - 30, cy + 22, panneau)
    rect(cx + 30, cy - 22, cx + 190, cy + 22, panneau)
    for i in range(1, 8):
        x = cx - 190 + i * 20
        ligne(x, cy - 22, x, cy + 22, panneau_ligne)
        x = cx + 30 + i * 20
        ligne(x, cy - 22, x, cy + 22, panneau_ligne)
    ligne(cx - 190, cy, cx - 30, cy, panneau_ligne)
    ligne(cx + 30, cy, cx + 190, cy, panneau_ligne)
    # Corps.
    rect(cx - 28, cy - 34, cx + 28, cy + 34, coque)
    rect(cx - 28, cy + 10, cx + 28, cy + 34, coque_ombre)
    # Antenne + parabole.
    ligne(cx, cy - 34, cx, cy - 70, antenne)
    for a in range(-3, 4):
        ligne(cx + a * 4, cy - 70, cx, cy - 58, antenne)
    ligne(cx, cy + 34, cx, cy + 58, antenne)
    return pixels


def ecrire_png(chemin, pixels):
    brut = b"".join(
        b"\x00" + b"".join(bytes(p) for p in ligne) for ligne in pixels)
    def bloc(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + bloc(b"IHDR", struct.pack(">IIBBBBB", LARGEUR, HAUTEUR, 8, 2, 0, 0, 0))
           + bloc(b"IDAT", zlib.compress(brut, 9))
           + bloc(b"IEND", b""))
    with open(chemin, "wb") as f:
        f.write(png)


if __name__ == "__main__":
    ecrire_png(SORTIE, creer_image())
    print("Image de fond écrite :", SORTIE)
