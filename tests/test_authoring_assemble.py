"""Assembling portrait layers from a small set of pieces drawn here."""

import contextlib
import io
import json
import math
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from authoring import assemble, images, parallax
from authoring.model import Runtime

W, H = 640, 860
PAPER, SKIN, INK, CLOTH = (250, 240, 226), (244, 214, 194), (44, 34, 32), (70, 84, 130)
WHITE, IRIS, PUPIL, LIP, MOUTH = (238, 236, 240), (70, 96, 150), (30, 34, 52), (206, 120, 108), (110, 46, 44)
HAIR, WANTED, GREEN = (134, 98, 74), (112, 72, 50), (2, 250, 2)
KEY = {"face": (255, 255, 0), "ear": (255, 0, 255), "neck": (255, 128, 0), "dress": (110, 0, 130),
       "white": (0, 255, 255), "iris": (0, 0, 255), "brow": (0, 0, 0), "upper": (255, 0, 0), "lower": (150, 0, 0),
       "nose": (0, 255, 0), "paper": (255, 255, 255)}
EYES = ((240, 320), (420, 320))
LIPS = (345, 460)


def ellipse(cx, cy, rx, ry, top=-1, bottom=H):
    """The columns of an ellipse in a row, cut off above top and below bottom."""
    def row(y):
        t = 1 - ((y - cy) / ry) ** 2
        return (cx - rx * math.sqrt(t), cx + rx * math.sqrt(t)) if t > 0 and top <= y < bottom else None
    return row


def outline(points):
    """The columns between a left and a right edge given as (y, left, right)."""
    def row(y):
        for (y0, a0, b0), (y1, a1, b1) in zip(points, points[1:]):
            if y0 <= y < y1:
                t = (y - y0) / (y1 - y0)
                return a0 + (a1 - a0) * t, b0 + (b1 - b0) * t
        return None
    return row


class Canvas:
    """Rows of flat shapes. Every colour carries the same faint grain, as paper does."""

    def __init__(self, colour, grain=2, base=None):
        self.grain, self.tiles, self.pixels = grain, {}, bytearray(base.pixels if base else 4 * W * H)
        if base is None:
            self.draw(lambda y: (0, W), colour)

    def draw(self, shape, colour, grow=0, grain=None):
        grain = self.grain if grain is None else grain
        if (colour, grain) not in self.tiles:
            rng = random.Random(7)
            self.tiles[colour, grain] = b"".join(
                bytes([*(min(255, max(0, c + v)) for c in colour), 255])
                for v in (rng.randint(-grain, grain) for _ in range(W + 211)))
        tile = self.tiles[colour, grain]
        for y in range(H):
            rows = [r for r in (shape(y - d) for d in ({-grow, 0, grow} if grow else {0})) if r]
            if not rows:
                continue
            x0 = max(0, math.ceil(min(r[0] for r in rows) - grow))
            x1 = min(W, math.ceil(max(r[1] for r in rows) + grow))
            shift = 4 * (y * 53 % 211)
            if x1 > x0:
                self.pixels[4 * (y * W + x0):4 * (y * W + x1)] = tile[shift:shift + 4 * (x1 - x0)]
        return self

    def picture(self):
        return W, H, bytes(self.pixels)


FACE = ellipse(330, 330, 170, 210)
EAR = ellipse(160, 350, 34, 56)
NECK = outline([(440, 250, 400), (640, 250, 400), (700, 120, 520), (H, 60, 580)])
DRESS = outline([(720, 80, 570), (H, 40, 610)])
NOSE = ellipse(350, 396, 12, 14)


def body(paint, skin=SKIN):
    paint.draw(NECK, INK, 3).draw(NECK, skin).draw(DRESS, INK, 3).draw(DRESS, CLOTH)
    paint.draw(EAR, INK, 3).draw(EAR, skin).draw(FACE, INK, 3).draw(FACE, skin)
    for x, y in EYES:
        paint.draw(ellipse(x, y - 66, 44, 7), INK)
    return paint.draw(ellipse(350, 404, 10, 3), (190, 140, 124))


def open_eyes(paint, tall=False):
    for x, y in EYES:
        paint.draw(ellipse(x, y - 5, 47, 40 if tall else 23, bottom=y), INK)
        lid = ellipse(x, y, 42, 34 if tall else 19)
        paint.draw(lid, WHITE)
        for radius, colour in ((22, (34, 44, 74)), (19, IRIS), (7, PUPIL)):
            disc = ellipse(x, y - 2, radius, 1.4 * radius) if tall else ellipse(x, y - 5, radius, radius)
            paint.draw(lambda y, a=lid, b=disc: a(y) and b(y) and (max(a(y)[0], b(y)[0]), min(a(y)[1], b(y)[1])), colour)
    return paint


def shut_eyes(paint, up):
    for x, y in EYES:
        paint.draw(ellipse(x, y + (14 if up else -6), 42, 22, *((-1, y) if up else (y + 6, H))), INK)
    return paint


