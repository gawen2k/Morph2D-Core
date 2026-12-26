# 리깅용 원화 생성 지시문

[English](artwork-draw-prompts.en.md)

[리깅용 원화 그리기](artwork-draw.md)에서 쓰는 이미지 생성 지시문이다. 한 번에 한 장을 만든다. 대괄호는 인물에 맞게 바꾼다. 출력 비율은 모든 그림에서 같게 지정한다(시작값 3:4 세로).

> 세 인물에서 시험한 문장을 일반화했다. 있는 인물의 구상은 원래 지시문에 자세와 머리 구조 문단을 더했고, 여백을 "clear margin"이라고만 적었을 때 모자라서 폭의 1/7로 고쳤다. 새 인물은 새 인물용 문장으로 그린 두 번째 장을 채택했다. 첫 장 뒤에 귀의 높이와 머리 위 여백을 적은 부분을 더했다. 바탕의 먼 쪽 귀 문장은 다시 그릴 때 더해 통과했고, 조각 다시 그리기는 앞가닥 한 장을 한 번에 고쳤다. 목 음영은 첫째 인물에서만 시험했다. 후보 지시문은 2026-12-25에 20명을 한 장으로 그릴 때 쓴 문장이다. 표정 문장("Expression:")은 셋째 인물이 웃는 얼굴로 나온 뒤 2026-12-26에 더했다. 후보 20명과 새 인물용 구상에서 시험했고, 있는 인물의 구상에는 아직 쓰지 않았다. "미시험"이라고 적은 문장은 아직 그려 보지 않았다.

## 후보 여러 명

