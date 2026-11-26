"""Original procedural sets for the Roman concrete story."""
import math
import random

import bpy


def build_roman(environment, solid, material, lighting):
    rng = random.Random(19)
    cutaway = environment == "roman-cutaway"
    laboratory = environment == "roman-test"
    sand = material("Warm limestone", (0.64, 0.39, 0.20))
    mortar = material("Pale rough mortar", (0.62, 0.56, 0.46), roughness=0.83)
    lime = material("White lime clast", (0.94, 0.86, 0.63), roughness=0.65)
    terracotta = material("Red terracotta", (0.47, 0.125, 0.062))
    dark = material("Volcanic ash", (0.092, 0.08, 0.073), roughness=0.99)
    teal = material("Cold slate", (0.045, 0.24, 0.27))
    water = material("Illustrated blue water", (0.045, 0.47, 0.75), metallic=0.28, roughness=0.2)
    solid("cube", "Set floor", (0, 0, -0.14), (12, 12, 0.14), teal if laboratory else sand, 0.05)

    if laboratory:
        solid("cube", "Lab backdrop", (0, 4.0, 2.25), (9, 0.15, 2.6), teal, 0.08)
        for x in (-3, -1.5, 0, 1.5, 3):
            solid("cube", "Panel seam", (x, 3.82, 2.3), (0.024, 0.02, 2.4), dark)
        for z in (0.95, 2.65):
            solid("cube", "Test bench rail", (0, 3.75, z), (4, 0.07, 0.035), mortar, 0.02)
    elif cutaway:
        solid("cube", "Section wall", (0, 4.0, 2.25), (9, 0.3, 2.6), dark, 0.08)
        for i in range(18):
            x, z = rng.uniform(-4, 4), rng.uniform(0.2, 4.1)
            radius = rng.uniform(0.07, 0.23)
            solid("sphere", "Embedded aggregate", (x, 3.72, z), (radius, .07, radius * .68),
                  lime if i % 5 == 0 else sand)
    else:
        sky = material("Courtyard sky backdrop", (0.15, 0.36, 0.49))
        solid("cube", "Courtyard backdrop", (0, 5.1, 3), (10, 0.14, 4), sky)
        for row in range(6):
            for col in range(-5, 6):
                loc = (col * 0.85 + (row % 2) * 0.42, 3.7, row * 0.47 + 0.22)
                brick = solid("cube", "Roman masonry", loc, (0.40, 0.31, 0.21),
                              terracotta if (row + col) % 4 == 0 else sand, 0.06)
                brick.rotation_euler.y = rng.uniform(-0.04, 0.04)
        for x in (-3.1, 3.1):
            solid("cylinder", "Masonry column", (x, 3.28, 1.55), (0.32, 0.32, 1.45), mortar)
            for height in (0.13, 2.99):
                solid("cube", "Column capital", (x, 3.28, height), (0.48, 0.48, 0.12), lime, 0.045)
        for x, y in ((-2.1, 1.3), (2.65, 1.7), (-2.75, 2.4)):
            solid("sphere", "Clay storage jar", (x, y, 0.46), (0.29, 0.29, 0.45), terracotta)
            solid("cylinder", "Jar neck", (x, y, 0.83), (0.13, 0.13, 0.108), terracotta, 0.027)
            solid("cylinder", "Jar rim", (x, y, 0.94), (0.18, 0.18, 0.035), lime, 0.018)

    block_z = 1.43 if cutaway else 1.31
    solid("cube", "Specimen stand", (0.85, 0.25, 0.45), (0.68, 0.5, 0.44),
          teal if not laboratory else mortar, 0.10)
    halves = [solid("cube", "Fractured mortar", (0.85 + side * 0.29, 0.25, block_z),
                    (0.28, 0.35, 0.30), mortar, 0.045) for side in (-1, 1)]
    clasts = [solid("sphere", "Embedded lime clast",
                    (0.85 + side * (0.12 + i * 0.12), -0.101, block_z + offset),
                    (0.054, 0.033, 0.051), lime)
              for side in (-1, 1) for i, offset in enumerate((-0.14, 0.14, -0.02))]
    crystals = [solid("sphere", "Crack mineral", (0.85, -0.116, block_z + (i - 3) * 0.074),
                      (0.054, 0.037, 0.061), lime) for i in range(7)]
    droplets = [solid("sphere", "Water droplet", (0.87, -0.16, 2.18), (0.038, 0.031, 0.077),
                      water) for _ in range(3)]
    dry_mix = [
        solid("sphere", "Mixing grains", (0.85, 0.1, 1.24), (0.16, 0.12, 0.065), color)
        for color in (lime, dark)
    ]
    basin = solid("cylinder", "Terracotta mixing basin", (0.85, 0.25, 1.03),
                  (0.63, 0.48, 0.13), terracotta, 0.055)
    if laboratory:
        solid("cube", "Water catch tray", (0.86, -0.04, 0.96), (0.53, 0.44, 0.08), teal, 0.035)
        solid("cylinder", "Water inlet", (0.87, -0.11, 2.18), (0.10, 0.10, 0.12), mortar, 0.02)
    key = (0.70, 0.85, 1) if laboratory else (1, 0.76, 0.46)
    lighting("Key", (-2, -4.2, 5.4), key, 990, 4.6, (0, 0, 1))
    lighting("Rim", (2.8, 2.1, 4), (0.38, 0.69, 1), 690, 3.0, (0, 0, 1))
    return halves, clasts, crystals, droplets, dry_mix, basin


def animate_roman(state, action, progress, seconds):
    halves, clasts, crystals, droplets, dry_mix, basin = state
    mixing = action == "mix"
    for item in (*halves, *clasts):
        item.hide_render = mixing
    basin.hide_render = not mixing
    for index, item in enumerate(dry_mix):
        item.hide_render = not mixing
        angle = index * math.pi + progress * 8
        item.location = (0.85 + math.cos(angle) * (0.22 - 0.12 * progress),
                         0.25 + math.sin(angle) * 0.23, 1.18 + 0.10 * math.sin(progress * math.pi))
    filling = action in ("grow", "seal")
    for index, item in enumerate(crystals):
        size = max(0.001, min(1.0, progress * 1.6 - index * 0.085))
        item.hide_render = not filling
        item.scale = (size, size, size)
    for index, item in enumerate(droplets):
        phase = (seconds * 1.4 + index * 0.32) % 1
        item.location.z = 2.17 - phase * 1.12
        item.hide_render = not filling or (action == "seal" and progress > 0.67)