def lips(paint, wide=46, gap=0, colour=LIP):
    x, y = LIPS
    paint.draw(ellipse(x, y - 1, wide, 12 + gap / 2, bottom=y), colour)
    paint.draw(ellipse(x, y - 1, wide, 17 + gap, top=y), colour)
    paint.draw(ellipse(x, y, wide + 4, 2), INK)  # up to the corners
    return paint.draw(ellipse(x, y + gap / 3, wide - 9, gap), MOUTH) if gap else paint


def colour_map(tall=False):
    paint = Canvas(KEY["paper"], 0)
    paint.draw(NECK, KEY["neck"]).draw(DRESS, KEY["dress"]).draw(EAR, KEY["ear"]).draw(FACE, KEY["face"])
    for x, y in EYES:
        lid, disc = ellipse(x, y, 42, 34 if tall else 19), ellipse(x, y - 2, 22, 31) if tall else ellipse(x, y - 5, 22, 22)
        paint.draw(ellipse(x, y - 66, 44, 7), KEY["brow"]).draw(lid, KEY["white"])
        paint.draw(lambda y, a=lid, b=disc: a(y) and b(y) and (max(a(y)[0], b(y)[0]), min(a(y)[1], b(y)[1])), KEY["iris"])
    x, y = LIPS
    paint.draw(ellipse(x, y - 1, 46, 12, bottom=y), KEY["upper"]).draw(ellipse(x, y - 1, 46, 17, top=y), KEY["lower"])
    return paint.draw(NOSE, KEY["nose"])


BACK = outline([(90, 300, 360), (140, 170, 490), (330, 100, 550), (690, 110, 545)])
CROWN = outline([(76, 290, 370), (130, 160, 500), (200, 118, 545), (300, 110, 550), (302, 110, 180)])
FRINGE = ellipse(330, 330, 152, 150)
LOCKS = {"lockL": outline([(150, 196, 226), (330, 150, 186), (560, 176, 206), (640, 190, 194)]),
         "lockR": outline([(150, 436, 466), (330, 478, 514), (560, 452, 482), (640, 466, 470)])}


def hair(paint, name, colour, shine=None):
    def strands(paint, shape):
        paint.draw(shape, INK, 2).draw(shape, colour, grain=22)
        return paint.draw(lambda y: shape(y) if 130 <= y < 190 else None, shine, grain=3) if shine else paint
    if name == "back":
        return strands(paint, BACK)
    if name == "crown":
        whole = strands(Canvas((0, 0, 0), base=paint), CROWN)
        for y in range(H):  # leave the forehead free
            gap = FRINGE(y)
            if gap:
                a, b = (4 * (y * W + int(v)) for v in gap)
                whole.pixels[a:b] = paint.pixels[a:b]
        return whole
    return strands(paint, LOCKS[name])


def draw_pieces(skin=SKIN, colour=HAIR, wanted=WANTED, lip=LIP, tall=False, shine=None, wide=40, shade=None):
    bare = body(Canvas(PAPER), skin)

    def open_face(*mouth):
        return lips(open_eyes(Canvas(PAPER, base=bare), tall), *mouth, colour=lip)

    def shut_face(up, *mouth):
        return lips(shut_eyes(Canvas(PAPER, base=bare), up), *mouth, colour=lip)
    faces = {"body": open_face(), "alt": shut_face(False, wide, 24), "joy": shut_face(True), "m_e": open_face(48, 14),
             "m_i": open_face(52, 8), "m_o": open_face(28, 18)}
    concept = hair(Canvas(PAPER), "back", wanted, shine)
    figure, paper = faces["body"].pixels, Canvas(PAPER).pixels
    for i in range(0, len(figure), 4):
        if figure[i:i + 3] != paper[i:i + 3]:
            concept.pixels[i:i + 4] = figure[i:i + 4]
    if shade:
        concept.draw(lambda y: FACE(y) if y < 270 else None, shade)
    for name in ("lockR", "lockL", "crown"):
        concept = hair(concept, name, wanted, shine)
    faces.update({name: hair(Canvas(GREEN, 0), name, colour, shine) for name in assemble.HAIR}, concept=concept, segb=colour_map(tall))
    return {name: paint.picture() for name, paint in faces.items()}


def layer(made, name):
    """A layer on the whole canvas."""
    box, rgba = next((box, rgba) for one, box, rgba in made.layers if one == name)
    return images.place(box[2], box[3], rgba, W, H, box[0], box[1])


def at(pixels, x, y):
    return tuple(pixels[4 * (y * W + x):4 * (y * W + x) + 4])


def mean(pixels, places):
    seen = [p for p in (at(pixels, x, y) for x, y in places) if p[3] > 250]
    return [sum(p[c] for p in seen) / len(seen) for c in range(3)]


class AssembleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        cls.pieces = draw_pieces()
        cls.made = assemble.assemble(cls.rt, cls.pieces)

    def near(self, colour, other, delta=8):
        for a, b in zip(colour, other):
            self.assertAlmostEqual(a, b, delta=delta, msg=(colour, other))

    def test_the_face_is_measured_where_it_was_drawn(self):
        stats = self.made.stats
        for eye, (x, y) in zip(stats["eyes"], EYES):
            self.near((eye["cx"], eye["cy"], eye["r"]), (x, y - 5, 22), 1.5)
        for key, half, below in (("M", 50, 16), ("A", 44, 40), ("E", 52, 30), ("I", 56, 24), ("O", 32, 34)):
            x0, y0, x1, y1 = stats["mouths"][key]
            self.near((x0, x1, y1), (LIPS[0] - half, LIPS[0] + half, LIPS[1] + below), 6)
            self.assertLess(y0, LIPS[1] - 8)
        self.near(stats["head"], (160, 120, 500, 540), 5)
        self.near(stats["ear"][:2], (126, 294), 5)
        self.assertAlmostEqual(stats["dressTop"], 720, delta=5)
        self.assertEqual((self.made.report["notes"], self.made.report["ear"]), ([], "left"))
        self.assertEqual(self.made.report["pieces"], {"back": 1, "crown": 1, "lockL": 1, "lockR": 1})
        self.assertEqual({tuple(f["shift"]) for f in self.made.report["fit"].values()}, {(0, 0)})

    def test_layers_stack_up_to_the_drawing(self):
        names = [name for name, _, _ in self.made.layers]
        self.assertEqual(names, ["paper", "back", "neck", "chin", "dress", "ear", "face", "nose", "sockR", "sockL", "mA", "mE",
                                 "mI", "mO", "lipLower", "lipUpper", "whiteL", "irisL", "lashL", "closedL", "joyL", "whiteR",
                                 "irisR", "lashR", "closedR", "joyR", "browL", "browR", "lockR", "lockL", "crown"])
        # Nothing of the face changes; below the hairline and the jaw lie the added shadows.
        drawn, bald = self.pieces["body"][2], self.made.bald
        off = [max(abs(a - b) for a, b in zip(at(drawn, x, y), at(bald, x, y)))
               for y in range(260, 490, 2) for x in range(240, 440, 2)]
        self.assertLess(sum(off) / len(off), 2.5)
        self.assertLess(sum(v > 40 for v in off) / len(off), .01)

    def test_hidden_parts_are_finished(self):
        face, neck, socket = (layer(self.made, name) for name in ("face", "neck", "sockL"))
        for x, y in ((EYES[0][0], EYES[0][1]), (EYES[1][0], 254), LIPS):  # eye, brow and lips are gone from the skin
            self.near(at(face, x, y), (*SKIN, 255))
        self.near(at(socket, *EYES[0]), (*SKIN, 255))
        self.near(at(neck, 330, 520), (*SKIN, 255))                      # the neck goes on behind the jaw
        self.assertEqual(at(neck, 330, 380)[3], 0)
        iris, white = layer(self.made, "irisL"), layer(self.made, "whiteL")
        x, y = EYES[0]
        for turn in range(12):                                           # the whole disc, also under the lid
            u, v = x + 19 * math.cos(turn * math.pi / 6), y - 5 + 19 * math.sin(turn * math.pi / 6)
            self.assertEqual(at(iris, round(u), round(v))[3], 255)
            self.assertLess(assemble_light(at(iris, round(u), round(v))), 130)
        self.near(at(white, x, y), (*WHITE, 255), 14)                    # and the white behind it
        lower = layer(self.made, "lipLower")
        self.near(at(lower, LIPS[0], LIPS[1]), (*LIP, 255), 30)          # the lip goes on under the seam

    def test_hair_loses_the_green_and_takes_the_colour_of_the_concept(self):
        for name in assemble.HAIR:
            pixels = layer(self.made, name)
            solid = [at(pixels, x, y) for y in range(80, 690, 5) for x in range(90, 560, 5) if at(pixels, x, y)[3] > 20]
            self.assertGreater(len(solid), 100)
            self.assertFalse([p for p in solid if p[1] > max(p[0], p[2])], name)
        lock = layer(self.made, "lockL")
        self.near(mean(lock, [(x, y) for y in range(420, 540, 3) for x in range(172, 186, 3)]), WANTED, 6)
        self.near(self.made.report["values"]["hair_green"], [(WANTED[1] - WANTED[2]) / (WANTED[0] - WANTED[2])], .05)

    def test_hair_dyed_towards_the_tips_keeps_its_two_colours(self):
        w, h, rgba = self.pieces["concept"]
        dyed, tips = bytearray(rgba), (WANTED[0] + 26, WANTED[1] - 6, WANTED[2] - 20)
        for i in range(4 * w * 400, len(dyed), 4):
            if all(abs(dyed[i + c] - WANTED[c]) <= 24 for c in range(3)):
                for c in range(3):
                    dyed[i + c] = min(255, max(0, dyed[i + c] + tips[c] - WANTED[c]))
        lock = layer(assemble.assemble(self.rt, dict(self.pieces, concept=(w, h, bytes(dyed)))), "lockL")
        roots, ends = (mean(lock, [(x, y) for y in range(*rows, 3) for x in range(a, a + 12, 3)])
                       for rows, a in (((230, 300), 160), ((500, 570), 180)))
        self.assertGreater((ends[0] - ends[2]) - (roots[0] - roots[2]), 24)  # 46 more is drawn
        self.near(ends, tips, 12)

    def test_a_mirrored_picture_gives_mirrored_layers(self):
        flipped = {assemble.twin(name): (w, h, assemble.mirrored(w, rgba)) for name, (w, h, rgba) in self.pieces.items()}
        hand = {"cut": {"ear": [[130, 340, 150, 352]]}, "solid": {"lockL": [[150, 400, 200, 420]]},
                "strands": [[[[300, 190], [280, 230], [240, 260]], [[306, 192], [286, 232], [240, 262]]]],
                "erase": [{"layer": "crown", "box": [120, 220, 150, 240], "fade": 9}], "values": {"tips_below": 440, "split": 331}}

        def turn(b):
            return [W - b[2], b[1], W - b[0], b[3]]
        other = {"cut": {"ear": [turn(hand["cut"]["ear"][0])]}, "solid": {"lockR": [turn(hand["solid"]["lockL"][0])]},
                 "strands": [[[[W - 1 - x, y] for x, y in line] for line in hand["strands"][0]]],
                 "erase": [{"layer": "crown", "box": turn([120, 220, 150, 240]), "fade": -9}],
                 "values": {"tips_below": 440, "split": W - 331}}
        made, twin = assemble.assemble(self.rt, self.pieces, hand), assemble.assemble(self.rt, flipped, other)
        self.assertEqual(twin.report["ear"], "right")
        self.assertIn("fly", [name for name, _, _ in made.layers])
        for (name, (x, y, w, h), rgba), (other_name, box, seen) in zip(made.layers, twin.layers):
            self.assertEqual((other_name, box), (assemble.twin(name), [W - x - w, y, w, h]))
            self.assertEqual(assemble.mirrored(w, seen), rgba, name)
        self.assertEqual(twin.stats["ear"], turn(made.stats["ear"]))
        self.assertEqual([eye["cx"] for eye in twin.stats["eyes"]], [W - eye["cx"] for eye in reversed(made.stats["eyes"])])
        self.assertEqual(made.report["values"]["split"], [331])
        self.assertEqual(twin.report["values"]["split"], [W - 331])
        self.assertEqual(twin.report["values"]["mouth_box"], turn(made.report["values"]["mouth_box"]))
        # What the settings asked for happened.
        self.assertEqual((at(layer(made, "ear"), 140, 346)[3], at(layer(self.made, "ear"), 140, 346)[3]), (0, 255))
        crown, before = layer(made, "crown"), layer(self.made, "crown")
        self.assertEqual((at(crown, 120, 230)[3], at(crown, 140, 230)[3], at(before, 140, 230)[3]), (255, 0, 255))

    def test_green_paint_inside_a_strand_is_restored_where_told(self):
        w, h, rgba = self.pieces["lockR"]
        spoiled = bytearray(rgba)
        for y in range(440, 470):
            for x in range(474, 488):
                i = 4 * (y * W + x)
                spoiled[i:i + 3] = bytes(int(.3 * a + .7 * b) for a, b in zip(rgba[i:i + 3], GREEN))
        pieces = dict(self.pieces, lockR=(w, h, bytes(spoiled)))
        plain = layer(assemble.assemble(self.rt, pieces), "lockR")
        told = layer(assemble.assemble(self.rt, pieces, {"solid": {"lockR": [[470, 436, 492, 474]]}, "values": {"root_line": 320}}),
                     "lockR")
        self.assertLess(at(plain, 481, 455)[3], 120)
        self.assertEqual(at(told, 481, 455)[3], 255)
        self.assertLessEqual(at(told, 481, 455)[1], at(told, 481, 455)[0])
        # Above the root line a strand is only kept below the crown.
        self.assertEqual([at(told, 494, y)[3] for y in (250, 312, 330)], [255, 0, 255])
        self.assertEqual(at(plain, 494, 312)[3], 255)

    def test_brown_skin_and_black_hair(self):
        skin, black = (188, 142, 110), (44, 44, 50)
        made = assemble.assemble(self.rt, draw_pieces(skin, (60, 58, 62), black))
        for key, half in (("A", 44), ("E", 52), ("I", 56), ("O", 32)):
            x0, _, x1, _ = made.stats["mouths"][key]
            self.near((x0, x1), (LIPS[0] - half, LIPS[0] + half), 6)
        self.near(at(layer(made, "face"), *LIPS), (*skin, 255))
        self.near(mean(layer(made, "lockR"), [(x, y) for y in range(420, 540, 3) for x in range(474, 484, 3)]), black, 7)

    def test_what_only_shows_on_brown_skin(self):
        skin, lip, black, shine = (236, 174, 124), (231, 152, 118), (62, 52, 47), (118, 108, 101)
        pieces = draw_pieces(skin, (66, 62, 64), black, lip)

        def draw(name, *shapes):
            paint = Canvas(PAPER)
            paint.pixels[:] = pieces[name][2]
            for shape, colour in shapes:
                paint.draw(shape, colour)
            pieces[name] = paint.picture()
        light = outline([(110, 220, 280), (165, 220, 280)])
        draw("crown", (light, (126, 122, 124)))
        shadow, parting = outline([(540, 256, 394), (612, 256, 394)]), outline([(80, 320, 352), (176, 320, 352)])
        draw("concept", (light, shine), (parting, skin), (shadow, tuple(round(v * r) for v, r in zip(skin, (.87, .79, .71)))))
        # A softly drawn outline has paper in it.
        draw("body", (outline([(521, 250, 255), (660, 250, 255)]), (214, 196, 182)))
        made = assemble.assemble(self.rt, pieces)
        self.assertEqual(made.report["notes"], [])
        # Skin at the parting of the concept does not get into the light on black hair.
        self.near(mean(layer(made, "crown"), [(x, y) for y in range(125, 155, 3) for x in range(232, 270, 3)]), shine, 12)
        # Lips no warmer than the skin are whole, up to the corners.
        for name, half, low in (("mA", 28, 37), ("mE", 34, 28), ("mI", 38, 22), ("mO", 18, 32)):
            mouth = layer(made, name)
            for x, y in ((LIPS[0], LIPS[1] + low), (LIPS[0] - half, LIPS[1] + 8), (LIPS[0] + half, LIPS[1] + 8)):
                self.assertGreater(at(mouth, x, y)[3], 110, (name, x, y))
        # The neck behind the jaw is skin, not a mixture with the paper beside it, and its shadow is that of the concept.
        self.near(at(layer(made, "neck"), 258, 505), (*skin, 255), 12)
        self.near([100 * v for v in made.report["values"]["jaw_shade"]], (13, 21, 29), 1)

    def test_the_shadow_under_the_jaw_ends_where_the_concept_ends_it(self):
        share = (.88, .74, .72)

        def with_shadow(*shapes):
            pieces = draw_pieces()
            paint = Canvas(PAPER)
            paint.pixels[:] = pieces["concept"][2]
            for shape, shade in shapes:
                paint.draw(lambda y, s=shape: s(y) if y > 470 and not FACE(y) else
                           s(y) and FACE(y) and (max(s(y)[0], FACE(y)[1] + 4), s(y)[1]) if y > 470 else None,
                           tuple(round(v * r) for v, r in zip(SKIN, shade)))
            return dict(pieces, concept=paint.picture())
        # Level, 25 px below the chin: far less than the shadow the tool would paint by itself.
        made = assemble.assemble(self.rt, with_shadow((lambda y: (254, 396) if y < 565 else None, share)))
        self.near([100 * v for v in made.report["values"]["jaw_shade"]], [100 * (1 - v) for v in share], 2)
        chin, plain = layer(made, "chin"), layer(self.made, "chin")

        def end(pixels, x):
            return max(y for y in range(400, 800) if at(pixels, x, y)[3] > 40)
        self.assertEqual([abs(end(chin, x) - 565) < 8 for x in (300, 330, 360, 385)], [True] * 4)
        self.assertGreater(end(plain, 385), 585)

        # Beside the hair the neck is a little darker all the way down. That is no part of the shadow.
        made = assemble.assemble(self.rt, with_shadow(
            (lambda y: (254, 396) if y < 565 else None, share), (lambda y: (254, 300) if 565 <= y < 640 else None, (.87,) * 3),
            (lambda y: (254, 300) if y >= 640 else None, (.9,) * 3)))
        self.assertLess(max(abs(end(layer(made, "chin"), x) - 565) for x in (270, 300, 330, 360)), 14)

    def test_a_mouth_open_right_from_its_corners_keeps_them(self):
        paint = Canvas(PAPER)
        paint.pixels[:] = self.pieces["body"][2]
        x, y = LIPS
        paint.draw(ellipse(x, y, 76, 44), tuple(v - 14 for v in SKIN))  # the seam image generators leave
        paint.draw(ellipse(x, y, 50, 34), LIP)
        paint.draw(lambda v: (x - 46 + abs(v - y), x + 46 - abs(v - y)) if abs(v - y) < 23 else None, MOUTH)
        mouth = layer(assemble.assemble(self.rt, dict(self.pieces, alt=paint.picture())), "mA")
        for side in (-1, 1):
            rows = [v for v in range(y - 30, y + 30) if (p := at(mouth, x + side * 40, v))[3] > 250 and assemble_light(p) < 90]
            self.assertGreater(len(rows), 8)

    def test_teeth_of_an_open_mouth_are_a_picture_of_their_own(self):
        pieces, (x, y) = draw_pieces(), LIPS
        paint = Canvas(PAPER)
        paint.pixels[:] = pieces["alt"][2]
        inside = ellipse(x, y + 8, 31, 24)
        for left, right in ((-22, -8), (-6, 6), (8, 22)):  # three teeth with dark gaps
            paint.draw(lambda row, a=left, b=right: inside(row) and row < y - 3 + 4 and
                       (max(inside(row)[0], x + a), min(inside(row)[1], x + b)), (240, 236, 228))
        made = assemble.assemble(self.rt, dict(pieces, alt=paint.picture()))
        names = [name for name, _, _ in made.layers]
        self.assertEqual(names[names.index("mA") + 1], "tA")
        self.assertNotIn("tE", names)
        teeth = layer(made, "tA")
        self.near(at(teeth, x, y - 5), (240, 236, 228, 255), 8)
        self.assertEqual(at(teeth, x + 7, y - 5)[3], 255)                 # the gap goes with the row
        self.assertEqual((at(teeth, x, y + 14)[3], at(teeth, x, y - 24)[3]), (0, 0))  # neither the mouth nor the lip

    def test_an_iris_narrower_than_high_is_no_circle(self):
        pieces = draw_pieces()
        x, y = EYES[1]
        lid = ellipse(x, y, 42, 27)  # open far enough to show how high the iris is
        for name in ("body", "concept", "m_e", "m_i", "m_o"):
            paint = Canvas(PAPER)
            paint.pixels[:] = pieces[name][2]
            paint.draw(lid, WHITE)
            for radius, colour in ((19, (34, 44, 74)), (16, IRIS), (6, PUPIL)):
                disc = ellipse(x, y - 7, radius, 1.16 * radius)
                paint.draw(lambda row, b=disc: lid(row) and b(row) and (max(lid(row)[0], b(row)[0]), min(lid(row)[1], b(row)[1])), colour)
            pieces[name] = paint.picture()
        paint = Canvas(KEY["paper"], 0)
        paint.pixels[:] = pieces["segb"][2]
        # The map shows a round iris: only the drawn edge tells.
        pieces["segb"] = paint.draw(lid, KEY["white"]).draw(ellipse(x, y - 4, 20, 20), KEY["iris"]).picture()
        near, far = assemble.assemble(self.rt, pieces).stats["eyes"]
        self.assertNotIn("tall", near)
        self.assertTrue(18 <= far["r"] <= 20.5 and far.get("tall", 1) > 1.04, far)

    def test_high_irises_blond_shine_a_wide_mouth_and_a_pink_shadow(self):
        shine, rosy = (255, 246, 190), (232, 180, 166)
        made = assemble.assemble(self.rt, draw_pieces(colour=(214, 168, 108), wanted=(206, 160, 102), tall=True, shine=shine,
                                                      wide=78, shade=rosy))
        for eye, (x, y), side in zip(made.stats["eyes"], EYES, "LR"):
            self.near((eye["cx"], eye["cy"], eye["r"]), (x, y - 2, 22), 2)
            self.assertAlmostEqual(eye["tall"], 1.4, delta=.11)
            iris = layer(made, "iris" + side)
            self.near(at(iris, x, y + 20)[:3], IRIS, 25)  # a circle would end above
            self.near(at(iris, x, y - 24)[:3], IRIS, 60)
            self.assertEqual(at(iris, x + 26, y - 2)[3], 0)
        self.assertNotIn("tall", self.made.stats["eyes"][0])
        # The shine is far yellower than the rest of the hair and must not be taken for green.
        for name, places in (("crown", [(x, 160) for x in range(200, 460, 4)]), ("back", [(x, 160) for x in range(200, 460, 4)])):
            pixels = layer(made, name)
            self.assertTrue(all(at(pixels, *place)[3] == 255 for place in places))
            red, green, blue = mean(pixels, places)
            self.assertGreater(red, 245)
            self.assertGreater((green - blue) / (red - blue), .62)
        x0, _, x1, _ = made.stats["mouths"]["A"]
        self.near((x0, x1), (LIPS[0] - 82, LIPS[0] + 82), 6)
        self.near(at(layer(made, "mA"), LIPS[0] - 62, LIPS[1] + 8)[:3], MOUTH, 12)
        self.assertEqual(self.made.report["values"]["forehead_shade"], [.02, .06, .07])  # none in that concept
        self.near([100 * v for v in made.report["values"]["forehead_shade"]],
                  [100 * (1 - a / b) for a, b in zip(rosy, SKIN)], 1.5)

    def changed(self, name, *shapes, ground=PAPER):
        """A piece with more drawn on it."""
        paint = Canvas(ground)
        paint.pixels[:] = self.pieces[name][2]
        for shape, colour in shapes:
            paint.draw(shape, colour)
        return paint.picture()

    def test_an_iris_that_looks_aside_does_not_shine_through_the_lid(self):
        # A soft line on top of the lashes, neither as dark as they are nor as light as the skin.
        def under(lid, down, shape=None):
            return lambda v: lid(v) and lid(v - down) and (not shape and lid(v - down) or shape and shape(v) and (
                max(lid(v - down)[0], shape(v)[0]), min(lid(v - down)[1], shape(v)[1]))) or None
        shapes = []
        for x, y in EYES:
            lid = ellipse(x, y, 42, 19)
            shapes += [(lid, (128, 104, 92)), (under(lid, 3), INK), (under(lid, 7), WHITE)]
            shapes += [(under(lid, 7, ellipse(x, y - 5, r, r)), c) for r, c in ((22, (34, 44, 74)), (19, IRIS), (7, PUPIL))]
        made = assemble.assemble(self.rt, dict(self.pieces, body=self.changed("body", *shapes)))
        for side, (x, y) in zip("LR", EYES):
            lash = layer(made, "lash" + side)
            rows = {u: math.ceil(y - 19 * math.sqrt(1 - (u / 42) ** 2)) for u in (*range(-32, -13), *range(14, 33))}
            self.assertEqual({at(lash, x + u, v)[3] for u, top in rows.items() for v in range(top, top + 5)}, {255}, side)
            self.near(at(layer(made, "sock" + side), x, y - 16), (*SKIN, 255))  # the lid leaves no line when it moves

    def test_the_far_iris_is_as_large_as_the_near_one(self):
        # The white beside the nose lies in a shade nearly as dark as the iris.
        x, y = EYES[1]
        lid, iris = ellipse(x, y, 42, 19), ellipse(x, y - 5, 22, 22)
        shapes = [(lambda v: lid(v) and (lid(v)[0], (iris(v) or (x, x))[0]), (112, 104, 108))]
        near, far = assemble.assemble(self.rt, dict(self.pieces, body=self.changed("body", *shapes))).stats["eyes"]
        self.assertGreater(far["r"], .94 * near["r"])

    def test_pale_lips_without_a_line_keep_their_ends(self):
        x, y = LIPS
        shapes = [(ellipse(x, y - 1, 46, 12, bottom=y), LIP), (ellipse(x, y - 1, 46, 17, top=y), LIP),
                  (ellipse(x, y, 54, 4), SKIN), (ellipse(x, y, 45, 4), LIP), (ellipse(x, y, 18, 2), INK)]
        made = assemble.assemble(self.rt, dict(self.pieces, body=self.changed("body", *shapes)))
        upper = layer(made, "lipUpper")
        for off in (-32, -26, 26, 32):
            self.near(at(upper, x + off, y - 4), (*LIP, 255), 16)

    def test_a_strand_that_begins_beside_the_ear_lies_behind_it(self):
        shape = outline([(338, 150, 180), (560, 176, 206), (640, 190, 194)])
        lock = Canvas(GREEN, 0).draw(shape, INK, 2).draw(shape, HAIR, grain=22).picture()
        made = assemble.assemble(self.rt, dict(self.pieces, lockL=lock))
        names = [name for name, _, _ in made.layers]
        self.assertEqual(names.index("lockL") + 1, names.index("ear"))
        self.assertGreater(names.index("lockR"), names.index("browR"))
        with tempfile.TemporaryDirectory() as folder:
            made.write(Path(folder))
            source = json.loads((Path(folder) / "source.json").read_text())
            strands = {item["id"]: item for item in parallax.describe(source, Path(folder))["layers"] if item["id"][:4] == "lock"}
        self.assertGreater(strands["lockL"]["hang"][0], 370)  # held at the lobe of the ear
        self.assertLess(strands["lockR"]["hang"][0], 300)
        self.assertEqual([("lift" in strands[name]) for name in ("lockL", "lockR")], [False, True])

    def test_a_cheek_without_an_outline_ends_softly(self):
        shapes = [(lambda v: (FACE(v)[1] - 1, FACE(v)[1] + 5) if 350 < v < 450 else None, PAPER)]
        made = assemble.assemble(self.rt, dict(self.pieces, body=self.changed("body", *shapes)))
        face = layer(made, "face")
        for v in (370, 400, 430):
            edge = round(FACE(v)[1])
            row = [at(face, x, v) for x in range(edge - 8, edge + 4)]
            self.assertTrue([p for p in row if 30 < p[3] < 225], v)
            for p in row:
                if p[3] > 30:
                    self.near(p[:3], SKIN, 14)

    def test_a_raised_brow_leaves_nothing_behind(self):
        pieces = dict(self.pieces)
        for name, colour, low in (("segb", KEY["brow"], -51), ("body", INK, -46)):  # hairs stick out of the marked brow
            paint = Canvas(PAPER)
            paint.pixels[:] = pieces[name][2]
            for x, y in EYES:
                paint.draw(ellipse(x, y - 58, 40, 7), colour)
                for off in range(-20, 21, 10):
                    paint.draw(outline([(y - 58, x + off, x + off + 3), (y + low, x + off, x + off + 3)]), colour)
            pieces[name] = paint.picture()
        made = assemble.assemble(self.rt, pieces)
        for side, (x, y) in zip("LR", EYES):
            lash, brow = layer(made, "lash" + side), layer(made, "brow" + side)
            self.assertEqual(max(at(lash, u, v)[3] for v in range(y - 60, y - 44) for u in range(x - 30, x + 31)), 0)
            self.assertGreater(min(at(brow, x + off + 1, y - 48)[3] for off in range(-20, 21, 10)), 200)

    def test_pieces_that_do_not_line_up_are_reported(self):
        w, h, rgba = self.pieces["m_e"]
        moved = rgba[4 * 7:] + rgba[:4 * 7]
        made = assemble.assemble(self.rt, dict(self.pieces, m_e=(w, h, moved)))
        self.assertEqual(made.report["fit"]["m_e"]["shift"], [-4, 0])
        self.assertTrue([note for note in made.report["notes"] if note.startswith("m_e")])
        near = rgba[4 * 3:] + rgba[:4 * 3]
        made = assemble.assemble(self.rt, dict(self.pieces, m_e=(w, h, near)))
        self.assertEqual((made.report["fit"]["m_e"]["shift"], made.report["notes"]), ([-3, 0], []))
        self.near(made.stats["mouths"]["E"], self.made.stats["mouths"]["E"], 1)

    def test_neck_shading_and_missing_expressions(self):
        shaded = Canvas(PAPER)
        shaded.pixels[:] = self.pieces["body"][2]
        shaded.draw(ellipse(300, 640, 6, 40), (212, 176, 158))
        pieces = {name: piece for name, piece in self.pieces.items() if name not in ("joy", "m_e", "m_i", "m_o")}
        made = assemble.assemble(self.rt, dict(pieces, neck=shaded.picture()))
        names = {name for name, _, _ in made.layers}
        self.assertFalse(names & {"joyL", "joyR", "mE", "mI", "mO"})
        self.assertEqual((set(made.stats["mouths"]), made.report["notes"]), ({"M", "A"}, []))
        self.near(at(layer(made, "neck"), 300, 640), (212, 176, 158, 255), 6)
        self.near(at(layer(self.made, "neck"), 300, 640), (*SKIN, 255), 6)

    def test_wrong_input_is_named(self):
        w, h, rgba = self.pieces["back"]
        flat = bytes(PAPER) + b"\xff"
        blank = (w, h, flat * (w * h))
        for change, hand, message in (
                ({"back": None}, None, "Missing pieces .*back"),
                ({"hat": blank}, None, "Unknown pieces .*hat"),
                ({"crown": (w, h - 1, rgba[:-4 * w])}, None, "crown is 640x859"),
                ({"crown": (w, h, rgba[:-4])}, None, "crown is not tightly"),
                ({"back": blank}, None, "background of back is not green"),
                ({"lockL": (w, h, (bytes(GREEN) + b"\xff") * (w * h))}, None, "No hair is drawn in lockL"),
                ({"segb": blank}, None, "colour map does not show the face"),
                ({"alt": blank}, None, "."),
                ({}, {"colour": 1}, "Unknown settings .*colour"),
                ({}, {"values": {"nose": 1}}, "Unknown value 'nose'"),
                ({}, {"values": {"skin": [1, 2]}}, "skin needs 3 numbers"),
                ({}, {"values": {"warm": float("nan")}}, "warm needs 1 number"),
                ({}, {"values": {"skin_patch": [600, 600, 100]}}, "patch lies outside"),
                ({}, {"cut": {"nose": []}}, "cut knows face, ear"),
                ({}, {"strands": [[[[1, 2]], [[3, 4]]]]}, "two outlines"),
                ({}, {"erase": [{"layer": "face"}]}, "needs layer and box"),
                ({}, {"erase": [{"layer": "hat", "box": [1, 2, 3, 4]}]}, "Unknown layer 'hat'")):
            pieces = {name: piece for name, piece in {**self.pieces, **change}.items() if piece}
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                assemble.assemble(self.rt, pieces, hand)

    def test_native_png_rows_match_the_python_ones(self):
        import struct
        import zlib
        rng, stride, rows = random.Random(3), 21, bytearray()
        for filter in (0, 1, 2, 3, 4, 4, 3, 1, 2):
            rows += bytes([filter]) + bytes(rng.randrange(256) for _ in range(stride))
        for bpp in (1, 3):
            self.assertEqual(self.rt.unfilter(bytes(rows), stride, bpp), images._unfilter(bytes(rows), stride, bpp))
        with self.assertRaises(ValueError):
            self.rt.unfilter(b"\x05" + bytes(stride), stride, 3)

        def chunk(tag, data):
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
        data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 7, 9, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b""))
        self.assertEqual(images.read_png(data, self.rt.unfilter), images.read_png(data))

    def test_command_line_writes_a_source_the_converter_reads(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "in").mkdir()
            for piece, (w, h, rgba) in self.pieces.items():
                (folder / "in" / f"{piece}.png").write_bytes(images.png(w, h, rgba))
            (folder / "hand.json").write_text(json.dumps({"cut": {"face": [[1, 1, 2, 2]]}}))

            def run(*more):
                text = io.StringIO()
                with mock.patch.object(sys, "argv", ["assemble", os.environ["MORPH2D_LIBRARY"], str(folder / "in"),
                                                     str(folder / "out"), *more]), contextlib.redirect_stdout(text):
                    assemble._main()
                return json.loads(text.getvalue().splitlines()[0])
            told = run("--hand", str(folder / "hand.json"))
            self.assertEqual((told["layers"], told["ear"], told["pieces"]["back"]), (len(self.made.layers), "left", 1))
            with self.assertRaisesRegex(SystemExit, "not an empty folder"):
                run()
            source = json.loads((folder / "out/source.json").read_text())
            self.assertEqual(source, json.loads(json.dumps(self.made.source())))
            for item, (_, _, rgba) in zip(source["layers"], self.made.layers):
                self.assertEqual(images.read_png((folder / "out" / item["file"]).read_bytes(), self.rt.unfilter),
                                 (*item["box"][2:], rgba))
            self.assertIn("skin", json.loads((folder / "out/assembly.json").read_text())["values"])
            rig = parallax.Rig(parallax.describe(source, folder / "out", mesh=8))
            converted = parallax.convert(rig, grid=8)
            pixels = self.rt.preview_layered(converted.model.encode(), converted.parameters(), converted.load(folder / "out"))[1]
            self.assertLessEqual(images.compare_rgba(pixels, self.made.rest)["max_delta"], 1)


def assemble_light(p):
    return (3 * p[0] + 6 * p[1] + p[2]) / 10


if __name__ == "__main__":
    unittest.main()
