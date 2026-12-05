# Shortsauto

**An end‑to‑end, review‑in‑the‑loop pipeline that turns a one‑paragraph brief into a finished
vertical short‑form video — script, card visuals, voice, render and a quality gate, all automated.**

Shortsauto is a small, self‑hosted studio for short‑form news/explainer videos (9:16, 1080×1920).
You give it a topic and a few bullet points; it writes a scene‑by‑scene script, checks that script
against the channel's editorial rules *before* spending any render time, generates a card image and
a voice track per scene, renders each scene with FFmpeg, and concatenates them into a single MP4.
Human feedback on a finished job is turned into a new rule for the next job, so the channel gets
tighter over time instead of drifting.

> Built as a practical reference implementation of a "brief → video" agent pipeline: deterministic
> where determinism is cheap (rules, QA, rendering), model‑driven where a model actually adds value
> (script text, generated card art).

---

## Table of contents

- [Why it is built this way](#why-it-is-built-this-way)
- [Pipeline](#pipeline)
- [Repository layout](#repository-layout)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [HTTP API](#http-api)
- [Providers](#providers)
- [Quality gate (evaluator)](#quality-gate-evaluator)
- [Feedback loop](#feedback-loop)
- [Roadmap](#roadmap)
- [한국어 문서](#한국어-문서)

---

## Why it is built this way

| Decision | Reason |
| --- | --- |
| **Text QA before rendering** | Rendering is the slow, expensive step. A failed hook or an over‑long subtitle line is caught in milliseconds by the evaluator, so a bad script never reaches FFmpeg or a paid image/TTS call. |
| **Provider interfaces, not hard calls** | Image generation (`pillow` \| `gemini`) and TTS (`edge` \| `typecast`) are selected by environment variable. The pipeline code never changes when a provider does, and the default path runs fully offline and free. |
| **Rules as data** | Editorial rules live in Markdown files under `backend/storage/rules/`, loaded and appended to at runtime. Feedback from a human edits the rule set, not the code. |
| **Deterministic scene contract** | Every scene is exactly three on‑screen lines plus one narration string. That contract is what makes automated layout, automated QA and automated rendering possible at all. |
| **Everything inspectable** | Each job is a folder of plain JSON and media (`script.json`, `eval_text.json`, `scene_*.png`, `scene_*.mp3`, `final.mp4`), so any stage can be debugged, re‑run or diffed on its own. |

## Pipeline

```
                    ┌──────────────────────────────────────────────────────────┐
   Brief (topic,    │                     FastAPI backend                      │
   bullets, …)  ───▶│                                                          │
                    │  1. Script generation      channel + template + rules    │
                    │        │                                                 │
                    │        ▼                                                 │
                    │  2. Text QA gate ──── FAIL ──▶ job ends as FAILED_TEXT_QA│
                    │        │ PASS                (no image / TTS / render)   │
                    │        ▼                                                 │
                    │  3. For each scene:                                      │
                    │        card image  ──▶ Pillow layout | Gemini image model│
                    │        voice track ──▶ edge-tts | Typecast               │
                    │        FFmpeg      ──▶ still image + audio → scene_xx.mp4│
                    │        ▼                                                 │
                    │  4. Concat scenes ──▶ final.mp4                          │
                    └──────────────────────────────────────────────────────────┘
                                        │
                                        ▼
                            Review UI → human verdict
                                        │
                             feedback.json + new rule in rules/<channel>.md
                                        │
                                        └────────────▶ next job is generated under the new rule
```

Concretely, `POST /jobs` runs `studio.harness.run_job`:

1. **Resolve context** — channel persona and rules (`studio/store.py`) and the scene template
   (resolution, scene count, seconds per scene, top‑bar title).
2. **Generate the script** — `studio/generator.py` produces `scene_count` scenes; each scene carries
   `idx`, `duration_sec`, `on_screen_text` (exactly three lines) and `narration`.
3. **Gate the text** — `studio/evaluator.py` scores the script on eight axes and returns
   `PASS` / `FAIL` with concrete fix suggestions. A `FAIL` stops the job here.
4. **Build each scene** — `studio/assets.py` produces the 1080×1920 card, `studio/tts` synthesises the
   narration, `studio/renderer.py` muxes them into `scene_XX.mp4` (H.264 / AAC, still‑image tune).
5. **Concatenate** — FFmpeg concat demuxer writes `final.mp4`, then `eval_final.json` is stored.
6. **Review** — the web UI shows the script and the video; a verdict plus a free‑text comment is
   `POST`ed back and appended to the channel rule file.

Each job lives in `backend/storage/outputs/<job_id>/`:

```
script.json        # scenes + narration + meta (persona, rules, target length)
eval_text.json     # QA result for the text stage
scene_01.png/.mp3/.mp4
final.mp4
eval_final.json
feedback.json      # after a human review (optional)
```

## Repository layout

```
backend/
  app.py                  FastAPI app and routes
  requirements.txt
  .env.example
  studio/
    config.py             env + storage paths
    schemas.py            pydantic request/response models
    harness.py            orchestrates one job end-to-end
    generator.py          brief → scene script
    evaluator.py          8-axis scoring + pass/fail + fix suggestions
    assets.py             card image (Pillow, or Gemini when enabled)
    gemini_image.py       Gemini image model provider ("Nano Banana")
    renderer.py           FFmpeg scene render + concat
    store.py              job folders, channels, templates, rules
    utils.py              subprocess / filename helpers
    tts/
      base.py             provider interface
      edge_provider.py    edge-tts (offline-friendly default)
      typecast_provider.py Typecast (higher-quality voice)
web/
  app/page.tsx            home
  app/brief/page.tsx      write a brief and submit a job
  app/drafts/page.tsx     job list with status and scores
  app/review/[jobId]/     scene-by-scene script review + feedback
  app/export/[jobId]/     play / download the rendered MP4
  lib/api.ts              typed-ish client for the backend
```

## Quick start

**Prerequisites:** Python 3.9+, Node.js 18+, and FFmpeg on your `PATH`
(`ffmpeg -version` should work; on Windows the usual build from gyan.dev is enough).

### 1. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # defaults are fine: pillow + edge-tts, no keys needed
uvicorn app:app --reload         # http://127.0.0.1:8000  (docs at /docs)
```

### 2. Web UI

```bash
cd web
npm install
cp .env.local.example .env.local # NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000
npm run dev                      # http://localhost:3000/brief
```

### 3. Produce one video from the command line

```bash
curl -X POST http://127.0.0.1:8000/jobs \
  -H "Content-Type: application/json" \
  -d '{
    "channel_id": "channel-a",
    "template_id": "template-card3",
    "topic": "The 10:00 announcement is expected to move the market",
    "bullets": [
      "Volatility may spike right after the statement",
      "Please keep this in mind for today’s brief"
    ],
    "target_seconds": 45,
    "language": "ko"
  }'
```

The response carries the `job_id`, the final `status` and the QA result. The MP4 lands at
`backend/storage/outputs/<job_id>/final.mp4`.

## Configuration

All backend settings are environment variables (read once in `studio/config.py`; a local `.env` is
picked up automatically).

| Variable | Default | Description |
| --- | --- | --- |
| `LLM_PROVIDER` | `mock` | Script backend selector. `mock` uses the deterministic rule-based generator; the interface is ready for an OpenAI/Claude/Gemini implementation. |
| `IMAGE_PROVIDER` | `pillow` | `pillow` draws the card deterministically; `gemini` generates the whole frame with an image model. |
| `GEMINI_API_KEY` | – | Required only when `IMAGE_PROVIDER=gemini`. |
| `GEMINI_IMAGE_MODEL` | `gemini-2.5-flash-image` | `gemini-2.5-flash-image` (fast) or a Pro image model for higher quality. |
| `TTS_PROVIDER` | `edge` | `edge` (edge-tts, free) or `typecast`. |
| `TYPECAST_API_KEY` / `TYPECAST_VOICE_ID` | – | Required only when `TTS_PROVIDER=typecast`. |

Frontend:

| Variable | Description |
| --- | --- |
| `NEXT_PUBLIC_API_BASE` | Base URL of the backend, e.g. `http://127.0.0.1:8000`. |

No credentials are stored in the repository; `.env` files are git‑ignored.

## HTTP API

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/jobs` | Create a job from a brief and run the whole pipeline. Returns `job_id`, `status`, `eval`, `log`. |
| `GET` | `/jobs` | List jobs, newest first, with status (`DONE`, `RENDERING`, `FAILED_TEXT_QA`) and scores. |
| `GET` | `/jobs/{job_id}` | One job: status, script, evaluation. |
| `GET` | `/jobs/{job_id}/script` | The generated `script.json`. |
| `GET` | `/jobs/{job_id}/eval` | Final evaluation, or the text‑stage result if the job stopped early. |
| `GET` | `/jobs/{job_id}/file/final.mp4` | Download / stream the rendered video. |
| `POST` | `/jobs/{job_id}/feedback` | Submit a human verdict (`good` \| `bad`) with an issue type and comment. |

Interactive schema: `http://127.0.0.1:8000/docs`.

## Providers

**Card images**

- `pillow` (default) — a fixed, typographic 1080×1920 layout: blue top bar with the channel title,
  headline line, two supporting lines, and a reserved lower panel. Free, instant, identical on every
  run, and the reason the pipeline works with no API key at all.
- `gemini` — the frame is generated by a Gemini image model from a tightly constrained prompt
  (exact pixel size, exact Korean text for the three lines, no extra text or logos). Useful when you
  want artwork‑grade cards; the prompt is deliberately strict so the rendered Korean text stays
  correct. `gemini_image.py` raises a clear error when the key is missing or the response carries no
  image, instead of writing a broken file.

**Voice**

- `edge` — `edge-tts` with a Korean neural voice (`ko-KR-SunHiNeural`). No key, no cost.
- `typecast` — pluggable provider for a premium voice; the class in
  `studio/tts/typecast_provider.py` is the single place to point at the vendor's current endpoint and
  field names.

## Quality gate (evaluator)

Before any media is produced, `studio/evaluator.py` checks the script and scores it:

- **Structural rule checks** — exactly three lines per scene; a per‑line character budget so subtitles
  stay readable on a phone; a banned‑word list (absolute claims, profanity, hate speech); and a
  required call‑to‑action / caution line at the end of each scene.
- **Eight scores** — `Hook`, `Flow`, `VisualFit`, `SubtitleReadability`, `Pacing`, `CTA`, `Persona`,
  `Originality`.
- **Verdict** — `PASS` only when there are no rule violations, the mean score is ≥ 85 and the persona
  score is ≥ 80. Otherwise the job returns `FAILED_TEXT_QA` with `reasons` and up to eight
  `fix_suggestions`, which is exactly what the review screen shows a human.

Because the gate is cheap and deterministic, it is safe to run it on every job and to iterate the
generator against it.

## Feedback loop

`POST /jobs/{job_id}/feedback` stores the verdict in the job folder and, when the verdict is `bad`
and a comment was given, appends

```
- [feedback] <comment>
```

to `backend/storage/rules/<channel_id>.md`. The next job for that channel is generated with the
updated rule file, so a human correction persists as an editorial rule rather than as a one‑off edit.

## Roadmap

- Wire `LLM_PROVIDER` to a real model for scriptwriting (the generator interface already takes the
  persona and the rule markdown as context).
- Automatic hook A/B variants, choosing per scene from the evaluator's scores.
- Burn‑in subtitles with word‑level timing from the TTS output.
- Background music bed and loudness normalisation (`loudnorm`) in the render stage.
- Job queue with a progress stream instead of a synchronous request.

## 한국어 문서

**Shortsauto**는 한 줄 브리프에서 완성된 세로형 숏폼 영상까지 만들어 내는 자동 제작
파이프라인입니다. 주제와 핵심 포인트 몇 개만 넣으면, 장면별 스크립트 작성 → 텍스트 품질 검사 →
카드 이미지 생성 → 음성 합성 → FFmpeg 렌더 → 최종 MP4 합치기까지 자동으로 진행됩니다.
사람이 영상 하나를 리뷰해 남긴 피드백은 다음 작업의 편집 규칙으로 저장되어, 채널이 갈수록
일관되고 좋아지도록 설계했습니다.

### 흐름

1. **브리프 입력** — 주제(topic)와 항목(bullets), 목표 길이를 받습니다.
2. **스크립트 생성** — 채널 페르소나·템플릿·규칙을 반영해 장면별 3줄 카드 텍스트와 나레이션을 만듭니다.
3. **텍스트 품질 검사** — 렌더링 전에 규칙 위반(3줄 구조, 줄 길이, 금칙어, 마무리 문장)과
   8개 항목 점수(Hook, Flow, VisualFit, SubtitleReadability, Pacing, CTA, Persona, Originality)를
   검사합니다. 평균 85점 미만이거나 페르소나 점수가 낮으면 여기서 멈추고 수정 제안을 돌려줍니다.
4. **장면 제작** — 카드 이미지(Pillow 기본 레이아웃 또는 Gemini 이미지 모델)와 음성(edge-tts 또는
   Typecast)을 만들고, FFmpeg로 장면별 MP4를 렌더링합니다.
5. **합치기** — 장면들을 이어 붙여 `final.mp4`를 만듭니다.
6. **리뷰와 피드백** — 웹 UI에서 스크립트와 영상을 확인하고 평가를 남기면, 그 코멘트가 채널 규칙
   파일에 한 줄로 추가되어 다음 작업부터 적용됩니다.

### 빠른 실행

```bash
# 1) 백엔드
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # 기본값(pillow + edge-tts)은 API 키 없이 동작
uvicorn app:app --reload                            # http://127.0.0.1:8000/docs

# 2) 웹 UI
cd ../web
npm install
cp .env.local.example .env.local
npm run dev                                         # http://localhost:3000/brief
```

사전 준비물은 Python 3.9+, Node.js 18+, 그리고 `PATH`에 잡힌 FFmpeg입니다.

### 이미지 / 음성 공급자

- `IMAGE_PROVIDER=pillow` (기본) — 고정 레이아웃으로 카드를 그립니다. 무료·즉시·항상 동일한 결과라
  키 없이도 파이프라인 전체가 동작합니다.
- `IMAGE_PROVIDER=gemini` — Gemini 이미지 모델(나노 바나나 계열)이 카드 전체를 생성합니다.
  `GEMINI_API_KEY`가 필요하고, 모델은 `GEMINI_IMAGE_MODEL`로 고릅니다.
- `TTS_PROVIDER=edge` (기본) — `edge-tts`의 한국어 보이스로 나레이션을 만듭니다. 키가 필요 없습니다.
- `TTS_PROVIDER=typecast` — 유료 고품질 보이스를 붙일 때 사용합니다.

### API 요약

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| `POST` | `/jobs` | 브리프로 작업 생성(파이프라인 전체 실행) |
| `GET` | `/jobs` | 작업 목록(최신순, 상태·점수 포함) |
| `GET` | `/jobs/{job_id}` | 작업 상세(상태·스크립트·평가) |
| `GET` | `/jobs/{job_id}/script` | 생성된 스크립트 JSON |
| `GET` | `/jobs/{job_id}/eval` | 평가 결과(중단된 작업은 텍스트 검사 결과) |
| `GET` | `/jobs/{job_id}/file/final.mp4` | 완성 영상 다운로드/재생 |
| `POST` | `/jobs/{job_id}/feedback` | 리뷰 결과(`good`/`bad`)와 코멘트 제출 |

작업 결과물은 `backend/storage/outputs/<job_id>/`에 `script.json`, `eval_text.json`,
`scene_XX.png/.mp3/.mp4`, `final.mp4` 형태로 남습니다. 채널 규칙은
`backend/storage/rules/<channel_id>.md`에 쌓입니다.