입력 그림 없이 쓴다. 출력 비율은 4:3 가로로 지정한다. 칸마다 얼굴형을 맨 앞에 두고 머리, 눈, 성격을 잇는다. 번호는 [나온 뒤에 얹는다](artwork-draw.md#후보-고르기).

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

얼굴형 문장의 예다. 가장 넓은 곳, 볼, 턱 끝을 함께 적는다.

```text
SQUARE face, wide jaw with visible corners, broad flat chin
INVERTED TRIANGLE face, straight cheek lines to a narrow pointed chin
DIAMOND face, narrow forehead, prominent wide cheekbones, narrow chin
SHORT WIDE face with a large forehead, low-set features and puffy lower cheeks, tiny button chin
PEAR face, narrow temples, widest at the soft lower cheeks, wide round jaw
LONG RECTANGLE face, nearly parallel sides, firm squared chin
SLIM TEARDROP face, long distance from mouth to a slender rounded chin
```

## 구상

**있는 인물**은 원래 원화를 첨부하고, 그 원화를 만든 지시문의 화풍·얼굴 문단을 그대로 둔 뒤 아래를 더한다. 원래 지시문의 구도 문단은 뺀다.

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

**새 인물**은 입력 그림 없이 쓴다.

```text
Draw a half-length portrait of [age group, an adult], [identifying features: face, eyes, eyebrows, beauty marks, temperament], as the design picture for a 2D animation rig.
Pose: a very mild three-quarter view turned slightly toward the [left/right] side of the picture (about 15 to 20 degrees). The head is upright and level: the line through both eyes is exactly horizontal, no sideways lean, chin neither raised nor lowered, camera at eye height. Neck vertical and relaxed, shoulders level. Eyes look straight at the viewer, open with most of the round iris visible. Mouth closed. The ear nearest to the viewer, at the [right/left] side of the picture, is fully visible: its top is level with the upper eyelid and its lobe is level with the tip of the nose.
Expression: neutral and relaxed, the resting face of someone who is listening. The closed mouth is one nearly straight line with its corners level with its middle: no smile, no raised corners, no pout. Cheeks at rest, eyelids not narrowed by a smile, eyebrows relaxed. Not sad, not stern. The temperament shows in the shape of the eyes and eyebrows, not in the mouth.
Hair: [hairstyle and colour]. The hair is designed as four separate large shapes that could be lifted off one by one like paper cut-outs: (1) the back hair behind the head and neck, (2) the crown and fringe on top of the head, (3) one bundle of front locks at the left side of the face, (4) one bundle of front locks at the right side of the face. The two front bundles start under the crown, hang freely in front of the ear and cheek and end in tapered tips. The bundles never weave through the back hair or through each other. Every strand, also the thinnest, is one unbroken line from root to tip and clearly belongs to one of the four shapes. No hair in front of the eyes, nose or mouth. The jaw line and most of the neck stay visible.
Light: soft and even.
Clothing: [clothing]. The neckline is clearly below the neck and lies flat on the shoulders and chest.
Style: [line, colouring, texture]. Plain [colour] background without any pattern. Head, neck and shoulders fill the picture, the whole hair is inside the picture with empty margins of about one seventh of the picture width at the left and right of the head and clear empty paper above the hair, about one twelfth of the picture height. No text, no border.
```

### 얼굴형을 지키는 문장

셋째 인물의 둥근 얼굴에서 시험했다. 어느 구상에나 인물 설명 바로 뒤에 더한다. 후보에서 고른 인물은 후보 칸을 잘라 참고 그림으로 붙인다.

```text
FACE SHAPE, the most important feature: [height of the forehead; where the face is widest; cheeks; jaw; chin; how low the eyes, nose and mouth sit]. Keep exactly this outline and these proportions. Do not turn it into the usual pointed oval. Natural and attractive, no caricature.
```

### 화려한 화풍의 문장

셋째 인물에서 시험했다. 그때는 유지할 것에 미소가 들어 있었고, 그 미소가 결과에 남아서 뺐다. 표정은 구상 지시문의 문장을 따른다. 후보에서 고른 인물을 구상으로 크게 그릴 때, 고른 칸을 잘라 참고 그림으로 붙이고 인물 설명 뒤에 더한다. 머리의 결은 화려하게 하되 조각의 경계는 단순하게 지킨다.

```text
KEEP FROM THE REFERENCE, do not redesign: [face, cheeks, eyes, hairstyle, clothing], the same drawing hand, line and colouring. Do not copy the expression of the reference if it smiles.
Hair: four separate large shapes that could be lifted off like paper cut-outs: (1) the back hair behind the head and neck, (2) the crown and fringe with natural volume, the fringe standing slightly off the forehead, (3) one front lock at the left side of the face, springing from one place at the left temple, (4) one bundle at the right side of the face, springing from one place at the right temple. They never weave through each other. Clean outer edges. INSIDE the shapes the hair is lavishly rendered: many fine flowing strands, layered light and shadow, glossy highlights.
Eyes are the highlight: brilliant jewel-like irises with several layers of [blue], fine radiating lines, dark upper rim, glowing lower part, sparkling reflections, elegant separated lashes, fine double eyelid line.
```

### 가닥과 눈썹을 고치는 문장

새 인물 한 명에서 시험했다. 구상이 마음에 들지만 가닥이 속눈썹을 덮거나 눈썹이 찡그려 보일 때, 구상을 입력으로 붙여 고친다. 필요한 줄만 쓴다.

```text
Edit the attached illustration. The same woman, same face, same pose, same colours, same line and colouring style.
Change only this:
- The lock at the left side of the face hangs a little further left, in front of the ear, so that a strip of bare skin separates it from the outermost eyelashes. The same at the right side. No hair touches or covers any eyelash.
- The fringe keeps its slender strands of different length with fine tapered points, but they end above the eyebrows. Both eyebrows are visible from end to end.
- The eyebrows: same colour, thickness and length, but relaxed: a soft gentle arch whose inner end is not lower than its outer end. No frown.
Everything else stays exactly the same. No text, no border.
```

"앞머리를 짧게"만 적으면 끝이 뭉툭하게 잘린다. 가늘고 길이가 다른 끝이라고 함께 적는다.

### 웃는 구상을 중립으로

미시험. 구상이 이미 웃고 있을 때 입력으로 붙여 표정만 고친다.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, hair, shoulders, clothing, background, line and colouring style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the expression to a neutral, relaxed resting face: the closed mouth is one nearly straight line with its corners level with its middle, at the same place, with the same width, lip colour and line. No smile, no raised corners, no pout, neither sad nor stern. [If the eyes smile too: the lower eyelids are relaxed and no longer pushed up.] The shape and colour of the eyes, the eyebrows, the nose, the blush and the face outline stay exactly the same.
```

### 곱슬머리 문장

미시험. 머리 문단 끝에 더한다.

```text
The curls are a few large clear clumps, not many thin rings. No curl forms an open loop through which the background shows. No curl tip lies over the outer corner of an eye, the cheek or the ear lobe. The eyebrows are not drawn through the fringe.
```

## 바탕

입력은 구상 그림이다.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, clothing, plain [colour] background, same line and colouring style. Do not shift, zoom or redraw anything that is not mentioned.
Change only this: remove ALL hair completely ([every part of the hairstyle]), as a clean character-art construction layer. Show the bare smooth head as a natural skull shape with plain skin and one clean outline, the complete forehead, both temples, the complete ear nearest to the viewer at the [left/right] side of the picture with its full outline and inner folds, the full jaw line on both sides, the full neck with both outlines and both shoulders. The other ear, at the [right/left] side of the picture, is completely hidden behind the head: there the outline runs as one smooth unbroken curve from the skull over the temple and the cheek to the jaw, with nothing sticking out. No stubble, no hairline, no cap. The skin is evenly lit: remove the cast shadow of the chin on the neck and every cast shadow of the hair on the forehead, cheeks, ear, neck and shoulders. Keep the lines of the collarbones. Eyes, eyebrows, eyelashes, nose, mouth, blush, freckles and beauty marks stay exactly the same. The neckline and shoulders of the clothing that were covered by hair are completed. The background is plain and empty.
```

## 목 음영

바탕에서 목과 쇄골의 음영이 사라졌을 때만 쓴다. 입력은 바탕, 구상 그림 순서다. 결과에서는 목의 피부만 가져오고, 살색의 평균을 바탕에 맞춘다. 윤곽선 옆 3px은 바탕의 픽셀을 남겨야 윤곽이 두 겹이 되지 않는다.

```text
Edit the FIRST attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head, face, ear, neck outline, shoulders, clothing and plain background, same line and colouring style. Do not shift, zoom or redraw anything that is not mentioned. No hair is added.
Change only the bare skin of the neck, collarbones and upper chest: paint the same soft modelling that this skin has in the SECOND picture (the finished illustration of the same character, same position and scale). That means: [the washes along the neck muscles, below each collarbone, along the inner edge of the collar]. Exactly the tone and strength of the SECOND picture.
Do NOT paint the cast shadow of the chin: directly below the jaw line, down to half of the neck, the skin stays bare light colour. Do NOT paint shadows of hair. The face, ear, eyes, lips and clothing stay exactly the same.
```

## 얼굴 부품

[원화 분리 지시문](artwork-split-prompts.md)의 [감은 눈과 벌린 입](artwork-split-prompts.md#감은-눈과-벌린-입-alt), [말하는 입](artwork-split-prompts.md#말하는-입-eio), [웃는 눈](artwork-split-prompts.md#웃는-눈-joy), [머리카락 없는 색 지도](artwork-split-prompts.md#머리카락-없는-색-지도-segb)를 쓴다. 입력은 바탕이다.

감은 눈의 끝이 뜬 눈과 어긋나거나 입안이 뭉개져 나왔을 때 해당 지시문 끝에 더한다. 미시험이다.

```text
eyes: The closed lash line starts and ends at exactly the same inner and outer corners as the open eye, has the same thickness and colour, and keeps the same lash tufts in the same order at the outer corner.
mouth: Inside the mouth the parts are clearly separated: the upper teeth are one clean light band with a crisp lower edge, below it the dark mouth interior, and the tongue is one simple shape with a clear edge. The teeth do not touch the tongue.
```

## 머리 조각

입력은 구상 그림과 바탕 두 장이며 이 순서로 첨부한다. `[piece]`에 아래 문장 하나를 넣고, `[key colour]`는 조각에 없는 색으로 한다.

```text
The FIRST attached picture is the finished illustration of a character. The SECOND is the same character without hair, at exactly the same position and scale.
Draw ONE separate hair piece of the FIRST picture for a 2D animation rig, alone on a perfectly flat solid [key colour] background. Same canvas, same scale and same position as in the FIRST picture, so that the piece fits when it is laid over the SECOND picture. Exactly the hand of the FIRST picture: [line, colouring and hair colours].
The piece: [piece]
Follow the FIRST picture strand by strand wherever the piece is visible there. Draw the piece COMPLETE, as if everything in front of it had been lifted away: the parts that are hidden in the FIRST picture are painted with the same care, with clear flowing strand lines, never as a flat or blurred area.
Every curl, also the thinnest, is one unbroken line filled with hair colour from its root in this piece to its tapered tip: no dashes, no beads, no double broken outline, no floating fragments.
Nothing else is in the picture: no face, no skin, no ear, no neck, no clothing, no other hair, no shadow, glow or tint on the background. The gaps between strands show the pure [key colour] background. No [key colour] in the hair, no white or paper-coloured edge around the hair.
```

`[piece]`에 넣을 문장이다. 대괄호를 머리 모양에 맞게 바꾼다. 아래는 왼쪽 귀가 보이는 인물용이다. 오른쪽 귀가 보이면 `lockR`과 `lockL`에서 귀·목을 지나는 설명을 서로 바꾼다. 정수리의 옆 가닥이 뒷머리로 이어지면 `crown`에 "[the side strands] run on to their natural tapered tips, no straight cut"을 더한다(미시험). 앞가닥의 뿌리는 지시문대로 좁게 닫아도 뿔처럼 솟으므로 [정수리 밑에 둔다](artwork-draw.md#2-조각을-정한다).

```text
back: the BACK HAIR only: [the long loose waves] that fall behind the neck and behind both shoulders. At the left side of the picture [the mass from behind the ear down to the shoulder with its loose curls on the outer edge]; at the right side [the waves behind the cheek and neck down to the shoulder]. Both sides are ONE continuous mass that also fills the whole area where the head and the neck are, with strands flowing down from the top of the skull to the shoulders. Leave out the crown on top of the head and leave out the loose front strands that fall in front of the ear, cheek and neck.
crown: the CROWN only: the hair on top and at the sides of the head from the hairline backwards: [the parting, the hair swept back from the forehead and temples, the braid, the hair beside and above the ear, the thin loose curls on the outline]. Its front edge follows the natural hairline on the forehead and temples with fine hairs. Where the face, ear and neck are there is empty background. It ends at the height of the ear in soft tapered locks. Leave out the long hair behind the neck and shoulders and leave out the loose front strands that hang in front of the ear, cheek and neck.
lockR: the RIGHT FRONT STRANDS only: the loose strands at the right side of the face, thick and thin together, that spring from the right temple, fall beside the cheek and end in tapered tips [above the shoulder]. They are one connected group with one common root at the temple; the root continues a little upward under the crown and closes in a narrow end. Leave out the crown and the hair behind the cheek and neck.
lockL: the LEFT FRONT STRANDS only: the loose strands at the left side of the face, thick and thin together, that spring from the left temple, fall in front of the ear, beside the cheek and jaw and over the neck down to their tapered tips [above the collar]. They are one connected group with one common root at the temple; the root continues a little upward under the crown and closes in a narrow end. Leave out the crown, the hair beside and behind the ear and the long hair behind the neck.
```

## 조각 다시 그리기

결함이 있는 조각에만 쓴다. 입력은 구상 그림, 바탕, 결함이 있는 조각 순서다. 머리 조각 지시문 끝에 더한다.

```text
The THIRD attached picture is an earlier attempt at this piece. Keep its position, scale, shape and colours. Correct only this: [defect, e.g. the lower end is cut off in a straight line; the area behind the neck is a flat colour without strands; a second lock that does not exist in the FIRST picture covers the front of the ear: leave it out, so that the ear stays free].
```
