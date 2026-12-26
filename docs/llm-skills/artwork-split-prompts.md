# 원화 분리 생성 지시문

[English](artwork-split-prompts.en.md)

[원화 분리](artwork-split.md)에서 쓰는 이미지 생성 지시문이다. 입력 그림을 한 장 첨부하고 지시문마다 한 장을 만든다. 출력 비율은 입력과 같게 지정한다. 대괄호는 인물에 맞게 바꾼다. 인물에게 없는 요소는 지우고 안경이나 장신구처럼 빠진 요소는 추가한다.

## 중립 자세

얼굴 방향은 원화가 이미 향한 쪽을 유지한다. 특징은 눈, 눈썹, 점과 주근깨, 코, 입, 턱선, 머리 모양을 구체적으로 적는다. 표정 문장("Expression:")은 2026-12-26에 더했으며 미시험이다.

```text
Redraw the person in the attached illustration ([age group, e.g. an adult in her twenties]) in a neutral reference pose for an animation rig. [Current deviation, e.g. She currently throws her head back.] Correct that.
Pose: a very mild three-quarter view turned slightly toward the [left/right] side of the picture (about 15 to 20 degrees), the same side the person already faces. The head is upright and level: the line through both eyes is exactly horizontal, no sideways lean, chin neither raised nor lowered, camera at eye height so that neither the underside of the chin and nostrils nor the top of the head is emphasised. Neck vertical and relaxed, shoulders level. Eyes look straight at the viewer, relaxed and open with most of the round iris visible. Mouth closed.
Expression: neutral and relaxed, the resting face of someone who is listening. The closed mouth is one nearly straight line with its corners level with its middle: no smile, no raised corners, no pout. Cheeks at rest, eyelids not narrowed by a smile, eyebrows relaxed. Not sad, not stern. The temperament shows in the shape of the eyes and eyebrows, not in the mouth. If the attached picture smiles, do not copy the smile.
The person must remain clearly recognisable: [identifying features]. Keep the facial proportions, colours and temperament.
Keep the same art: [line, colour, clothing, lower edge and background of the original]. Same framing: head, neck and shoulders, whole hair inside the picture with a small margin, similar head size.
For the rig, loose strands do not cross the eyes, the full jaw line and most of the neck stay visible. No text, no border.
```

## 가닥 잇기

기준 원화의 가는 가닥이 점선이나 구슬 모양으로 끊겨 있을 때만 쓴다. 입력은 지금의 기준 원화다. 작은 원화에서 처음부터 다시 키우면 얼굴과 자세가 달라지므로 이 편집으로 가닥만 고친다. 결과의 눈·코·입·귀·옷깃 위치를 고치기 전과 비교한다.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the drawing quality of the loose hair: in the present picture the thin curls standing out from the outline of the hair and the strands hanging beside the face and neck are broken into dashes and beads, as if drawn with a dotted line. Repaint exactly those strands along the same paths, at the same places, with the same thickness and brown colours. Every loose hair strand is drawn as ONE continuous unbroken shape from its root to its tapered tip: two unbroken flowing contour lines with an even watercolor fill between them, or, for the thinnest single hairs, one unbroken solid ink line. No dashes, no dots, no beads, no broken or segmented outlines, no gaps, no scratchy fragments anywhere along a strand. The width of a strand changes only gradually. Where a strand passes in front of the hair mass, the ear, the jaw line or the neck it stays continuous and clearly readable.
Tidy the outer contour of the braids and the hair mass in the same way: smooth continuous edges without crumbs. The face, eyes, mouth, skin, neck, dress and paper stay exactly the same.
```

가닥이 이어진 작은 원화가 있으면 두 번째 입력으로 첨부한다. 한 인물의 시험에서 눈·코·입·귀·목·옷깃의 어긋남은 한 장만 넣었을 때 1px 이내, 두 장을 넣었을 때 0px이었다. 첫 문장의 대상을 `the FIRST attached illustration`으로 바꾸고 끝에 아래 문장을 더한다.

```text
The SECOND attached picture is the small earlier version of the same drawing. Use it only as a guide for how the loose strands flow without interruption; do not copy its framing, scale, face or colours.
```

## 머리카락 제거 (bald)

입력은 기준 원화다.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only this: remove ALL hair completely (braids, bun, loose strands, hair behind the neck and on the shoulders), as a clean character-art construction layer. Show the bare smooth head as a natural skull shape with plain skin, the complete forehead, both temples, the complete ear nearest to the viewer with its full outline and inner folds, the full jaw line, the full neck and shoulders, and the plain paper where hair used to be. No stubble, no hairline, no cap. Eyes, eyebrows, eyelashes, nose, mouth, freckles and beauty marks stay exactly the same. The dress neckline and shoulders that were covered by hair are completed.
```

## 앞가닥 제거 (nolock)

