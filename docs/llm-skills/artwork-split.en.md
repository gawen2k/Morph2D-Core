# Splitting artwork

[한국어](artwork-split.md)

Split a single-picture character portrait into movable layers. **Pixels of the artwork come from the artwork; generated helper pictures only fill what was covered and invisible.** The picture as a whole is never redrawn with shapes.

[Generation prompts](artwork-split-prompts.en.md) · Specifications in Korean: [parallax portrait conversion](../specs/parallax.md) · [layered rigging and playback](../specs/layered.md) · [external texture rendering](../specs/external-textures.md)

If the character is new or may be redrawn, use [drawing artwork for rigging](artwork-draw.en.md) instead. This procedure is for keeping the shapes of an existing picture.

The scope is a character portrait that shows the head, neck and shoulders. It was tested on three-quarter views with one visible ear. Do not apply the numbers in this document directly to frontal views, full bodies, animals or profiles.

The repository has no automatic splitter for this procedure yet. `artwork.split_layer` is a separate tool that cuts parts along paths and does not read colour maps or helper pictures. At the steps that need an automatic splitter, say that it does not exist and ask the user whether to use a temporary implementation or add one to the repository.

## 1. Judge the pose first

The 0° of the rig is the pose of the artwork, not a frontal view. Splitting tilted artwork as it is causes two problems.

- The direction in which the head turns does not match the axis of the face. If the eye line leans by r°, a fraction sin r of the sideways motion leaks into the vertical direction of the face: 9 % at 5° and 29 % at 16.6°.
- The usable range is lopsided. A head that is already raised has no room to rise further, and setting it upright needs a crown and a front of the chin that were never drawn.

Measure the following before making helper pictures. The centre of an eye is the centre of the iris, not of the eyelids. All distances except the direction are measured at right angles to the eye line.

