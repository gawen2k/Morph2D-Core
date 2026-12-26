---
name: artwork-draw
description: >
  Draw an animatable character portrait in separate pieces from the start (back hair, face, crown, front strands)
  and treat the stacked pieces as the artwork. 움직일 인물 초상을 처음부터 조각으로 나누어 그린다.
  Use when the user asks for rig-ready artwork, a new character portrait to animate, several character candidates,
  layered artwork from the start, artwork for shaking the head, 리깅용 원화 그리기, 새 캐릭터 원화, 캐릭터 후보 여러 명,
  조각별 원화, 도리도리에 맞는 원화. Use artwork-split instead when an existing picture must keep its exact shapes.
---

# Rig-ready artwork · 리깅용 원화 그리기

Read the [procedure](../../../docs/llm-skills/artwork-draw.en.md) and follow it in order. Use the
[generation prompts](../../../docs/llm-skills/artwork-draw-prompts.en.md) for every generated picture. The same
documents exist in Korean ([절차](../../../docs/llm-skills/artwork-draw.md), [지시문](../../../docs/llm-skills/artwork-draw-prompts.md));
read one language only. Answer in the user's language.

- Decide which motions are needed first, then the pose. Use a mild three-quarter view with one visible ear, also for shaking
  the head. Do not make a frontal view with both ears; it was tried and given up.
- Draw candidates and the concept with a neutral expression, and measure the corners of the mouth before asking for approval.
  If the artwork smiles, anger and sadness come out weak.
- Move on to the pieces only after the user has approved the concept picture.
- Never patch a piece with pixels of the concept picture.
- Name the pictures and the purpose, and get approval, before sending them to an external image service.