입력은 기준 원화다. 머리 모양 설명은 인물에 맞게 고친다.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only this: remove the loose hanging front strands: every thin or thick loose lock that falls in front of the forehead, cheeks, ears, neck, shoulders or hangs free beside the face over the background. What remains is the tidy hair mass: the braided crown, the hair combed back from the hairline, and the hair that lies behind the ear and behind the neck. Where strands were removed, show the complete skin, complete ear, complete neck or plain paper. Face and dress stay exactly the same.
```

## 머리만 남기기 (inner)

입력은 기준 원화다. 고개를 끝까지 돌리고 기울였을 때 볼 옆으로 결 없는 어두운 면이 넓게 드러나는 인물에만 만든다. 분리기는 이 그림에서 얼굴·귀·목이 가리던 자리만 가져오므로, 보이던 머리가 원화와 조금 달라져도 된다. 머리 영역은 종이색과의 차이로 읽는다. 종이색이 원화와 달라졌거나 얼굴이 있던 자리에 살색이 남았으면 다시 만든다. 머리 모양 설명은 인물에 맞게 고친다.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, hair position, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only this: remove the person and keep only the hair, like a wig hanging in the air on the plain paper. The face, ears, neck, shoulders, skin and dress disappear completely. Every lock, braid and loose strand of hair stays exactly where it is, with the same shape and colours.
Where the face, the cheeks, the jaw, the ear and the neck used to cover hair, paint the hair that was hidden behind them: the inner side of the hair mass and the hidden continuation of the strands that hang beside the cheeks and under the jaw. Draw this hidden hair as individual flowing strands with clear strand lines in the same ink and watercolor style, in a darker shaded brown than the hair in front, and let every hidden strand end in a natural tapered tip, not in a straight cut. Places where no hair was behind the face become plain paper of the same colour as the background.
```

## 감은 눈과 벌린 입 (alt)

입력은 기준 원화다.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the expression: both eyes gently and fully closed, with smooth upper lids and the lash line resting low, and the mouth naturally open as if speaking the vowel "ah", showing a little of the upper teeth and the dark mouth interior. Eyebrows, nose, chin, face outline, hair and everything else stay exactly the same.
```

## 말하는 입 (e·i·o)

입력은 기준 원화다. 한 장에 한 모양만 만든다. '아'는 alt를 쓴다.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the mouth: [mouth shape] The mouth stays centred at exactly the same place with the same perspective, lip colour, lip thickness and drawing style. No extra shadow or blush around the mouth. Eyes stay open exactly as they are. Eyebrows, nose, cheeks, beauty marks, freckles, chin, jaw line, hair and everything else stay exactly the same.
```

`[mouth shape]`에 넣을 문장이다.

```text
e: she is speaking the vowel "eh" (as in "bed"): lips parted to a medium height, about half as open as a wide "ah", corners relaxed at the same width as now, the lower edge of the upper teeth visible, dark mouth interior with a hint of tongue.
i: she is speaking the vowel "ee" (as in "see"): lips only slightly parted in a thin horizontal opening, corners drawn slightly outward, the upper teeth visible as a thin even row, hardly any dark interior.
o: she is speaking the vowel "oh" (as in "go"): lips rounded and pushed slightly forward, clearly narrower than now, forming a small rounded oval opening with a dark interior and no visible teeth.
```

## 웃는 눈 (joy)

입력은 기준 원화다.

```text
Edit the attached illustration. Keep pixel-exact alignment with it: same canvas, scale, framing, head position and tilt, face outline, shoulders, dress, paper background, line and watercolor style. Do not shift, zoom or redraw anything that is not mentioned.
Change only the eyes: [she is laughing with her eyes]. Both eyes are fully closed into happy smiling crescents: each closed lash line is a clean dark arc that curves upward in the middle and down at both ends (like an upside-down "U", ∩ shape), with the same lashes at the outer corner, at the same position and width as the present eyes. Smooth skin above and below, no visible iris or white. Mouth stays closed exactly as it is. Eyebrows, nose, cheeks, beauty marks, freckles, chin, jaw line, hair and everything else stay exactly the same.
```

## 원화 색 지도 (seg)

입력은 기준 원화다.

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

## 머리카락 없는 색 지도 (segb)

입력은 bald다.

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

## 가닥 지도 (strand)

입력은 기준 원화다. 가닥이 머리, 귀, 턱선, 목 윤곽을 가로지르는 구간까지 이어 칠하는 것이 핵심이다.

```text
Turn the attached illustration into a flat map of its loose hair strands with pixel-exact alignment: same canvas, scale and position of every outline. Use only solid flat colours with hard edges, no outlines, no shading, no texture, no gradients:
everything that is not hair (paper, skin, ear, face, dress) = pure white #FFFFFF
the tidy hair mass (braids, bun, combed-back hair, hair lying behind the neck and shoulders) = mid grey #808080
every loose strand = one pure saturated colour. A loose strand is any separate lock or thin hair that hangs or curls in front of the face, ear, neck, shoulders or hair mass, or stands out from the outline over the paper.
Paint each loose strand as ONE unbroken shape from its root to its very tip, at its true width, including the part where it passes in front of the hair mass, in front of the ear, across the jaw line and across the neck outline. Never interrupt a strand at such a crossing. Include the thinnest single hairs too, at their true thin width.
Neighbouring strands get different colours, chosen from red #FF0000, green #00FF00, blue #0000FF, yellow #FFFF00, magenta #FF00FF, cyan #00FFFF. Where two strands cross, the one in front stays continuous.
Leave the gaps between strands white or grey, as in the illustration.
```

## 색 지도 읽기

색 지도는 생성 과정에서 색이 조금 달라진다. 정확한 색 일치 대신 가장 가까운 색으로 분류하고 작은 조각을 정리한다. 점은 눈썹 색으로 칠해질 수 있으므로 눈썹 두 개보다 작은 조각을 따로 확인한다.
