# Generation prompts for drawing artwork for rigging

[한국어](artwork-draw-prompts.md)

Image generation prompts for [drawing artwork for rigging](artwork-draw.en.md). Generate one picture at a time. Replace the square brackets to fit the character. Set the same aspect ratio for every picture (starting value 3:4 portrait).

> The prompts generalise sentences tested with three characters. The concept of the existing character added the paragraphs about pose and hair construction to its original prompt; asking only for a "clear margin" left too little room, so it now says one seventh of the width. The new character uses the second picture made with the prompt for a new character; the height of the ear and the empty paper above the hair were added after the first picture. The sentence about the far ear in the base was added for the redraw and passed, and the redraw prompt corrected one picture of front strands at the first attempt. The neck shading was tested with the first character only. The prompt for candidates was used on 2026-12-25 to draw twenty characters on one sheet. The expression sentence ("Expression:") was added on 2026-12-26 after the third character had come out smiling. It was tested with twenty candidates and with concepts of new characters, not yet with the concept of an existing one. Sentences marked "untested" have not been used yet.

## Several candidates

Use this without an input picture and set the aspect ratio to 4:3 landscape. In each cell put the face shape first, then hair, eyes and temperament. Add the numbers [after the picture is made](artwork-draw.en.md#choosing-a-candidate).

```text
Draw one landscape character sheet with exactly [20] different original [anime heroines], all clearly adult [women] in their early twenties, in a strict grid of [5] columns and [4] rows. Every cell has the same size and holds one head-and-neck portrait, centred, at the same scale. Plain flat very light grey background everywhere, a clear empty gap between neighbouring portraits, nothing overlaps into another cell, no frame lines.
THE POINT OF THE SHEET IS FACE SHAPE: every [woman] has a clearly different face outline, so that the silhouettes of the jaw, cheeks and chin tell all [20] apart even without hair. Do not give them all the same pointed oval. Differences are plain to see but natural and beautiful, no caricature. Hair leaves the cheeks, jaw line and chin visible.
All: a mild three-quarter view turned slightly to the [left/right] side of the picture, head upright and level, eyes open looking at the viewer, mouth closed, the ear at the [right/left] side of the picture visible, no hair over eyes, nose or mouth, simple modest collar, no earrings, glasses or hats. Leave the top left corner of every cell empty.
Every portrait has the same neutral, relaxed resting expression: the closed mouth is one nearly straight line with its corners level with its middle, no smile, cheeks at rest, eyebrows relaxed, neither sad nor stern. Differences in temperament show in the shape of the eyes and eyebrows, not in the mouth.
Style: [line, colouring, texture].
Row 1, left to right:
- [ROUND face, full circle, plump cheeks, no chin point; brown bob, large round amber eyes, soft open look].
- [LONG OVAL face, slender, high forehead; long straight black hair, almond violet eyes, calm and elegant].
[one line for every cell]
No text, no numbers, no letters, no logo anywhere in the picture. The highest available resolution and detail.
```

Examples of face shapes. Name the widest part, the cheeks and the tip of the chin together.

```text
SQUARE face, wide jaw with visible corners, broad flat chin
INVERTED TRIANGLE face, straight cheek lines to a narrow pointed chin
DIAMOND face, narrow forehead, prominent wide cheekbones, narrow chin
SHORT WIDE face with a large forehead, low-set features and puffy lower cheeks, tiny button chin
PEAR face, narrow temples, widest at the soft lower cheeks, wide round jaw
LONG RECTANGLE face, nearly parallel sides, firm squared chin
SLIM TEARDROP face, long distance from mouth to a slender rounded chin
```

## Concept

For an **existing character**, attach its original artwork, keep the style and face paragraphs of the prompt that made it, and add the text below. Leave out the composition paragraph of the original prompt.

```text
- One clearly adult [woman/man], [age] years old: head, neck and shoulders. Vertical 3:4 picture. The whole hair is inside the picture with empty margins of about one seventh of the picture width at the left and right of the head, and a clear margin at the top.
- A gentle three-quarter view turned slightly toward the [left/right] side of the picture, the same side as in the attached picture. The head is upright and level: the line through both eyes is horizontal, no sideways tilt, chin neither raised nor lowered, camera at eye height. Neck vertical and relaxed, shoulders level. Eyes look at the viewer and are open with most of the iris visible. Lips closed.
- Expression: neutral and relaxed, the resting face of someone who is listening. The closed mouth is one nearly straight line with its corners level with its middle: no smile, no raised corners, no pout. Cheeks at rest, eyelids not narrowed by a smile, eyebrows relaxed. Not sad, not stern. The temperament shows in the shape of the eyes and eyebrows, not in the mouth. If the attached picture smiles, do not copy the smile.
- Plain flat [colour] background; no scenery, splatter, border or text.
The [woman/man] in the attached picture, the same person drawn large in full detail: keep the face, [identifying features], the temperament and the hand of the drawing. [Hairstyle]. [Clothing].
The hair will later be lifted off in separate paper layers, so its construction is clear although it looks loose and natural:
- the back hair: [the long waves behind the neck and shoulders at both sides];
- the crown: [the braids with the parting];
- the loose front strands at the left side of the face, which all spring from one place at the left temple and fall in front of the ear, cheek and neck;
- the loose front strands at the right side of the face, which all spring from one place at the right temple and fall beside the cheek and neck.
The front strands may cross each other inside their own group. They do not weave in and out of the back hair or the crown, and no strand crosses the eyes, the nose or the mouth. Every strand, also the thinnest, is one unbroken line from root to tip. The jaw line and the front of the neck stay visible.
```

For a **new character**, use this without an input picture.

```text
Draw a half-length portrait of [age group, an adult], [identifying features: face, eyes, eyebrows, beauty marks, temperament], as the design picture for a 2D animation rig.
Pose: a very mild three-quarter view turned slightly toward the [left/right] side of the picture (about 15 to 20 degrees). The head is upright and level: the line through both eyes is exactly horizontal, no sideways lean, chin neither raised nor lowered, camera at eye height. Neck vertical and relaxed, shoulders level. Eyes look straight at the viewer, open with most of the round iris visible. Mouth closed. The ear nearest to the viewer, at the [right/left] side of the picture, is fully visible: its top is level with the upper eyelid and its lobe is level with the tip of the nose.
Expression: neutral and relaxed, the resting face of someone who is listening. The closed mouth is one nearly straight line with its corners level with its middle: no smile, no raised corners, no pout. Cheeks at rest, eyelids not narrowed by a smile, eyebrows relaxed. Not sad, not stern. The temperament shows in the shape of the eyes and eyebrows, not in the mouth.
Hair: [hairstyle and colour]. The hair is designed as four separate large shapes that could be lifted off one by one like paper cut-outs: (1) the back hair behind the head and neck, (2) the crown and fringe on top of the head, (3) one bundle of front locks at the left side of the face, (4) one bundle of front locks at the right side of the face. The two front bundles start under the crown, hang freely in front of the ear and cheek and end in tapered tips. The bundles never weave through the back hair or through each other. Every strand, also the thinnest, is one unbroken line from root to tip and clearly belongs to one of the four shapes. No hair in front of the eyes, nose or mouth. The jaw line and most of the neck stay visible.
Light: soft and even.
Clothing: [clothing]. The neckline is clearly below the neck and lies flat on the shoulders and chest.
Style: [line, colouring, texture]. Plain [colour] background without any pattern. Head, neck and shoulders fill the picture, the whole hair is inside the picture with empty margins of about one seventh of the picture width at the left and right of the head and clear empty paper above the hair, about one twelfth of the picture height. No text, no border.
```

### Keeping the face shape

Tested with the round face of the third character. Add it to any concept prompt right after the description of the character. For a character chosen from candidates, cut out the cell and attach it as a reference picture.

```text
FACE SHAPE, the most important feature: [height of the forehead; where the face is widest; cheeks; jaw; chin; how low the eyes, nose and mouth sit]. Keep exactly this outline and these proportions. Do not turn it into the usual pointed oval. Natural and attractive, no caricature.
```

### A lavish style

Tested with the third character. At that time the smile was among the things to keep, and it stayed in the result, so it was taken out. The expression follows the sentence in the concept prompt. When a character chosen from candidates is drawn large as a concept, attach the chosen cell as a reference picture and add this after the description of the character. The texture of the hair may be lavish; the borders of the pieces stay simple.

```text
KEEP FROM THE REFERENCE, do not redesign: [face, cheeks, eyes, hairstyle, clothing], the same drawing hand, line and colouring. Do not copy the expression of the reference if it smiles.
Hair: four separate large shapes that could be lifted off like paper cut-outs: (1) the back hair behind the head and neck, (2) the crown and fringe with natural volume, the fringe standing slightly off the forehead, (3) one front lock at the left side of the face, springing from one place at the left temple, (4) one bundle at the right side of the face, springing from one place at the right temple. They never weave through each other. Clean outer edges. INSIDE the shapes the hair is lavishly rendered: many fine flowing strands, layered light and shadow, glossy highlights.
Eyes are the highlight: brilliant jewel-like irises with several layers of [blue], fine radiating lines, dark upper rim, glowing lower part, sparkling reflections, elegant separated lashes, fine double eyelid line.
```

### Correcting strands and eyebrows

Tested with one new character. Use it when the concept is good but a strand covers the eyelashes or the eyebrows seem to frown. The input is the concept. Keep only the lines you need.

```text
Edit the attached illustration. The same woman, same face, same pose, same colours, same line and colouring style.
Change only this:
- The lock at the left side of the face hangs a little further left, in front of the ear, so that a strip of bare skin separates it from the outermost eyelashes. The same at the right side. No hair touches or covers any eyelash.
- The fringe keeps its slender strands of different length with fine tapered points, but they end above the eyebrows. Both eyebrows are visible from end to end.
- The eyebrows: same colour, thickness and length, but relaxed: a soft gentle arch whose inner end is not lower than its outer end. No frown.
Everything else stays exactly the same. No text, no border.
```

"Make the fringe shorter" alone gives blunt ends. Ask for fine tips of different length as well.

### Making a smiling concept neutral

Untested. Use it when the concept already smiles; attach it as the input and correct only the expression.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, hair, shoulders, clothing, background, line and colouring style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the expression to a neutral, relaxed resting face: the closed mouth is one nearly straight line with its corners level with its middle, at the same place, with the same width, lip colour and line. No smile, no raised corners, no pout, neither sad nor stern. [If the eyes smile too: the lower eyelids are relaxed and no longer pushed up.] The shape and colour of the eyes, the eyebrows, the nose, the blush and the face outline stay exactly the same.
```

### Curly hair

Untested. Add it to the end of the paragraph about hair.

```text
The curls are a few large clear clumps, not many thin rings. No curl forms an open loop through which the background shows. No curl tip lies over the outer corner of an eye, the cheek or the ear lobe. The eyebrows are not drawn through the fringe.
```

## Base

The input is the concept picture.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, clothing, plain [colour] background, same line and colouring style. Do not shift, zoom or redraw anything that is not mentioned.
Change only this: remove ALL hair completely ([every part of the hairstyle]), as a clean character-art construction layer. Show the bare smooth head as a natural skull shape with plain skin and one clean outline, the complete forehead, both temples, the complete ear nearest to the viewer at the [left/right] side of the picture with its full outline and inner folds, the full jaw line on both sides, the full neck with both outlines and both shoulders. The other ear, at the [right/left] side of the picture, is completely hidden behind the head: there the outline runs as one smooth unbroken curve from the skull over the temple and the cheek to the jaw, with nothing sticking out. No stubble, no hairline, no cap. The skin is evenly lit: remove the cast shadow of the chin on the neck and every cast shadow of the hair on the forehead, cheeks, ear, neck and shoulders. Keep the lines of the collarbones. Eyes, eyebrows, eyelashes, nose, mouth, blush, freckles and beauty marks stay exactly the same. The neckline and shoulders of the clothing that were covered by hair are completed. The background is plain and empty.
```

## Neck shading

Use this only when the shading of the neck and collarbones disappeared from the base. The inputs are the base and the concept picture, in this order. Take only the skin of the neck from the result and match its average skin colour to the base. Keep the pixels of the base within 3 px of the outline, otherwise the outline doubles.

```text
Edit the FIRST attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head, face, ear, neck outline, shoulders, clothing and plain background, same line and colouring style. Do not shift, zoom or redraw anything that is not mentioned. No hair is added.
Change only the bare skin of the neck, collarbones and upper chest: paint the same soft modelling that this skin has in the SECOND picture (the finished illustration of the same character, same position and scale). That means: [the washes along the neck muscles, below each collarbone, along the inner edge of the collar]. Exactly the tone and strength of the SECOND picture.
Do NOT paint the cast shadow of the chin: directly below the jaw line, down to half of the neck, the skin stays bare light colour. Do NOT paint shadows of hair. The face, ear, eyes, lips and clothing stay exactly the same.
```

## Face parts

Use [closed eyes and open mouth](artwork-split-prompts.en.md#closed-eyes-and-open-mouth-alt), [speaking mouths](artwork-split-prompts.en.md#speaking-mouths-e-i-o), [smiling eyes](artwork-split-prompts.en.md#smiling-eyes-joy) and [colour map without hair](artwork-split-prompts.en.md#colour-map-without-hair-segb) from the [prompts for splitting artwork](artwork-split-prompts.en.md). The input is the base.

Add the matching line to the end of the prompt if the ends of the closed eyes do not match the open eyes or the inside of the mouth came out blurred. Untested.

```text
eyes: The closed lash line starts and ends at exactly the same inner and outer corners as the open eye, has the same thickness and colour, and keeps the same lash tufts in the same order at the outer corner.
mouth: Inside the mouth the parts are clearly separated: the upper teeth are one clean light band with a crisp lower edge, below it the dark mouth interior, and the tongue is one simple shape with a clear edge. The teeth do not touch the tongue.
```

## Hair pieces

The inputs are the concept picture and the base, attached in this order. Put one of the sentences below into `[piece]` and choose a `[key colour]` that does not occur in the piece.

```text
The FIRST attached picture is the finished illustration of a character. The SECOND is the same character without hair, at exactly the same position and scale.
Draw ONE separate hair piece of the FIRST picture for a 2D animation rig, alone on a perfectly flat solid [key colour] background. Same canvas, same scale and same position as in the FIRST picture, so that the piece fits when it is laid over the SECOND picture. Exactly the hand of the FIRST picture: [line, colouring and hair colours].
The piece: [piece]
Follow the FIRST picture strand by strand wherever the piece is visible there. Draw the piece COMPLETE, as if everything in front of it had been lifted away: the parts that are hidden in the FIRST picture are painted with the same care, with clear flowing strand lines, never as a flat or blurred area.
Every curl, also the thinnest, is one unbroken line filled with hair colour from its root in this piece to its tapered tip: no dashes, no beads, no double broken outline, no floating fragments.
Nothing else is in the picture: no face, no skin, no ear, no neck, no clothing, no other hair, no shadow, glow or tint on the background. The gaps between strands show the pure [key colour] background. No [key colour] in the hair, no white or paper-coloured edge around the hair.
```

Sentences for `[piece]`. Replace the square brackets to fit the hairstyle. They are written for a character whose left ear shows. If the right ear shows, exchange the descriptions of `lockR` and `lockL` that pass the ear and the neck. If the side strands of the crown run on into the back hair, add "[the side strands] run on to their natural tapered tips, no straight cut" to `crown` (untested). The roots of the front strands stick out like horns even when they close in a narrow end as the prompt asks, so [put them under the crown](artwork-draw.en.md#2-decide-the-pieces).

```text
back: the BACK HAIR only: [the long loose waves] that fall behind the neck and behind both shoulders. At the left side of the picture [the mass from behind the ear down to the shoulder with its loose curls on the outer edge]; at the right side [the waves behind the cheek and neck down to the shoulder]. Both sides are ONE continuous mass that also fills the whole area where the head and the neck are, with strands flowing down from the top of the skull to the shoulders. Leave out the crown on top of the head and leave out the loose front strands that fall in front of the ear, cheek and neck.
crown: the CROWN only: the hair on top and at the sides of the head from the hairline backwards: [the parting, the hair swept back from the forehead and temples, the braid, the hair beside and above the ear, the thin loose curls on the outline]. Its front edge follows the natural hairline on the forehead and temples with fine hairs. Where the face, ear and neck are there is empty background. It ends at the height of the ear in soft tapered locks. Leave out the long hair behind the neck and shoulders and leave out the loose front strands that hang in front of the ear, cheek and neck.
lockR: the RIGHT FRONT STRANDS only: the loose strands at the right side of the face, thick and thin together, that spring from the right temple, fall beside the cheek and end in tapered tips [above the shoulder]. They are one connected group with one common root at the temple; the root continues a little upward under the crown and closes in a narrow end. Leave out the crown and the hair behind the cheek and neck.
lockL: the LEFT FRONT STRANDS only: the loose strands at the left side of the face, thick and thin together, that spring from the left temple, fall in front of the ear, beside the cheek and jaw and over the neck down to their tapered tips [above the collar]. They are one connected group with one common root at the temple; the root continues a little upward under the crown and closes in a narrow end. Leave out the crown, the hair beside and behind the ear and the long hair behind the neck.
```

## Redrawing a piece

Use this only for a piece with a defect. The inputs are the concept picture, the base and the defective piece, in this order. Add the text to the end of the hair piece prompt.

```text
The THIRD attached picture is an earlier attempt at this piece. Keep its position, scale, shape and colours. Correct only this: [defect, e.g. the lower end is cut off in a straight line; the area behind the neck is a flat colour without strands; a second lock that does not exist in the FIRST picture covers the front of the ear: leave it out, so that the ear stays free].
```