| Item | How to measure | Pass |
|---|---|---|
| Sideways lean | Angle between the line through both eye centres and the horizontal | within ±5° |
| Lowered or raised | Eye line to the centre of the ear ÷ eye line to the centre of the mouth | 0.25–0.50 |
| Direction | Midpoint of the eyes to the tip of the nose along the eye line ÷ distance between the eyes | 0.22 or less recommended |
| Expression | Look | Eyes open with most of the iris visible, mouth closed, a [neutral expression](artwork-draw.en.md#neutral-expression) without smile or frown |
| Covering | Look | No strand crosses an eye, most of the jaw line and neck visible |
| Strands | Zoom in three times | Thin strands and flyaway hairs continuous from root to tip |

The numbers are **provisional**, taken from five pictures of three characters. There was no sample with a lowered head, so the lower limit on that side is unverified. If the ear is covered or its position is exaggerated by the style, judge by whether the nostrils and the underside of the chin are visible (raised) or a large area of the crown is visible (lowered), and record the reason. If the numbers and the eye disagree, show the user both.

| Picture | Sideways lean | Ear height | Direction | Verdict |
|---|---|---|---|---|
| A original | 3.9° | 0.40 | 0.21 | pass |
| B original | 16.6° | 0.43 | 0.24 | fails, leans sideways |
| B neutral | 0.7° | 0.29 | 0.07 | pass |
| C original | −4.9° | 0.64 | 0.27 | fails, head raised |
| C neutral | 1.3° | 0.40 | 0.18 | pass |

Do not use the ratio of eye-to-nose and eye-to-mouth distance. It is 0.62 for both the original and the neutral picture of B, so it follows the features of the face and not the pose. Use it only to compare two pictures of the same character.

## 2. Make a neutral picture when the artwork is out of range

Do not throw away artwork that fails, and do not continue with it as it is.

1. Make a neutral picture of the same character with the [neutral pose prompt](artwork-split-prompts.en.md#neutral-pose). A mild three-quarter view is the default. A frontal view looks flatter, and the assembler does not accept two ears. If the purpose is a motion that must be equal on both sides, such as shaking the head, read [motions and pose](artwork-draw.en.md#motions-and-pose) first.
2. Measure it again with the table in section 1.
3. Show it next to the original and **get the user's approval.** List what changed: shape and colour of the eyes, eyebrows, beauty marks and freckles, jaw line, hairstyle, clothing, expression. A redrawn face is never exactly the original.
4. Use the approved picture as the new base artwork. Keep the earlier artwork to compare the impression and the pose.

Bring the original pose back through motion. These limits were found with the neutral pictures.

| Motion | Result |
|---|---|
| Sideways tilt 16° + turn 12° | Pose and impression come out close to the original |
| Raised 10° | Holds together, but does not feel as raised as the original |
| Raised 14° or more | The nose gets long and the seam at the side of the neck shows |

If a strongly raised or lowered head is essential, make separate artwork for that view.

## 3. Make the helper pictures

Before sending the artwork to an external generation service, name what is sent and why and confirm approval. Do not send pictures whose usage rights are unclear. The tests used artwork of 1086×1448. If yours is smaller, first make a high-resolution picture with the same composition and measure the pose again.

Redrawing at a higher resolution can turn thin continuous strands into dotted lines or beads. Compare with the small original side by side at three times the size. Strands that are already broken in the base artwork cannot be repaired by splitting. Repair the base artwork with the [strand repair prompt](artwork-split-prompts.en.md#strand-repair), have the user confirm that face and pose are unchanged, and only then make the helper pictures.

| Name | Input | Content | Use |
|---|---|---|---|
| bald | artwork | All hair removed | Restores forehead, ear, jaw, neck |
| nolock | artwork | Only the hanging front strands removed | Tells the hair mass from the strands |
| alt | artwork | Eyes closed, mouth open | Blinking and the "ah" mouth |
| e, i, o | artwork | Only the mouth changed to "eh", "ee", "oh" (3 pictures) | Speaking mouths |
| joy | artwork | Only the eyes closed to smiling crescents | Smiling eyes |
| seg | artwork | Flat colour map of the parts | Areas of hair, clothing, face |
| strand | artwork | Flat colour map with every strand continuous from root to tip | Areas of front strands and flyaway hair |
| inner | artwork | Face, ear, neck and clothing removed, only the hair left. Covered hair painted as strands | The part of the inner shade covered by face and neck |
| segb | bald | Flat colour map of the parts | Areas of face, nose, iris, lips |

If the character does not need to speak or change expression, skip e, i, o and joy. Make inner only if a wide dark area without strands appears beside the cheek at the end poses ([the end of the covered shade](#strands-beside-the-jaw)). Make segb after bald is finished. The rest can be made in parallel. Check that every picture has the size of the artwork and that the outlines match when laid over it. If the pose changed, do not correct it in the splitter; make that picture again. It is common that the pose is the same and only the outline of the neck is shifted by a few pixels; fix that by [matching the outlines](#matching-the-outlines).

## 4. Split

From bottom to top:

```text
paper · back hair · inner shade of the hair · neck · shadow below the chin · clothing · ear · face skin · blush (hidden) · nose
lower lip · upper lip · four speaking mouths (hidden)
per eye: skin around the eye · white · iris · eyelashes · closed eye (hidden) · smiling eye (hidden)
eyebrows · hair at the nape · crown · flyaway hair · right strands · left strands
```

- Restore the rear layers first. For each layer above, derive colour and alpha from the difference between what is already stacked and the artwork. Do not cut along the borders of the colour map as they are.
- Match the skin and paper colours of the helper pictures to the artwork before using them. Pixels visible in the artwork always win.
- Fill the back hair without a break below the face, the neck and the front strands. Covering a gap along the outline with a thin band makes the band move on its own when the head turns. Continue it below the neck and other covered places as described in [back hair](#back-hair).
- The paper layer fills everything behind the figure and keeps no trace of its outline. Follow [paper background](#paper-background).
- Extend the neck up to below the chin, but not beyond the continuation of its own outline. If it is widened along the jaw line it sticks out sideways when the head turns.
- Separate the front strands and the flyaway hair in the order given in [hair strands](#hair-strands). Alpha from differences is used only at the outer edge of a strand. For strands that come out from behind the jaw and a jaw line covered by strands, follow [strands beside the jaw](#strands-beside-the-jaw).
- The outlines of the face and neck belong to the skin layers. Return bits of outline that got into a hair strand to the skin layer.
- Continue the ear a little below the face (tested 7 px). Limit the shade behind the cheek to what the face covers.
- Leave no pixel of the eyelash layer inside the eye opening. It becomes an afterimage of the iris when the gaze moves. Measure the upper and lower line of the opening per column and join them smoothly.
- Fill the iris to a full circle including what the eyelids cover, and draw it only inside the white. Take the missing parts from a nearby angle at the same radius.
- Add anything that is not in the list above, such as earrings, glasses or hats, as a layer of its own.

The pixel values below are for a width of 1086. Scale them for other sizes.

### Matching the outlines

The outline of the neck in a helper picture is often off. For the three test characters the median offset on one side was 2.5 px, 16 px and 19 px. Used as it is, the neck line breaks, and skin-coloured gaps or black fragments appear beside the neck.

1. At every point of the neck outline measure the brightness along the normal. The edge is where it passes halfway between the brightness of the skin and the darkest value. A fixed difference in brightness mistakes faint shadows for the line.
2. Compute the offset between the edges in the artwork and in the helper picture. Leave out points covered by strands and interpolate from their neighbours.
3. Move the helper picture and its colour map by the same amount. Measure once more in a narrow range and check that the median on the left and right is within 1 px.
4. Measure the width and colour of the outline visible in the artwork and redraw the sections that came from the helper picture with those values. Continue the upper part that disappears behind the ear and jaw with the position and slope of the visible section.
5. Where the chin of the helper picture goes beyond the jaw line of the artwork, turn the surplus into neck.

### Hair strands

If strands are picked only by their colour difference from what lies below, the sections over hair of a similar colour are lost. At rest the pixels left in the back hair seem to fill them, but when the head turns every fragment moves differently and the strand breaks. The colour map of the parts often paints these sections as back hair too. So decide the path of each strand first with the strand map (strand).

1. **Combine the areas.** Accept a fragment of the strand map as a strand if at least 25 % of it overlaps the front strands in the colour map of the parts, or if front strands and paper together make up at least 60 %.
2. **Filter with the artwork.** The strand map is a few pixels off. Leave out a pixel if in the artwork it equals the paper, the clothing, bare skin or the hair below. Exclude eyes, eyebrows and lips as well.
3. **Own the whole path.** The inside of a strand goes into the strand layer as opaque pixels, whatever lies below. If the opaque area is found by shrinking the strand by 3 px or more, nothing remains of thin strands. Shrink by only 1 px. Close gaps of up to 3 px with the strand colour.
4. **One strand stays in one layer.** Do not cut through the middle of a strand at a height or left-right limit. Divide left and right strands only at the root at the parting.
5. **Send the rest back.** Differences that are not strands go to the layer they lie on (face, neck, nape or crown) so that they move with it. A small bit of hair on the skin that touches a strand is attached to the strand. A short loop attached to the hair mass by 90 % or more goes to the hair mass.
6. **Fill below.** Fill the back hair within about 30 px around the neck and face with pixels of the artwork. Put these pixels into a layer behind the neck. In a layer in front of it they cover the neck when the head turns.

With the three test characters this order reduced the fragments in the strand layers from 73, 224 and 130 to 25, 61 and 31. A fragment is a group of at least 6 px with alpha above 128 connected in 8 directions, counted in the left and right strand layers and added up. The second character came to 35 after its base artwork was redrawn with continuous strands. The other two rose to 31 and 45 after the fragments beside the jaw and the gaps between strands were repaired. The count is for watching changes between versions. If it rises, look at a picture of the strand layers alone to see whether the new fragments are broken strands. The share of strand pixels held by the strand layers rose from 82–92 % to 94–99 %.

### Strands beside the jaw

Beside the cheek and jaw, strands, the jaw line, the neck line and the back hair overlap within a few pixels. If a strand is split wrongly here, a grey band or a black fragment stays beside the jaw when the head turns.

- **Strands that come out from behind the jaw.** A strand whose root is covered by the cheek or jaw goes into the inner shade layer, which lies behind the face and neck, and moves in the same way as the front strands. In the front strand layer it covers the jaw line when the head turns.
- **Continue the root below the face.** Extend the colours of the strand visible outside the jaw line to the inside of the jaw, along the direction of the strand (tested up to 56 px). Do not pick up the ink-coloured pixels of the jaw line. The strand then does not look cut off at the jaw line when the jaw moves.
- **The jaw line below a strand.** Where a front strand crosses the jaw line, the line below it does not exist in the artwork. Decide its path, take the colours of the cross-section at right angles to the line from the nearest section not covered by a strand, and draw them along the line. Snap the path to the darkest place in the artwork (tested: search within ±5 px) and smooth it along the line. Leave the outside empty and fill the inside with the bare skin around it.
- **The shade beside a strand.** Keep the shade visible beside a strand as it is in the artwork and let it fade into bare skin over about 20 px below the strand. If it stops at the border, an angular mark shows when the strand moves.
- **The end of the covered shade.** When the head turns and tilts to the end, the covered part of the inner shade appears between the cheek and the front strands. It is a flat colour without strands, so if a lot of it appears it looks like a dark lump with a straight cut. Extending the shade further below the face or blurring its end does not help. In the test, extending it uncovered more of the hidden edge (cut edge from 184 px to 404–873 px, for another character from 562 px to 920–990 px). Blurring the end gave one character a paper-coloured gap beside the cheek and left the other with a separate grey band below the end. The cause is the missing strands, not the shape. Make a helper picture with the face, neck and clothing removed and only the hair left, and replace just the part of the shade covered by the head and neck with the strands of that picture. Do not replace anything on the outline of the face or outside it; that opens a gap beside the cheek at rest. At the end of the replaced area let the strands fade out over a long distance (tested about 60 px). If they stop at the border, blunt stumps of strands appear below the chin. For one test character the area without strands dropped from 4289 px to 1292–1737 px (measured with two generated helper pictures) and the difference at rest did not change. The number for the cut edge rises because new strands appear at the end poses (184 px to 777 px). Do not judge by that number alone; look at an enlarged picture. Make the helper picture with the [hair only prompt](artwork-split-prompts.en.md#hair-only-inner). It has no effect for characters where only a narrow strip of the covered area appears. For another test character the face moved only 5 to 6 px further than the shade at the end poses, and the straight-cut fragment beside the cheek stayed as it was with the same method (cut edge from 562 px to 572–652 px, area without strands about 150 px less). That fragment was shade already visible beside the cheek line in the artwork, so its shape remained even though the covered part was replaced.

### Back hair

The back hair has to be larger than what the artwork shows. When the neck and the strands move, what lies below them appears.

- **Continue it below the neck.** Extend the back hair visible below the ear to the inside of the neck (tested 46 px). Fill the colour from the back hair nearby and do not enter the area of the clothing. If the back hair ends at the neck line, paper shows between neck and hair when the head tilts.
- **Do so only if there is back hair on both sides of the neck.** Hair that is braided or tied down on one side does not pass behind the neck. If it is continued below the neck, the filled place appears as a detached dark fragment beside the neck when the neck moves away. In the test it was continued only if a mass of back hair visible below the ear (900 px or more) had more than 400 px on each side of the centre line of the neck.
- **Continue the strands into covered places.** Places covered by strands, neck or clothing and filled with a single colour look like stains when they appear. For every such pixel find the nearest visible pixel of the back hair and take the colour from the place mirrored about it. If the mirrored place is not visible hair, shorten the distance to 0.6 and then 0.3 of it and look again. In the test this was applied only within 70 px, keeping more of the filled colour the further away it was.
- Take strands only from pixels equal to the artwork (tested: channel difference below 14). Taken from filled pixels, stains spread.

### Paper background

If a trace of the figure's outline stays in the paper layer, it shows as a black fragment or grey smear when the neck or hair moves away from it.

- Treat the paper area of the colour map, shrunk by 9 px, as certain paper and fill the area behind the figure with its colour.
- Outside the certain paper, replace every pixel whose channel difference from the filled colour is above 9, together with the 2 px around it, by the filled colour and paper texture.
- Display the paper layer alone and check that no outline of the figure can be seen.

### Corrections set by hand

Where strands, jaw line, neck line and back hair overlap within a few pixels, an automatic rule can make the surroundings worse. In the test, rules that split the area around the jaw line automatically made the side of the jaw of one character and the neck of another worse, and were removed. Zoom into the artwork for these places only and set them by hand.

- Write a strand as points on its centre line with the width at each point, and the zone where it applies as a polygon. Inside the zone only what is within the width belongs to the strand; pixels that were in another strand layer are removed.
- Write the path of the jaw line, the zone and direction of strands behind the jaw, and areas to move to another layer in the same way.
- Keep the values as input data per character and run the splitter again. Corrections painted into the resulting layers are lost at the next split.
- Make a zone only as large as needed and soften its border. If skin is replaced by pixels of the artwork in a large zone, the border stays visible as an angular mark.
- The values fit only that artwork. Measure them again when the artwork or a helper picture is remade.

They were used for two of the three test characters: 4 strand centre lines, 2 sections of the jaw line, 1 bundle of strands behind the jaw and 11 small areas around them.

### Removing the paper colour

A bright line along the edge of the hair consists of pixels where the paper showed through and which stayed in a hair layer. When the head turns they move over dark hair and become a white line.

- Lower the alpha of paper-coloured pixels in the hair layers. Even where the artwork is close to paper, remove them if there is opaque back hair below.
- Do not put back hair, shade or crown into holes where the artwork shows paper. In the test, holes of 24 px or more were told apart.
- Fill large masses of back hair in the colour map completely and extend them 15 px below the front strands. Extend small masses only if they are away from the neck. Extending a small mass beside the neck leaves dark stains on the skin.
- Reclassify small masses of back hair that are not visible in nolock (tested: below 2500 px) as front strands.
- Within the band of the outline, accept as hair only the pixels that the colour map of the parts or the strand map marks as a strand.
- Do not apply the removal of paper colour and small fragments to the inside of strands. Thin strands would break again.

### Shadow below the chin

If the shadow stays on the neck, chin and shadow separate when the head is raised or lowered.

- Remove the shadow from the neck and fill it with the bare skin around it. Make the removed shadow a layer of its own.
- The shadow follows the chin with the same deformation as the face and is clipped to the neck.
- Continue the outline of the neck that was covered by the chin as well.

### Skin around the eyes

Keep the skin and shading around each eye in a single layer for the skin around that eye. The eyelash and eyebrow layers hold only hairs and lines. If skin is mixed in, a bright line appears at the original place when the eyelid or eyebrow moves.

## 5. Move

The values below are starting values set on the browser prototype with three characters. They are not specifications of engine features. Angles and shifts are relative to the neutral pose.

### Hair that touches the shoulders

If the back hair or the front strands reach below the top edge of the clothing, fix their ends to the shoulders. If they turn with the head all the way down, the hair lifts off the shoulders when the head tilts and the cut end, hidden by the clothing and never drawn, appears.

- From below the ear down to the shoulder, let the hair receive less and less of the head's rotation, shift, sway and wind, and keep it in place from the shoulder on. In the test the reduction started 40 px above the lower end of the ear and the motion stopped 40 px above the top edge of the clothing.
- Use the same values for the back hair, the hair at the nape, the front strands and the inner shade.
- If the inner shade reaches the shoulder, fix only its end. This layer is covered by the face beside the jaw; fixed from below the ear on, the covered part appears as a blurred band between jaw and hair when the face turns. In the test, if the lower end of the layer was below the line 40 px above the top edge of the clothing, the reduction started only 120 px above the height where the motion stops.
- For a short shade that does not touch the shoulder, use the same values as for the other hair. If it moves exactly like the face, the end hidden below the front strands sticks out between them.
- Do not apply this to hair that does not touch the clothing, such as an updo. In the test it was turned on only when the lower end of the back hair layer was below the top edge of the clothing.
- The motion of the neck ends above the top edge of the clothing (tested 20 px above). If it reaches below the collar, a skin-coloured band shows above the collar when the head tilts.

### Gaze

The limits are fractions of the iris radius R: 0.42R sideways, 0.23R up and 0.36R down. If the eyelids do not move when looking up or down, the gaze hardly seems to change. Open the eyes 30 % more at the upper end and 24 % less at the lower end. Turn the head up to 5° in the same direction as well.

### Speaking mouths

For Korean, split a syllable into its initial, vowel and final and choose the mouth by the vowel. A syllable takes about 0.165 seconds. ㅑ, ㅕ, ㅛ and ㅠ use the same mouth as ㅏ, ㅓ, ㅗ and ㅜ. For vowels that change shape, such as ㅘ, ㅝ, ㅟ and ㅢ, join two mouths and make the syllable a little longer. The table lists the Korean sounds that were tested with the nearest English sound; for other languages choose the picture by the shape of the mouth.

| Sound | Picture | Opening | Width |
|---|---|---|---|
| ㅁ, ㅂ, ㅍ (m, b, p), pause | closed mouth | 0 | 1.00 |
| ㅏ ("ah") | alt | 0.92 | 1.00 |
| ㅓ ("uh") | e | 0.72 | 0.90 |
| ㅔ, ㅐ ("eh") | e | 0.85 | 1.00 |
| ㅣ ("ee") | i | 1.00 | 1.00 |
| ㅡ (unrounded "oo") | i | 0.70 | 0.97 |
| ㅗ ("oh") | o | 1.00 | 1.00 |
| ㅜ ("oo") | o | 0.45 | 0.84 |

- Move opening and width with a spring and cross-fade two pictures for about 0.075 seconds only when the picture changes. A longer fade shows doubled lips.
- Align the area around the mouth in every mouth picture with the artwork. In the test, shifts within 1 px were enough. If more is needed, make that picture again.
- A mouth picture holds only the lips and the inside of the mouth. Leave out the nose and beauty marks.
- If the device has no speech synthesis or does not play it, run the captions and the mouth on the same timetable.

If only the mouth picture changes, the beauty marks, freckles and shading beside the mouth stay in place, and the mouth seems to move separately on top of the face. Move the skin around the mouth in the face layer together with the corners of the mouth. Do not cut out the beauty marks.

- **Follow the corners.** Relative to the box of the closed mouth, give the skin on each side 50 % of the distance by which that end of the current mouth box moved. Interpolate between the two ends. Vertically give it 45 % of the distance by which the centre of the box went down, reduced to 40 % of that in the middle of the mouth. When an expression raises or lowers the corners, give it about 60 % of that height. Use the same spring values as the mouth box so that the timing matches.
- **Fade with distance.** Reduce the motion with the distance from the box of the closed mouth until it is 0. It reaches 0 at 0.8 of the distance to the nose above and 0.9 of the distance to the tip of the chin below. Sideways it is 1.35 times the width left to the outline of the face, limited to 0.33–0.62 of the mouth width. Do not reduce anything over the first 30 % of that distance. If the reduction starts right beside the corner, beauty marks spread sideways. With 20 %, a mark 14 px beside the corner became 7 % wider on "oh" (11.5 px to 12.4 px); starting at 30 % made it 4 %. Marks placed at the same spot on the other two characters went from 27 % and 5 % wider to 25 % and 3 %. In return the motion just inside the outline of the face grew a little (from at most 1.5 px on "oh" to 1.7 px).
- **Leave the outline of the face alone.** Grow the motion from 0 at the outline to 1 further inside (tested: over 0.75 of the distance from the corner of the mouth to the outline, 12 to 45 px). If the outline moves too, the cheek line caves in on "oh" and a gap opens between cheek and hair.
- The nose and the eyes do not move. The chin follows only the jaw drop defined for it. The pictures of the lips and the inside of the mouth follow the mouth box as before.

In the test a mark 14 px beside the corner moved 9 px inwards and 8 px down on "ah", 18 px inwards on "oh", and 4 px outwards and 8 px up when smiling. For the other two characters a mark was placed at the same spot: 7 to 9 px on "ah" and 11 to 13 px on "oh". Changing the unreduced section from 20 % to 30 % kept these distances within 0.2 px. Measured with the same marks, the skin just inside the outline moved at most 1.7 px on "ah", "eh", "ee", "oh" and a smile, and at most 2.2 px on "oo", the narrowest mouth. The nose stayed within 0.5 px, and the tip of the chin did not move more than 0.5 px apart from the jaw drop.

### Expressions

An expression is a set of values per part, not a new picture of the face. Move between expressions by blending the values.

| Expression | Eyebrows | Eyes | Mouth | Other |
|---|---|---|---|---|
| Smile | slightly raised | 12 % less open | corners up, 5 % wider | faint blush |
| Joy | raised | smiling-eye picture | corners further up, 9 % wider | strong blush, head tilted 3° |
| Surprise | raised high | 28 % more open | "ah" shape a little less than half open, 15 % narrower | head raised 3° |
| Worry | only the inner ends raised, outer ends lowered | 6 % less open, looking down | corners down, 5 % narrower | head lowered 3°, tilted 2.5° to the other side |
| Anger | inner ends lowered and drawn together, outer ends raised | 12 % less open, upper eyelid 15 % lower on the nose side | corners down, 8 % narrower | faint blush, head lowered 4° |

- Do not make smiling eyes by bending the closed eyes; use the joy picture.
- A smile looks natural only if the eyes smile too. If only the eyebrows and the mouth smile, it looks put on.
- Clip the blush to the face.
- If the eyebrows of the artwork already look angry, worry and surprise come out weak. Adjust the eyebrow values per character.
- While the character speaks, keep adding the corners and width of the expression.
- The values that separate a weak from an excessive angry face are in [strength of expressions](artwork-draw.en.md#strength-of-expressions).

## 6. Review

First stack all layers again and compare with the artwork. Compare the final model with the SDK output as well. For a layered rig use [verify_rest](../specs/layered.md#다중-레이어-리깅-물리-및-검수); for a parallax portrait use `convert --pose rest:0,0,0` of the [parallax converter](../specs/parallax.md#실행). Measure by stacking the finished layer files, not with values the splitter reports on the way. Those miss the corrections that follow and come out smaller. For the three test characters the mean difference per channel was 0.9–1.4 and 2.3–3.7 % of the pixels had a channel difference above 8; the values on the way for the same pictures were 0.8–1.3 and 1.3–2.6 %. Matching the outlines, removing the paper colour, separating the strands and the rules after them reduce the defects during a turn but may raise the difference at rest a little. Between the version up to the separation of strands and the version with every rule in this document, the two characters with unchanged base artwork gained 0.2–0.3 in the mean and 0.3–0.4 percentage points in the share of pixels. If your values are above these ranges, find the place in a difference picture.

Next, display the strand layers alone on a flat colour that contrasts with the hair. Broken strands do not show in the picture with all layers stacked. Count the fragments and look for broken strands, translucent sections and bits of the ear or neck outline that got in. If the same place is broken in the artwork too, repair the base artwork, not the split.

Small numbers do not guarantee good motion. Narrow down where to look by counting [uncovered artwork](../specs/exposure.md) at the end poses with `convert --check` of the [parallax converter](../specs/parallax.md#실행). It reports cut hair edges, bands without strands, traces in the background, gaps between layers and parts that leave the canvas, with pose and coordinates. After a repair, `--baseline` tells whether anything got worse than in the previous version. The check does not see eyes, mouth and expressions, so view the following poses at full resolution as well.

| Pose | Defects to look for |
|---|---|
| Turn ±15° | White gaps beside the cheek and below the ear, a broken neck outline, skin-coloured gaps or black fragments beside the neck, a bright line along the edge of the hair, doubled outlines |
| Nod ±10° | A shadow detached from the chin, a gap below the chin, a stretched nose, hair sticking out above the shoulder |
| Tilt ±16° | Paper-coloured gaps between neck and back hair, cut ends of hair lifted off the shoulder, a skin-coloured band above the collar |
| Turn, nod and tilt to the end together: the four poses with turn and tilt to the same side and the nod in both directions | Paper-coloured gaps beside the shoulder and collar, seams between strands, hair cut off at the shoulder, bits of the background outline beside the neck, detached dark fragments beside the neck, a band without strands between jaw and hair |
| The four ends of the gaze | Afterimages of the iris, a flat white, a broken eyelid line, eyelids that do not move when looking up or down |
| Blink at 0.3, 0.5 and 1 | A bright band on the eyelid, doubled eyelashes, the iris showing through the lowered eyelid |
| The five mouth shapes and consecutive frames of a line | Doubled lips, m, b and p that do not close, cut beauty marks, bright stains around them, marks that stay in place while the mouth moves, marks spread sideways, a cheek line that caves in on "oh" |
| Every expression | A bright line below the eyebrow, blush outside the face, expressions that cannot be told apart |
| Hair sway to both sides | Gaps between strands and back hair |
| Turn ±15° together with hair sway | Strands broken in the middle, tips left alone on the neck or cheek, paper-coloured gaps between strands |

For every defect find the layer that holds the pixel and fix it at the splitting stage. Do not add a patch in front. After a fix, repeat the comparison at rest and all poses.

Rotation by shifting the picture according to depth is for the tested range of ±15° turn, ±10° nod and ±16° tilt. A rotation that changes the outline of the face itself needs artwork per angle.

## 7. Hand over

Show the artwork, the reassembled picture and the end poses side by side. Report the measured pose, whether a new neutral picture was made, the number of generated helper pictures, the difference after reassembly, the places and number of corrections set by hand, the remaining defects and what was not checked on a real device. Do not report results from a browser prototype as verification of the Morph2D engine.
