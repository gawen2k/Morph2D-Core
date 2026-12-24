---
name: artwork-draw
description: >
  Draw an animatable character portrait in separate pieces from the start (back hair, face, crown, front strands)
  and treat the stacked pieces as the artwork. 움직일 인물 초상을 처음부터 조각으로 나누어 그린다.
  Use when the user asks for rig-ready artwork, a new character portrait to animate, layered artwork from the start,
  리깅용 원화 그리기, 새 캐릭터 원화, 조각별 원화. Use artwork-split instead when an existing picture must keep its exact shapes.
---

# Rig-ready artwork · 리깅용 원화 그리기

Read the [procedure](../../../docs/llm-skills/artwork-draw.en.md) and follow it in order. Use the
[generation prompts](../../../docs/llm-skills/artwork-draw-prompts.en.md) for every generated picture. The same
documents exist in Korean ([절차](../../../docs/llm-skills/artwork-draw.md), [지시문](../../../docs/llm-skills/artwork-draw-prompts.md));
read one language only. Answer in the user's language.

- Move on to the pieces only after the user has approved the concept picture.
- Never patch a piece with pixels of the concept picture.
- Name the pictures and the purpose, and get approval, before sending them to an external image service.
