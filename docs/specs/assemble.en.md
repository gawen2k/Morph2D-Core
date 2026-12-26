# Assembling artwork drawn in pieces

[한국어](assemble.md) · [Module](../../authoring/assemble.py) · [Pixel work](../../authoring/assemble.cpp) · [Shared pixel tools](../../authoring/raster.hpp) · [Tests](../../tests/test_authoring_assemble.py) · [Drawing artwork for rigging](../llm-skills/artwork-draw.en.md) · [Parallax portrait conversion](parallax.md) (Korean)

Cuts the pictures made by [drawing artwork for rigging](../llm-skills/artwork-draw.en.md) into layers for a rig and cleans them up. It takes the face, ear, neck, clothing, eyes, eyebrows and mouth out of the base, removes the green background from the hair pieces, matches them to the colours of the concept, and makes the shadows below the chin and along the hairline. Positions and colours are measured in the pictures, so no coordinates have to be written down for each character. The [parallax converter](parallax.md#입력) reads the result as it is.

The tool belongs to the Python authoring tools only. It is not part of the playback SDK.

## Input

Put PNG files with the names below in one folder. All of them have the same size (each side 256 to 4096 px) and are drawn at the same position. The prompts that make them are in the [generation prompts](../llm-skills/artwork-draw-prompts.en.md).

| File | Content | |
| --- | --- | --- |
| `body` | The [base](../llm-skills/artwork-draw-prompts.en.md#base) without hair | required |
| `segb` | The [colour map](../llm-skills/artwork-split-prompts.en.md#colour-map-without-hair-segb) of the base | required |
| `concept` | The [concept picture](../llm-skills/artwork-draw-prompts.en.md#concept). Only the statistics of the hair colour and the colour and lower edge of the chin shadow are taken from it | required |
| `alt` | [Closed eyes and open mouth](../llm-skills/artwork-split-prompts.en.md#closed-eyes-and-open-mouth-alt) | required |
| `back`, `crown`, `lockL`, `lockR` | The [hair pieces](../llm-skills/artwork-draw-prompts.en.md#hair-pieces) on green | required |
| `m_e`, `m_i`, `m_o` | [Speaking mouths](../llm-skills/artwork-split-prompts.en.md#speaking-mouths-e-i-o) | optional |
| `joy` | [Smiling eyes](../llm-skills/artwork-split-prompts.en.md#smiling-eyes-joy) | optional |
| `neck` | [Neck shading](../llm-skills/artwork-draw-prompts.en.md#neck-shading) | optional |

L and R are the left and right side of the picture. The colour map tells on which side the ear is. If it is on the right, the pictures are mirrored for the calculation and the result is mirrored back.

## Running it

It needs the authoring library from the [build](../../README.md#python-authoring-on-linux). The output must be a new or an empty folder.

```sh
python3 -m authoring.assemble build/author/libmorph2d_authoring.so <pieces> <output>
python3 -m authoring.assemble build/author/libmorph2d_authoring.so <pieces> <new output> --hand hand.json
```

| Output | Content |
| --- | --- |
| `layers/*.png`, `source.json` | The layers and the measurements of the face, the input for the next step, [`parallax fit`, `describe` and `convert --check`](parallax.md#실행). [`character build`](character.md) runs everything from the assembly to the end in one go |
| `rest.png`, `bald.png` | The stacked picture at rest, and the same without hair |
| `assembly.json` | The values measured in the pictures (`values`), how far each expression picture was moved and how much it differs (`fit`), the number of separate parts in each hair piece (`pieces`) and what to look at (`notes`) |

Look at `rest.png` and the layers even when `notes` is empty. The tool does not judge whether a picture looks natural.

From Python, `assemble(runtime, load(runtime, folder), hand)` returns the same result as an `Assembled` object.

From bottom to top the layers are `paper`, `back`, `neck`, `chin`, `dress`, `ear`, `face`, `nose`, the skin round the eyes `sock`, the open mouths (`mA`, `mE`, `mI`, `mO`) with their upper teeth (`tA`, `tE`), the closed lips (`lipLower`, `lipUpper`), the eyes (`white`, `iris`, `lash`, `closed` and `joy` on each side), `brow`, the front strands, the single hairs on the forehead `fly`, and `crown`. A front strand that starts beside the ear is taken for hair tucked behind it and is put directly below `ear`. This applies when the top of the strand is more than a quarter of the ear's height below the top of the ear and the two overlap sideways. Names that exist on both sides end in L or R. Layers of optional pictures that were not supplied are left out. If the upper teeth cannot be told from the lips, `tA` and `tE` are left out without a note and the teeth move as they are drawn in the mouth picture.

## What has to be found by looking

Run it without `--hand` first, look at the result, and write down only what is needed. Coordinates are pixels of the input pictures and a box is `[left, top, right, bottom]`.

```json
{
  "values": {"jaw": [385, 721, 118]},
  "cut": {"ear": [[368, 646, 392, 662]]},
  "solid": {"lockR": [[775, 735, 830, 850]]},
  "strands": [[[[584, 240], [560, 286], [456, 418]], [[587, 246], [569, 292], [456, 418]]]],
  "erase": [{"layer": "crown", "box": [546, 286, 580, 299], "fade": 5}]
}
```

| Key | When to use it |
| --- | --- |
| `solid` | The inside of a strand was painted green and looks pierced. Makes everything in the box opaque except the edges |
| `strands` | Thin single hairs on the forehead. For each hair, both outlines from root to tip with the same number of points. Colour and shadow are automatic |
| `cut` | Crumbs left beside the outline of the face or ear, often where the jaw line meets the neck line. A box that touches the outline eats into the line, so keep it outside |
| `erase` | A place in a finished layer that has to go. With a positive `fade` the picture runs out over that many px from the left side of the box, with a negative one from the right side |
| `values` | A value measured in the pictures is wrong. Names and the number of values are those of `assembly.json` |

The names in `values`:

| Name | Value |
| --- | --- |
| `paper`, `skin`, `brow_ink` | Colour of the background, skin and eyebrows `[R, G, B]` |
| `iris_ink_left`, `iris_ink_right` | The two colours of the shade of the lashes on the upper iris |
| `paper_patch`, `skin_patch` | The square `[left, top, side]` the grain of paper and skin is taken from |
| `match` | The box of cheeks and nose used to line up the expression pictures |
| `mouth_zone`, `mouth_box` | The box in which the mouth is looked for and the box in which its inside is filled |
| `tips_below` | The blurred rim at the corners of the mouth is removed only below this y |
| `split` | The x that separates the two eyebrows |
| `jaw` | The chin shadow as `[start x, end x, depth]`. If it is given, the edge is not measured in the concept |
| `jaw_shade` | The share the chin shadow takes from the red, green and blue of the skin. Measured inside the shadow of the concept, on the whole neck if the edge of the shadow cannot be found, and the darkest value if too little can be seen |
| `forehead_shade` | The share the shadow of the hair takes from the red, green and blue of the forehead. Measured in the concept if enough shaded forehead is visible, otherwise `[.2, .27, .31]` |
| `lobe` | The box below the earlobe in which crumbs are removed |
| `neck_from` | The y from which the left and right outline of the neck are followed |
| `dress_top` | The y of the top edge of the clothing. The converter uses it for the part of the neck that moves |
| `root_line` | Above this y the front strands are visible only below the crown |
| `paper_blue`, `warm` | The lowest blue that counts as paper (at least 20 above the skin, even if background and skin have a similar blue), and red minus blue of the skin round the eyes |
| `hair_green`, `hair_blue` | (G−B)/(R−B) of the hair colour, and how far blue may exceed red. The first can be larger in bright strands, so it is measured in the concept separately for each level of red; the value given here is its lower limit |

Before enlarging a box because a gap shows, decide whether that piece should be [drawn again](../llm-skills/artwork-draw.en.md#4-clean-up-the-pieces).

## What depends on the style

The tool measures these in the pictures and decides by itself, so there is nothing to write down. Use the table to find where to look when a result seems wrong.

| What | How it is decided |
| --- | --- |
| Shape of the iris | If the iris in the colour map is at most 1.08 times as tall as wide, it is looked for as a circle, otherwise as an upright ellipse. Eyelids only reduce the height, so an iris that looks taller than wide is not a circle. The radius of the ellipse is corrected in each direction along the visible rim and follows the ellipse where the eyelid covers it. An eye found as a circle also becomes an ellipse if one that is 4 to 16 % narrower fits the rim more than 3 % better, as happens with the far eye of a turned face. If it is not a circle, the eye in `source.json` gets `tall`, height ÷ width |
| Edge of the iris | The reddish line tinted by the eyelid and bright dots that run into the white are not taken into the iris. The colour visible further inside is continued outwards |
| Shadow below the chin | The line where the shadow ends in the concept is measured per column and drawn with the same shape and strength. Where hair covers it, it is continued straight. The softness of the edge is measured too, but a slow change between two tones does not count as an edge. If the neck beside the hair is dark all the way down, that share is taken out of the chin shadow. If the edge is hidden over more than 40 % of the width of the jaw or is ragged, the shadow is computed from the outline of the face |
| Upper teeth | In the upper half of an open mouth, a line that is much paler and brighter than the lips |
| Dark iris and lashes | In tall irises, dark places whose hue is closer to the iris than to the lashes stay in the iris. The lash line above the iris is not taken to be thicker than beside it, and a dark shade that exists only above the iris is moved into the iris picture |
| Edge of the eyelid | From the top of the eye to the lash line, and in the corners almost filled with lashes, the eyelid covers the eye, so that an iris looking aside does not show through. An eyelid without a dark line also covers as much as the white reaches below it |
| Iris size of the two eyes | If the second iris found as a circle is smaller than 88 % of the first, it is looked for again near the size of the first. The shaded white beside the nose is hard to tell from the iris |
| Texture of the white | If the white in the base is smooth, no texture is added where it is filled in |
| Shine of the hair | Bright strands of blonde hair are yellower than dark ones. Up to the ratio measured in bright places of both the concept and the hair pieces, a pixel is not taken for the green background |
| Hair with different colours at root and tip | After the hue has been matched per brightness, the remaining difference is measured by height for each piece and corrected once more. Pieces of which little is visible in the concept follow the values of all pieces. Pixels close to the background colour are not counted |
| Size of the mouth | If an open mouth touches the `mouth_zone` found for the closed mouth, the zone is widened there and searched again |
| Corners of the mouth | They are redrawn only if there is a blurred rim outside the corner and the end is thin. Mouths with a faint rim or none, wide open mouths with blunt ends and mouths that open right at the corner stay as they are drawn. A dark line shorter than 70 % of the width of the lips counts as a faint mouth line and is not redrawn |
| Faces without an outline | An edge of skin that ends without a line fades over two pixels. Pixels mixed with the background get the skin colour beside them |
| Holes in hair pieces | The edge around a hole that shows the background is smooth, and pixels from which green was removed do not get darker than the hair beside them |
| Outline of the neck | A narrow band that follows the outside of the jaw line is not taken for the neck. If the collar is close, the width and slope of the neck line are measured only above it |

## Errors and notes

If the input is wrong or something necessary cannot be found in the pictures, the tool stops with a `ValueError` and does not create the output folder. This happens when the colour map has no eyes, mouth, nose, ear or neck, when the background of a hair piece is not green, or when no open mouth was drawn.

What does not stop the work is written to `notes`:

- The distance between the irises is outside 170 to 270 px. The lengths used for the clean-up were tested only in this range.
- An expression picture fits best at 4 px, the end of the search range. It may be off by more; draw it again on the base.
- The neck shading has no bright skin colour in common with the base and was not used.
- A necessary layer was empty and was left out.

## Measured results

Portraits 1086 px wide were assembled, passed through `fit` and [checked](exposure.md) at 15 end poses (2026-12-24 KST). The columns count the pixels of cut layer edges, flat fills, leftovers in the background and gaps between layers.

| Input | `rim` | `flat` | `leftover` | `gap` | defects / notices |
| --- | --- | --- | --- | --- | --- |
| A. Portrait drawn in pieces | 569 | 1,268 | 0 | 413 | 0 / 16 |
| A, nothing written by hand | 580 | 1,250 | 0 | 413 | 0 / 16 |
| A mirrored, so that the right ear shows | 559 | 1,272 | 0 | 594 | 0 / 17 |
| A with brown skin and dark grey hair | 565 | 2,651 | 0 | 414 | 0 / 16 |
| A at 125 % (268 px between the eyes) | 681 | 2,559 | 0 | 1,234 | 0 / 17 |
| A at 80 % (172 px between the eyes) | 502 | 561 | 0 | 368 | 1 / 16 |
| A on a wider canvas | 581 | 1,571 | 0 | 941 | 1 / 15 |
| E. New character drawn in pieces (right ear, light brown skin, black hair) | 435 | 363 | 0 | 0 | 0 / 5 |
| E, nothing written by hand | 435 | 361 | 0 | 0 | 0 / 5 |
| F. Third character drawn in pieces (blonde bob, tall irises), nothing written by hand | 1,149 | 2,262 | 0 | 100 | 9 / 5 |
| G. Fourth character drawn in pieces (blonde ponytail, neutral expression), nothing written by hand, tilt 12° | 429 | 23 | 0 | 2,719 | 3 / 4 |
| D. Pieces cut from one picture | 301 | 6,068 | 0 | 56 | 0 / 14 |
| B. Pieces cut from one picture | 1,188 | 597 | 0 | 1,983 | 15 / 9 |

- E was drawn from nothing after the tool existed. The values were measured after the defects this character revealed in the tool had been fixed. All five notices are fine hairs of the left front strands outside the crown. What was written by hand are seven `cut` boxes for a bit of the neck line that showed beside the jaw when the head turned. This check does not report it; it was found by looking.
- F is the third character, in a different style: tall blue irises, heavy lashes, the yellow shine of blonde hair, a bob that does not reach the shoulders and a fringe over the forehead. Unlike the other rows it was measured on 2026-12-26 KST. All nine defects are the ends of the back hair above the shoulders. When the head turns, drawn hair tips appear behind the cheek and neck; nothing is cut off in the picture.
- On 2026-12-26 the rules that depend on the style were added, and A, E and the variants of A (mirrored, dark, 80 %, 125 %) were made again and compared. The numbers of defects and notices of A and E are the same. The hair colour of A changed by 0.5 or less on average (1.2 in the single hairs on the forehead) and the hair layers of E are identical (0 to 255). The edge of the neck and the shade round the eyes changed a little. At 125 % the known gap beside the right front strands joined to 1,307 px in one pose and became one defect.
- On the same day the rules for the chin shadow, the edge of the iris and the upper teeth were added, and A, E and F were made again. Defects and notices are the same for all three. The chin shadow of F is now almost the same as in the concept. In the concepts of A and E the edge of the shadow is hard to measure, so theirs is made as before.
- G is the fourth character (blonde ponytail, blue eyes, freckles, neutral expression), measured with the tilt reduced to 12°. The picture is cut off at both sides, so `fit` cannot shrink it, and at 16° the tied hair left the canvas by up to 20 px on the left. The three defects are background showing between the tied hair and the neck. That place really is empty, so they stay.
- H is the fifth character (long curly hair from plum to red tips, a cape off the shoulders, a pink background whose blue is close to that of the skin). It has no defects and no notices. Turn 15°, nod 10° and tilt 16° were not reduced. Written by hand were `erase` for the root of the right front strands that reached over the forehead and for a bit of the neck line below the jaw, and `forehead_shade`. A shine of the back hair that showed beside the ear was darkened in the piece itself. The irises are 162 px apart, so `notes` mentions it.
- With the rules added for H (hair colour by height, neck shading, telling background from skin, open corners of the mouth), A, E, F and G were made again. Defects and notices are the same for all four. The open mouths of A and E keep their corners as drawn; they used to be trimmed.
- I is the sixth character (a potter with long black hair tucked behind one ear). Unlike the others it has realistic proportions with small eyes, no outline round the face and a faint line between the lips. The irises are 159 px apart. It has 0 defects and 6 notices: five on the edge of the back hair behind the shoulder and one large flat area. Written by hand was `erase` for shade left below the earlobe and outside the jaw line. The right front strands covered the jaw and the mouth and were redrawn narrower.
- While I was made, the rules for the eyelids, the upper iris and the edge of the hair were corrected, and A, E, F, G and H were made again. Defects and notices are the same for all five.
- A, B and D are the characters 가, 나 and 라 in the [table of the uncovered artwork check](exposure.md#기준값).
- The limits depend on the size of the picture ([limits](exposure.md#기준값), Korean). At 80 % the `rim` of 502 is the edge of the back hair and became a defect because the limit is lower. On the wider canvas `fit` had no reason to shrink the figure, so the gap beside the right front strands kept its full size.
- The defects of B were in the original pieces. Too little of the covered hair was drawn when they were cut, and the [same check](exposure.md#기준값) reported defects before. The assembler does not invent missing pictures.
- The mirrored, dark and wider inputs use the hand-written values of A, moved along with the picture. 80 %, 125 %, B and D have none.
- With the ear on the other side, all 32 layers are the exact mirror image of the original result, pixel by pixel.
- Reading, assembling and writing 13 pictures of 1086×1448 took 5 to 8 seconds. The assembly itself takes 3.8 seconds (Linux ARM64).

## Limits

- **Only six characters drawn in pieces have been tested from beginning to end.** All are women; three are in anime styles and one has realistic proportions. The other inputs are the first one mirrored, scaled or with darker skin, and pieces cut from a single picture and put back on green.
- Large translucent areas in hair pieces are not handled. An end that fades out becomes a dark band. If an end runs on into another piece, do not fade it; continue it with the picture of that piece.
- An iris that is not taller than wide in the colour map is assumed to be at most 1.16 times as tall as wide, even if much of its top is covered.
- Only the upper teeth are separated. The lower teeth and the tongue stay in the mouth picture.
- The background of the hair pieces must be green. It cannot be used for greenish hair. Pieces cannot be divided further or renamed.
- Only a three-quarter view with one visible ear works. A front view with two ears or a picture with a hidden ear does not.
- Expression pictures are lined up only within 4 px in each direction. A different size or tilt is not corrected.
- The position and size of the hair pieces are not corrected. If they do not match the concept, move them or draw them again as described in [step 3 of the clean-up](../llm-skills/artwork-draw.en.md#4-clean-up-the-pieces).
- Strands painted green are not found automatically.
- Tested only with a skin brightness of 155 to 231. Grey hair was tested only with synthetic pictures.
- If the far ear, which was hidden behind the hair, is drawn in the base, the tool cannot take it off. [Draw the base again](../llm-skills/artwork-draw.en.md#3-draw-the-pieces).
- Glasses, earrings, hair ornaments and high collars are not separated.
