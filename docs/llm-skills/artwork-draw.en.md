# Drawing artwork for rigging

[한국어](artwork-draw.md)

Draw a character portrait that will move in separate pieces from the start. **The set of pieces is the artwork.** Instead of cutting up one finished picture, draw every piece whole and treat the stacked pieces as the original. The parts that will be covered are drawn from the beginning, so nothing has to be filled in later.

[Generation prompts](artwork-draw-prompts.en.md) · [Assembling the pieces](../specs/assemble.en.md) · [Splitting artwork](artwork-split.en.md) · Specifications in Korean: [parallax portrait conversion](../specs/parallax.md) · [layered rigging and playback](../specs/layered.md) · [external texture rendering](../specs/external-textures.md)

> Tested from beginning to end on **two** three-quarter portraits of women (2026-12-24 KST, 1086 px wide). The first redraws an existing character; the second is a new character made without an input picture, with the ear on the other side, another skin colour and another hair colour. The user accepted both results as the base artwork. Both have a similar style; characters in other styles have not been tried yet. "Tested" marks a value from the first character, "measured" a value taken from the rigs of three characters made by [splitting artwork](artwork-split.en.md), and "starting value" a value nobody has verified.

The concept of the first character took five pictures. The base, the colour map, the face parts and the hair pieces, 11 pictures in all, were generated once each and used without a redraw; one more picture was added for the shading of the neck. Compared with a version of the same character cut from a single picture, the detached fragments in the hair layers dropped from 105 to 13, and the gaps beside the jaw and below the ear at the end poses disappeared.

For the second character the second concept picture was chosen and 11 pieces were made. Two of them were redrawn once: the base showed the far ear, which belongs behind the head, and the right front strands had a lock that is not in the concept and covered the ear. Neck shading and single hairs on the forehead were not made. The only thing written by hand was the `cut` where the jaw line meets the neck line, and no gap appeared at the 15 end poses.

