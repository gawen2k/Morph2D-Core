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
| `concept` | The [concept picture](../llm-skills/artwork-draw-prompts.en.md#concept). Only statistics of the hair colour and the chin shadow are taken from it | required |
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
| `layers/*.png`, `source.json` | The layers and the measurements of the face, the input for the next step, [`parallax fit`, `describe` and `convert --check`](parallax.md#실행) |
| `rest.png`, `bald.png` | The stacked picture at rest, and the same without hair |
| `assembly.json` | The values measured in the pictures (`values`), how far each expression picture was moved and how much it differs (`fit`), the number of separate parts in each hair piece (`pieces`) and what to look at (`notes`) |

Look at `rest.png` and the layers even when `notes` is empty. The tool does not judge whether a picture looks natural.

From Python, `assemble(runtime, load(runtime, folder), hand)` returns the same result as an `Assembled` object.

From bottom to top the layers are `paper`, `back`, `neck`, `chin`, `dress`, `ear`, `face`, `nose`, the skin round the eyes `sock`, the open mouths (`mA`, `mE`, `mI`, `mO`), the closed lips (`lipLower`, `lipUpper`), the eyes (`white`, `iris`, `lash`, `closed` and `joy` on each side), `brow`, the front strands, the single hairs on the forehead `fly`, and `crown`. Names that exist on both sides end in L or R. Layers of optional pictures that were not supplied are left out.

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
| `jaw` | The chin shadow as `[start x, end x, depth]` |
| `jaw_shade` | The share the chin shadow takes from the red, green and blue of the skin. Measured on the neck of the concept; the darkest value is used if too little of it can be seen |
| `lobe` | The box below the earlobe in which crumbs are removed |
| `neck_from` | The y from which the left and right outline of the neck are followed |
| `dress_top` | The y of the top edge of the clothing. The converter uses it for the part of the neck that moves |
| `root_line` | Above this y the front strands are visible only below the crown |
| `paper_blue`, `warm` | The lowest blue that counts as paper, and red minus blue of the skin round the eyes |
| `hair_green`, `hair_blue` | (G−B)/(R−B) of the hair colour, and how far blue may exceed red |

Before enlarging a box because a gap shows, decide whether that piece should be [drawn again](../llm-skills/artwork-draw.en.md#4-clean-up-the-pieces).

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
| D. Pieces cut from one picture | 301 | 6,068 | 0 | 56 | 0 / 14 |
| B. Pieces cut from one picture | 1,188 | 597 | 0 | 1,983 | 15 / 9 |

- E was drawn from nothing after the tool existed. The values were measured after the defects this character revealed in the tool had been fixed. All five notices are fine hairs of the left front strands outside the crown. What was written by hand are seven `cut` boxes for a bit of the neck line that showed beside the jaw when the head turned. This check does not report it; it was found by looking.
- A, B and D are the characters 가, 나 and 라 in the [table of the uncovered artwork check](exposure.md#기준값).
- The limits depend on the size of the picture ([limits](exposure.md#기준값), Korean). At 80 % the `rim` of 502 is the edge of the back hair and became a defect because the limit is lower. On the wider canvas `fit` had no reason to shrink the figure, so the gap beside the right front strands kept its full size.
- The defects of B were in the original pieces. Too little of the covered hair was drawn when they were cut, and the [same check](exposure.md#기준값) reported defects before. The assembler does not invent missing pictures.
- The mirrored, dark and wider inputs use the hand-written values of A, moved along with the picture. 80 %, 125 %, B and D have none.
- With the ear on the other side, all 32 layers are the exact mirror image of the original result, pixel by pixel.
- Reading, assembling and writing 13 pictures of 1086×1448 took 5 to 8 seconds. The assembly itself takes 3.8 seconds (Linux ARM64).

## Limits

- **Only two characters drawn in pieces have been tested from beginning to end.** Both are women in a similar style. The other inputs are the first one mirrored, scaled or with darker skin, and pieces cut from a single picture and put back on green.
- The background of the hair pieces must be green. It cannot be used for greenish hair. Pieces cannot be divided further or renamed.
- Only a three-quarter view with one visible ear works. A front view with two ears or a picture with a hidden ear does not.
- Expression pictures are lined up only within 4 px in each direction. A different size or tilt is not corrected.
- The position and size of the hair pieces are not corrected. If they do not match the concept, move them or draw them again as described in [step 3 of the clean-up](../llm-skills/artwork-draw.en.md#4-clean-up-the-pieces).
- Strands painted green are not found automatically.
- Tested only with a skin brightness of 155 to 231. Grey hair was tested only with synthetic pictures.
- If the far ear, which was hidden behind the hair, is drawn in the base, the tool cannot take it off. [Draw the base again](../llm-skills/artwork-draw.en.md#3-draw-the-pieces).
- Glasses, earrings, hair ornaments and high collars are not separated.
