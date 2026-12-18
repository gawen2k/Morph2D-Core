"""Original pixel actors. All silhouettes are drawn in facing order, never mirrored."""

from math import cos, radians, sin

from .model import Model
from .rigs import grid, part, rotate, scale, socket

PALETTE = dict(zip(".kbnwtorgypscd", (
    "00000000", "172039ff", "344568ff", "7289a4ff", "eef5dcff", "40b7acff",
    "e69551ff", "bc404aff", "116274ff", "fad075ff", "f6b68cff", "994168ff",
    "8ee5d1ff", "402d47ff")))


def art(rows):
    return [[PALETTE[x] for x in row] for row in rows.split()]


def helmet(angle):
    # Offset the visor and crest independently around the shell.
    rows = [list(r) for r in """
        .....kkkkk..... ...kkwwwnnkk... ..kwwwnnnnbbk.. .kwwwnnnnnnbbk.
        .kwnnnnnnnnbbk. kwnnnnnnnnnbbbk kwnnnnnnnnnbbbk knnnnnnnnnbbbbk
        knnnnnnnnnbbbbk kbbbbbbbbbbbbbk .kbbbbbbbbbbbk. .kkbbbbbbbbbkk.
        ...kkbbbbbkk... .....kkkkk.....
    """.split()]
    c, s = cos(radians(angle)), sin(radians(angle))
    if c > -.5:
        center = 7-round(5*s)
        for x in range(max(1, center-5), min(14, center+6)):
            for y in range(6, 10):
                rows[y][x] = "k"
            if abs(x-center) in (2, 3):
                rows[7][x] = "c"
                rows[8][x] = "t"
        for y in range(3, 12):
            rows[y][center] = "y" if y < 7 else "o"
    else:
        rows[8][7] = "y"
    for y in range(3):
        x = 7+round(3*s)
        rows[y][x-1:x+2] = "srr"
    return art(" ".join(map("".join, rows)))


def knight():
    axes = [("aim", 0, 0, 360, "wrap"), ("heading", 0, 0, 360, "wrap"),
            ("attack", -1, 0, 1, "clamp"), ("armor", 0, 0, 1, "clamp")]
    axes.extend((side+axis, -16, 0, 16, "clamp") for side in "rl" for axis in "xy")
    textures = {
        "boot": art("kbbbk knnnk kbbbk kbbbk kdddk koook kbbbk kkkkk"),
        "body": art(".kkkkkkkkk. kntttttttnk kgbbwwwbbgk kbnggwggnbk .kbngygnbk. .kbbngnbbk. .kbbbbbbbk. .kdddydddk. .kkkkkkkkk."),
        "glove": art(".kkk. kwnnk knnbk kbbbk .kkk."),
        "blade": art("..w.. .kwk. .kwk. .kwk. .kwk. .kwk. .kwk. .kwk. .kwk. .kwk. .kwk. .knk. oywyo ..o.. ..k.."),
        "shield": art("...yyy... .yygggyy. yoggtggoy yogtttgoy yogtwtgoy yogtttgoy .yogtgoy. .yogggoy. ..yoooy.. ...yyy... ....y...."),
    }
    textures["gold"] = [[{"40b7acff":"fad075ff","116274ff":"bc404aff"}.get(p,p) for p in r]
                        for r in textures["body"]]
    for a in range(0, 360, 45):
        textures[f"h{a}"] = helmet(a)
    m = Model((96, 96), ("bounce", 0, 0, 1), textures, [], axes)
    bob = grid(m, "bob", "bounce", [(0, (0,0)), (1, (0,-3))])
    for side, sign in (("r",-1), ("l",1)):
        hip = socket(m, side+"hip", "heading", 5*sign, 0)
        bounds = (43, 54, 10, 20)
        # Horizontal shear precedes lift so both use the same rest height.
        lift = grid(m, side+"lift", side+"y",
                    [(v, [(0,0)]*2+[(0,v)]*2) for v in (-16,16)], hip, bounds)
        stride = grid(m, side+"stride", side+"x",
                      [(v, [(0,0)]*2+[(v,0)]*2) for v in (-16,16)], lift, bounds)
        part(m, side+"leg", "boot", bounds, stride, 1, "heading",
             [(0,"boot",1+sign),(180,"boot",1-sign)])
        wrist = socket(m, side+"hand", "aim", sign*12, 6, bob)
        # Equipment and glove share the same translation and depth switch.
        def order(tex, layer):
            return [(0,tex,layer), (90,tex,layer if sign>0 else -4),
                    (180,tex,-4), (270,tex,layer if sign<0 else -4)]
        if sign < 0:
            facing = rotate(m, "facing", "aim", [(a, 180+a) for a in range(0,360,45)], (48,51), wrist)
            slash = rotate(m, "slash", "attack", [(-1,-70),(0,0),(1,70)], (48,51), facing)
            part(m, "sword", "blade", (43,19,10,36), slash, 7, "aim", order("blade",7))
        else:
            part(m, "shield", "shield", (39,40,18,22), wrist, 9, "aim", order("shield",9))
        part(m, side+"glove", "glove", (43,46,10,10), wrist, 8, "aim", order("glove",8))
    part(m, "torso", "body", (37,40,22,21), bob, 4, "armor", [(.5,"gold",4)])
    head = socket(m, "look", "aim", 0, 2, bob)
    switches = sorted(((a-22.5)%360, f"h{a}", 6) for a in range(0,360,45))
    part(m, "helm", "h0", (33,18,30,28), head, 6, "aim", switches)
    return m


def portrait():
    textures = {
        "coat": art("....kkkkk.... ...kpyyypk... ..kgtgygtgk.. .kgttgggttgk. kgtttgygtttgk kgtttgggtttgk kgggggygggggk"),
        "head": art("....kkkkkkk.... ..kkbbbbbbbkk.. .kbnnbbbbbbbbk. .knnbbbbbbbbbk. kbnbbbpbbbbbdbk kbbbppppbbbpdbk kbbppppppbpppbk kbbppppppppppbk kdbpppppppppbdk kdbpppppppppbdk .kboopppppoobk. .kbpppppppppbk. .kbkpppppppkbk. ..k.kkpppkk.k.. ......kkk......"),
        "eye": art("kkkkk .kwk. .kgk. .kkk."),
        "happy": art("..k.. .k.k. k...k ....."),
        "lip": art(".ddd. ksssk .rrr."),
        "clip": art("wwwww wwwww wwwww wwwww"),
    }
    m = Model((96,96), ("blink",0,0,1), textures, [], axes=[
        (k,0,0,1,"clamp") for k in ("mouth","smile","breath")])
    bob = grid(m, "bob", "breath", [(0,(0,0)),(1,(0,-2))])
    part(m, "jacket", "coat", (9,62,78,38), bob)
    part(m, "face", "head", (18,10,60,60), bob)
    for side, x in (("left",33), ("right",53)):
        rect = (x,39,10,8)
        node = scale(m, side, "blink", rect, [(0,1,1),(1,1,.13)], bob)
        part(m, side+"mask", "clip", rect, bob)
        part(m, side+"eye", "eye", rect, node, axis="smile",
             switches=[(.5,"happy",6)], mask=side+"mask")
    rect = (43,51,10,7)
    lips = scale(m, "speak", "mouth", rect, [(0,1,.18),(1,1,1)], bob)
    part(m, "lips", "lip", rect, lips)
    return m