[`authoring.assemble`](../specs/assemble.en.md) cuts and cleans up the pieces. Fitting the margin and checking the end poses are done by the [parallax converter](../specs/parallax.md#여백-맞추기).

## When to use it

| Situation | Procedure |
|---|---|
| Creating a new character | This document |
| An existing character may be redrawn | This document. The existing picture only serves as a reference for the concept |
| The exact shapes of an existing picture must be kept | [Splitting artwork](artwork-split.en.md) |

Cutting up a single picture means that hidden areas have to be made separately and matched. With three characters, every repair beside the jaw, below the ear or along the edge of the hair opened a new gap in another pose. The face, eyes and mouth have nothing in front of them and split well; nearly all problems came from the hair and from the neck and ear under it.

The scope is a three-quarter portrait that shows the head, neck and shoulders and one ear.

## 1. Make the concept picture

Draw one picture of the finished look with the [concept prompt](artwork-draw-prompts.en.md#concept) and **get the user's approval.** This picture only sets the impression and the layout. Its pixels never go into the artwork.

**For an existing character, first find the prompt that made its artwork and the very first picture.** Keep the paragraphs about style and face as they are and add only the paragraphs about pose and hair construction. The user judged that concepts with a newly worded style did not feel like the original, and accepted a concept that brought the original prompt back. If the prompt lives in another project, only read it.

The pose must pass the [table in section 1 of splitting artwork](artwork-split.en.md#1-judge-the-pose-first). The design follows the rules below. If it breaks one, do not try to rescue it by retouching; redraw the concept.

- **Leave room to tilt.** When the head turns and tilts to the end, the hair above the ear moves 112 to 131 px sideways (tested). Leave 15 % of the width between the hair above the ear and the left and right edges, and 5 % at the top (starting values). Long hair that is fixed to the shoulders may come close to the edge. If the margin is too small, [shrink the whole figure](#when-the-margin-is-too-small).
- **Build the hair from a few large masses:** the back hair, the crown with the fringe, the bundle of front strands on the left and the bundle on the right. Braided or tied hair belongs to either the back hair or the crown, not to both.
- **Different bundles do not intertwine.** Strands may cross inside one bundle. Front strands that go in and out of the back hair cannot be separated into two pieces.
- **The front strands spring from one place at the temple** and end in the air or in front of the shoulder. Strands that come out from behind the jaw or the ear belong to the back hair.
- **Fine flyaway hairs are welcome if it is clear which bundle they belong to.** Each must be one unbroken stroke from root to tip. Without any flyaway hairs the character looks stiff.
- **No hair crosses the eyes, nose or mouth.** Most of the jaw line and neck is visible.
- **The concept may have cast shadows.** Shadows below the chin and below the hair are left out of the base and the hair pieces.
- **Keep the top edge of the clothing below the part of the neck that moves.** The neck moves from the jaw down to 20 px above the top edge of the clothing. Plan a high collar that wraps the neck as a piece of its own.
- Earrings, glasses, hats and hair ornaments have shapes that can be lifted off separately.

## 2. Decide the pieces

Write the table of pieces before drawing. The id is the name by which `describe` of the [parallax converter](../specs/parallax.md#입력) recognises the role. The order is from bottom to top.

| Piece | id | What to draw whole | How it is made |
|---|---|---|---|
| Background | `paper` | The whole canvas without a trace of the figure | Filled with a flat colour or paper texture |
| Back hair | `back` | The complete mass that continues behind the head and neck | Generated |
| Neck | `neck` | From inside the jaw to below the collar | Base picture |
| Shadow below the chin | `chin` | Inside the neck | Computed from the jaw line |
| Clothing | `dress` | Up to the inner side of the collar that touches the neck | Base picture |
| Ear | `ear` | The full outline and the front part covered by the face | Base picture |
| Face | `face` | The complete head without hair | Base picture |
| Nose, mouth, eyes, eyebrows | The names in [section 4 of splitting artwork](artwork-split.en.md#4-split) | The rules of that section | Base picture and expression pictures |
| Right and left front strands | `lockR`, `lockL` | The whole bundle from root to tip | Generated |
| Single hairs on the forehead (if needed) | `fly` | Thin separate hairs over the forehead | Brush strokes |
| Crown and fringe | `crown` | All hair behind the hairline of the forehead | Generated |

**Put the front strands under the crown.** The root of a generated front strand ends in a horn-like point. Above the crown that end is visible; below it, it is hidden. This is the opposite of the order used for splitting artwork.

Do not make `under` (the shade on the inner side of the hair) and `nape` (hair at the nape), which splitting uses. They hold what remains after cutting. When the back hair and the front strands are drawn whole they are not needed.

### How far to draw into the hidden side

When the head moves, the upper and lower pieces slide against each other and hidden areas appear. In the rigs of three characters the distance by which two pieces separate was measured along the edge of every upper piece (measured, 1086 px wide, turn ±15°, nod ±10°, tilt ±16°, without hair sway, 2026-12-24 KST).

| Upper piece → piece that appears | Largest with one axis | Largest with all three axes |
|---|---|---|
| Face → back hair | 28–34 px | 43–59 px |
| Face → neck | 41–44 px | 49–53 px |
| Ear → neck | 36–50 px | 43–61 px |
| Neck → back hair | 50–57 px | 61–68 px |
| Front strands → face | 24–45 px | 44–58 px |
| Front strands → back hair | 14–28 px | 17–37 px |
| Crown → back hair | 5–12 px | 6–22 px |
| Crown → face | 2 px | 2–3 px |

Below the face, neck, ear and front strands, draw **at least 80 px** beyond the edge. That is the largest value above, 68 px, plus some room. For the back hair do not measure a width; fill everything behind the head and the neck.

## 3. Draw the pieces

Before sending pictures to an external generation service, name the pictures and the purpose and confirm approval. Do not send pictures whose usage rights are unclear.

1. **Base.** Use the [base prompt](artwork-draw-prompts.en.md#base) to make a picture of the concept without hair and without cast shadows. It is the source of the face, ear, neck and clothing. Check that the face still looks like the person in the concept. **If the far ear, which the hair used to cover, has appeared, draw the base again.** Generators sometimes add that ear while they remove the hair, and it would show as a second ear beside the cheek. Removing the cast shadows often removes the shading of the neck muscles and collarbones as well. If it is gone, make one picture with the [neck shading prompt](artwork-draw-prompts.en.md#neck-shading) that adds only the shading and use it for the skin of the neck. Do not make a picture without clothing. The neck does not move below the collar, so continue the skin colour there for just 40 px.
2. **Face parts.** For the closed eyes, the speaking mouths, the smiling eyes and the colour map use the [prompts for splitting artwork](artwork-split-prompts.en.md) as they are. The input is the base instead of the artwork. The base has no hair, so bald, nolock, strand and inner are not made.
3. **Hair.** Make the back hair, the crown, the right front strands and the left front strands one at a time with the [hair piece prompt](artwork-draw-prompts.en.md#hair-pieces). The inputs are always the same two pictures, the concept and the base. Do not use a finished piece as the input for the next one, because misalignment adds up. All four can be generated at the same time. Put the front strands on the side of the ear next to the concept and compare how much of the ear is visible. If a strand that is not in the concept covers the ear, [redraw only that piece](artwork-draw-prompts.en.md#redrawing-a-piece).
4. **Single hairs on the forehead.** Hairs a few pixels wide come out visibly thicker when they are generated. Follow their place in the concept and write the points of both outlines to `strands`; the assembler draws them as brush strokes, thin outlines with a light colour between them. Tuck the ends under the crown.

- Every picture keeps the canvas size and position of the concept.
- The background of a hair piece is green `#00FF00`. For greenish hair use magenta `#FF00FF`, but tell the user before drawing that the assembler cannot read a magenta background.
- One picture holds one piece. A sheet with several pieces makes them smaller and loses their position.

## 4. Clean up the pieces

Treat every piece as a whole. Put the pictures in one folder under the [input names of the assembler](../specs/assemble.en.md#input) and run it.

```sh
python3 -m authoring.assemble build/author/libmorph2d_authoring.so <pieces> <output>
```

Run it first with nothing written by hand. Look at `notes`, the stacked picture `rest.png` and `bald.png`, the same without hair; write only [what has to be found by looking](../specs/assemble.en.md#what-has-to-be-found-by-looking) to `hand.json` and assemble again into a new folder. The steps below are what the tool does and what a person has to look at. Follow the same rules when cleaning up by hand a picture the tool cannot handle.

1. **Remove the background.** For brown hair on green, alpha was `1 − (G − (B + 0.45(R − B))) / 247` (tested). Above 0.94 it becomes 1 and below 0.05 it becomes 0. Take the background colour out of the translucent pixels, and where green remains replace it with a hair colour of the same brightness.
2. **Find strands painted green.** Generators sometimes paint the narrow gaps inside a strand in the background colour. Inside the piece make opaque only what has an alpha above 0.55. Filling lower values automatically closes real gaps with dark colour. Zoom in on what is left and write its boxes to `solid`. In the test there were three such places, with the second character none.
3. **Align the position.** The tool does not move the hair pieces. If one looks misplaced, move, scale or rotate it as a whole before running the tool. The references are the hairline for the crown, the roots for the front strands and the outer contour for the back hair. In the test nothing had to be moved. Beyond 30 px of shift, 5 % of scale or 3° of rotation, draw the piece again (starting values).
4. **Match the colours.** Find one tone curve that fits the brightness distribution of the hair visible in the concept and apply the same curve to all hair pieces. Then match the average hue per brightness of each piece to the concept. A different tone curve per piece makes the grain differ where pieces overlap. Only statistics are taken from the concept.
5. **Make the shadows.** Compute the shadow below the chin from the outline of the face and the shadow along the hairline by moving the alpha of the crown towards the middle of the face (tested 14 px). Clip them to the skin and mix in a little paper texture. Keep the shadow of a single hair within 8 px of it at half strength. Further away and darker, the hair looks double.
6. **Remove crumbs beside the outlines.** Dots of 1 to 3 px and faint lines left outside the jaw and neck lines do not show at rest but appear over dark hair or the neck when the head turns. Zoom in layer by layer below the earlobe, where the jaw meets the neck line, and where the eyelashes cross the line of the cheek. Remove dots the tool has left with `cut` or `erase`. Continue the cheek line under the eyelashes and give the stroke to the eyelash layer.

For the eyes and mouth, add the following to the rules in [section 4 of splitting artwork](artwork-split.en.md#4-split).

- **Measure the eye openings and iris circles again on the base picture.** The borders in the colour map are a few pixels off. Measure the upper and lower line per column and join them smoothly; fit the iris to the circle with the largest difference in brightness between its dark rim and the white. The lower edge of the white must fade out, otherwise steps are visible.
- **The part of the iris covered by the eyelid** continues the colour visible right below it, darker towards the top. A single average colour shows a bright band when the character looks down.
- **The part of the white covered by the iris** interpolates between the vertical shading of the left and right white, measured separately. A flat colour shows a round mark when the character looks aside.
- **In the closed-eye and smiling-eye layers, the 11 to 17 px around the eyebrow** are replaced by bare skin without the eyebrow. Left as they are, a bright line appears when the eyebrow is raised.
- If the generator left a blurred rim at the corners of the mouth, remove it from both the closed and the open mouths.

What not to do:

- Do not fill empty areas with pixels of the concept. That turns this method back into cutting up a single picture. Colour and brightness statistics may be used.
- Do not add patches in front to hide a gap.
- Do not trim a piece until its pixels equal the concept. A small difference from the concept is not a defect.

If a piece has a defect, redraw only that piece. If the same piece fails three times, ask the user whether to simplify the design.

### When the margin is too small

If the head leaves the canvas at an end pose, shrink every layer except the background by the same factor and change the measurements of the eyes, nose, mouth, ear and top edge of the clothing with it. [`authoring.parallax fit`](../specs/parallax.md#여백-맞추기) measures the distances, chooses the factor and writes the result to a new folder. Enlarging the canvas was rejected because the size would differ from other characters used with this one. In the test the head went 36 px over the left edge with 2 px left on the right; at 92 %, 27 px remained on both sides. Shrink only once, as the last step of the clean-up.

## 5. Check

Check every piece first. Do not stack a piece that has not passed.

| Item | Pass |
|---|---|
| Background | Alpha is 0 outside the piece. No background colour left along the edge |
| Continuity | At least 99 % of the pixels with alpha above 128 form one connected area (8 directions). No loose crumbs. 99.9 % or more in the test |
| Roots and tips | The roots of the front strands reach below the crown and the tips taper off naturally |
| Grain | The parts that will be covered have strand lines too. No flat or blurred areas |
| Width | Fills the [width into the hidden side](#how-far-to-draw-into-the-hidden-side) |
| Mixing | No skin, ear or clothing in a hair piece and no hair in the base |

After stacking everything, use the `source.json` written by the assembler and run `fit`, `describe` and `convert --pose … --check` of the [parallax converter](../specs/parallax.md#실행) in this order:

```sh
LIB=build/author/libmorph2d_authoring.so
python3 -m authoring.parallax fit "$LIB" work/source.json work/fitted --margin 27
python3 -m authoring.parallax describe work/fitted/source.json work/fitted/rig.json
python3 -m authoring.parallax convert "$LIB" work/fitted/rig.json work/out \
  --pose rest:0,0,0 --pose turn:15,-10,16 --check
```

`--check` counts [uncovered artwork](../specs/exposure.md) at 15 end poses and writes a marked picture of the worst poses. Look at both the defects and the notices in those pictures. For the poses to view and the defects to look for, use the [table in section 6 of splitting artwork](artwork-split.en.md#6-review). If a gap appears, redraw the uncovered piece wider.

- **Render the pose pictures with the default grid of `convert` (32).** Lowering it to `grid=4` for a quick look moves vertices at the end poses by up to 35 px, 3.9 px on average, and the eyes seem to come off the head. The default is off by at most 2.0 px, 0.07 px on average (tested).
- The check of the end poses does not move the expression. Render a face with raised eyebrows, smiling eyes and open mouths separately and zoom in on the places where the eyebrows and the mouth were, to see that no lines are left there.
- `fit --measure` tells whether the outer ends of the hair layers stay inside the canvas at the end poses. Look once more with wind and hair sway turned on.
- Zoom in at least three times below the ear and on the jaw line, the corners of the mouth and the area around the eyes.

Do not compare pixels with an original, because the stacked picture is the original. Compare only the stacked picture with the engine's rendering at rest. In the test the mean difference was 0.003, and 0.002 % of the pixels had a channel difference above 8. Put the stacked picture next to the concept instead and compare the impression, the hairstyle and the colours.

### Strength of expressions

Use the expression values in [section 5 of splitting artwork](artwork-split.en.md#expressions). An angry face made only by lowering the eyebrows is weak and looks sulky, while raising every part together soon becomes too much. These are the values the user judged as weak, right and too strong in the test. Lengths are px on a face with an iris radius of 30 px and a mouth 150 px wide.

| Part | Weak | Right | Too strong |
|---|---|---|---|
| Inner end of the eyebrow down · outer end up | 11 · 6 | 16 · 8 | 24 · 12 |
| Inner ends of the eyebrows drawn together | 0 | 5 | 12 |
| Upper eyelid lowered further on the nose side | 0 | 15 % | 30 % |
| Corners of the mouth down | 9 | 15 | 27 |
| Crease between the eyebrows | none | none | two short lines |

The slanted upper eyelid is what makes the character glare. Keep one strength value per expression and multiply every part by it; then the strength can be settled with the user without changing pictures or code. With closed eyes, draw the blush above the eye layers. Below them its upper part is cut off.

## 6. Get approval and hand over

Show the concept, the stacked picture, four end poses and a picture of the pieces laid out one by one. **Once the user approves the stacked picture, that set of pieces is the artwork.** Report how it differs from the concept, which pieces were redrawn and how often, and which defects remain.

Later changes are made piece by piece. To change the hairstyle, redraw only that hair piece; to add an expression, make only new face parts from the base.

Turns beyond ±15° are not possible with this method either. For angles that change the outline of the face, start with a separate concept for that angle.
