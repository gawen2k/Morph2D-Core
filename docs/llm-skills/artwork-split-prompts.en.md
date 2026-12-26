# Generation prompts for splitting artwork

[한국어](artwork-split-prompts.md)

Image generation prompts for [splitting artwork](artwork-split.en.md). Attach one input picture and generate one picture per prompt. Set the same aspect ratio as the input. Replace the square brackets to fit the character. Delete elements the character does not have and add missing ones such as glasses or jewellery.

## Neutral pose

Keep the side the artwork already faces. Describe the features concretely: eyes, eyebrows, beauty marks and freckles, nose, mouth, jaw line, hairstyle. The expression sentence ("Expression:") was added on 2026-12-26 and is untested.

```text
Redraw the person in the attached illustration ([age group, e.g. an adult in her twenties]) in a neutral reference pose for an animation rig. [Current deviation, e.g. She currently throws her head back.] Correct that.
Pose: a very mild three-quarter view turned slightly toward the [left/right] side of the picture (about 15 to 20 degrees), the same side the person already faces. The head is upright and level: the line through both eyes is exactly horizontal, no sideways lean, chin neither raised nor lowered, camera at eye height so that neither the underside of the chin and nostrils nor the top of the head is emphasised. Neck vertical and relaxed, shoulders level. Eyes look straight at the viewer, relaxed and open with most of the round iris visible. Mouth closed.
Expression: neutral and relaxed, the resting face of someone who is listening. The closed mouth is one nearly straight line with its corners level with its middle: no smile, no raised corners, no pout. Cheeks at rest, eyelids not narrowed by a smile, eyebrows relaxed. Not sad, not stern. The temperament shows in the shape of the eyes and eyebrows, not in the mouth. If the attached picture smiles, do not copy the smile.
The person must remain clearly recognisable: [identifying features]. Keep the facial proportions, colours and temperament.
Keep the same art: [line, colour, clothing, lower edge and background of the original]. Same framing: head, neck and shoulders, whole hair inside the picture with a small margin, similar head size.
For the rig, loose strands do not cross the eyes, the full jaw line and most of the neck stay visible. No text, no border.
```

## Strand repair

Use this only when thin strands in the base artwork are broken into dotted lines or beads. The input is the current base artwork. Enlarging the small original from scratch changes the face and pose, so repair only the strands with this edit. Compare the positions of eyes, nose, mouth, ear and collar with the picture before the repair.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the drawing quality of the loose hair: in the present picture the thin curls standing out from the outline of the hair and the strands hanging beside the face and neck are broken into dashes and beads, as if drawn with a dotted line. Repaint exactly those strands along the same paths, at the same places, with the same thickness and brown colours. Every loose hair strand is drawn as ONE continuous unbroken shape from its root to its tapered tip: two unbroken flowing contour lines with an even watercolor fill between them, or, for the thinnest single hairs, one unbroken solid ink line. No dashes, no dots, no beads, no broken or segmented outlines, no gaps, no scratchy fragments anywhere along a strand. The width of a strand changes only gradually. Where a strand passes in front of the hair mass, the ear, the jaw line or the neck it stays continuous and clearly readable.
Tidy the outer contour of the braids and the hair mass in the same way: smooth continuous edges without crumbs. The face, eyes, mouth, skin, neck, dress and paper stay exactly the same.
```

If there is a small original with continuous strands, attach it as the second input. In the test with one character the offset of eyes, nose, mouth, ear, neck and collar was within 1 px with one picture and 0 px with two. Change the object of the first sentence to `the FIRST attached illustration` and add the text below at the end.

```text
The SECOND attached picture is the small earlier version of the same drawing. Use it only as a guide for how the loose strands flow without interruption; do not copy its framing, scale, face or colours.
```

## Hair removed (bald)

The input is the base artwork.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only this: remove ALL hair completely (braids, bun, loose strands, hair behind the neck and on the shoulders), as a clean character-art construction layer. Show the bare smooth head as a natural skull shape with plain skin, the complete forehead, both temples, the complete ear nearest to the viewer with its full outline and inner folds, the full jaw line, the full neck and shoulders, and the plain paper where hair used to be. No stubble, no hairline, no cap. Eyes, eyebrows, eyelashes, nose, mouth, freckles and beauty marks stay exactly the same. The dress neckline and shoulders that were covered by hair are completed.
```

## Front strands removed (nolock)

The input is the base artwork. Change the description of the hairstyle to fit the character.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only this: remove the loose hanging front strands: every thin or thick loose lock that falls in front of the forehead, cheeks, ears, neck, shoulders or hangs free beside the face over the background. What remains is the tidy hair mass: the braided crown, the hair combed back from the hairline, and the hair that lies behind the ear and behind the neck. Where strands were removed, show the complete skin, complete ear, complete neck or plain paper. Face and dress stay exactly the same.
```

## Hair only (inner)

The input is the base artwork. Make this only for characters where a wide dark area without strands appears beside the cheek when the head turns and tilts to the end. The splitter takes only the places that the face, ear and neck covered from this picture, so the visible hair may differ a little from the artwork. The area of the hair is read from the difference to the paper colour. If the paper colour differs from the artwork or skin colour remains where the face was, make it again. Change the description of the hairstyle to fit the character.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, hair position, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only this: remove the person and keep only the hair, like a wig hanging in the air on the plain paper. The face, ears, neck, shoulders, skin and dress disappear completely. Every lock, braid and loose strand of hair stays exactly where it is, with the same shape and colours.
Where the face, the cheeks, the jaw, the ear and the neck used to cover hair, paint the hair that was hidden behind them: the inner side of the hair mass and the hidden continuation of the strands that hang beside the cheeks and under the jaw. Draw this hidden hair as individual flowing strands with clear strand lines in the same ink and watercolor style, in a darker shaded brown than the hair in front, and let every hidden strand end in a natural tapered tip, not in a straight cut. Places where no hair was behind the face become plain paper of the same colour as the background.
```

