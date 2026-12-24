---
name: artwork-split
description: >
  Split a finished single portrait into movable layers (eyes, mouth, hair and so on) and check head turns, gaze,
  mouth shapes and expressions. 한 장짜리 인물 원화를 움직일 수 있는 레이어로 나누고 검수한다.
  Use when the user asks for splitting artwork into layers or parts, preparing a portrait for rigging, talking mouth shapes,
  portrait expressions, 원화 분리, 레이어 분리, 파츠 분리, 말하는 입 모양, 초상 표정.
  Measures the head pose first and proposes a neutral picture when the pose is out of range.
---

# Split artwork · 원화 분리

Read the [procedure](../../../docs/llm-skills/artwork-split.en.md) and follow it in order. Use the
[generation prompts](../../../docs/llm-skills/artwork-split-prompts.en.md) for every generated picture. The same
documents exist in Korean ([절차](../../../docs/llm-skills/artwork-split.md), [지시문](../../../docs/llm-skills/artwork-split-prompts.md));
read one language only. Answer in the user's language.

- Do not skip the pose check and go straight to helper pictures.
- Replace the base artwork with a neutral picture only after the user has approved it.
- Name the pictures and the purpose, and get approval, before sending them to an external image service.