## Closed eyes and open mouth (alt)

The input is the base artwork.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the expression: both eyes gently and fully closed, with smooth upper lids and the lash line resting low, and the mouth naturally open as if speaking the vowel "ah", showing a little of the upper teeth and the dark mouth interior. Eyebrows, nose, chin, face outline, hair and everything else stay exactly the same.
```

## Speaking mouths (e, i, o)

The input is the base artwork. Make one shape per picture. For "ah" use alt.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the mouth: [mouth shape] The mouth stays centred at exactly the same place with the same perspective, lip colour, lip thickness and drawing style. No extra shadow or blush around the mouth. Eyes stay open exactly as they are. Eyebrows, nose, cheeks, beauty marks, freckles, chin, jaw line, hair and everything else stay exactly the same.
```

Sentences for `[mouth shape]`:

```text
e: she is speaking the vowel "eh" (as in "bed"): lips parted to a medium height, about half as open as a wide "ah", corners relaxed at the same width as now, the lower edge of the upper teeth visible, dark mouth interior with a hint of tongue.
i: she is speaking the vowel "ee" (as in "see"): lips only slightly parted in a thin horizontal opening, corners drawn slightly outward, the upper teeth visible as a thin even row, hardly any dark interior.
o: she is speaking the vowel "oh" (as in "go"): lips rounded and pushed slightly forward, clearly narrower than now, forming a small rounded oval opening with a dark interior and no visible teeth.
```

## Smiling eyes (joy)

The input is the base artwork.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the eyes: [she is laughing with her eyes]. Both eyes are fully closed into happy smiling crescents: each closed lash line is a clean dark arc that curves upward in the middle and down at both ends (like an upside-down "U", ∩ shape), with the same lashes at the outer corner, at the same position and width as the present eyes. Smooth skin above and below, no visible iris or white. Mouth stays closed exactly as it is. Eyebrows, nose, cheeks, beauty marks, freckles, chin, jaw line, hair and everything else stay exactly the same.
```

## Colour map of the artwork (seg)

The input is the base artwork.

```text
Turn the attached illustration into a flat segmentation map with pixel-exact alignment: same canvas, scale and position of every outline. Use only these solid flat colours with hard edges, no outlines, no shading, no texture, no gradients:
background paper = pure white #FFFFFF
face skin including forehead, nose, cheeks and chin = pure yellow #FFFF00
neck, chest and shoulder skin = orange #FF8000
ear = magenta #FF00FF
braided crown and hair combed back on the top and sides of the head = blue #0000FF
hair hanging or gathered behind the neck, behind the ears and behind the shoulders = dark green #006000
loose front strands that fall in front of the face, ear, neck or beside the face = bright green #00FF00
each eye opening (eyeball only, white and iris) = cyan #00FFFF
eyebrows = black #000000
lips = red #FF0000
dress including its collar trim = purple #600080
```

## Colour map without hair (segb)

The input is bald.

```text
Turn the attached illustration into a flat segmentation map with pixel-exact alignment: same canvas, scale and position of every outline. Use only these solid flat colours with hard edges, no outlines, no eyelashes, no shading, no texture, no gradients:
background paper = pure white #FFFFFF
head: bare skull, forehead, cheeks and chin down to the jaw line = pure yellow #FFFF00
nose (nose tip, nostrils and wings only) = bright green #00FF00
neck, chest and shoulder skin below the jaw line = orange #FF8000
ear = magenta #FF00FF
white of each eye inside the eyelids = cyan #00FFFF
iris with pupil of each eye, only the part visible between the eyelids = blue #0000FF
eyebrows = black #000000
upper lip = red #FF0000
lower lip = dark red #800000
dress including its collar trim = purple #600080
```

## Strand map (strand)

The input is the base artwork. The point is to paint every strand without a break, including the sections where it crosses the hair, the ear, the jaw line and the outline of the neck.

```text
Turn the attached illustration into a flat map of its loose hair strands with pixel-exact alignment: same canvas, scale and position of every outline. Use only solid flat colours with hard edges, no outlines, no shading, no texture, no gradients:
everything that is not hair (paper, skin, ear, face, dress) = pure white #FFFFFF
the tidy hair mass (braids, bun, combed-back hair, hair lying behind the neck and shoulders) = mid grey #808080
every loose strand = one pure saturated colour. A loose strand is any separate lock or thin hair that hangs or curls in front of the face, ear, neck, shoulders or hair mass, or stands out from the outline over the paper.
Paint each loose strand as ONE unbroken shape from its root to its very tip, at its true width, including the part where it passes in front of the hair mass, in front of the ear, across the jaw line and across the neck outline. Never interrupt a strand at such a crossing. Include the thinnest single hairs too, at their true thin width.
Neighbouring strands get different colours, chosen from red #FF0000, green #00FF00, blue #0000FF, yellow #FFFF00, magenta #FF00FF, cyan #00FFFF. Where two strands cross, the one in front stays continuous.
Leave the gaps between strands white or grey, as in the illustration.
```

## Reading the colour maps

The generator changes the colours of a colour map slightly. Classify by the nearest colour instead of an exact match and clean up small fragments. Beauty marks may be painted in the colour of the eyebrows, so check every fragment smaller than the two eyebrows separately.
