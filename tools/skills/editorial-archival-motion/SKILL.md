---
name: editorial-archival-motion
description: Editorial Documentary & Archival Motion-Podcast editing style learned from reference V1.mp4. Combines AI studio-relit A-roll, high-contrast B&W Noir dramatic shifts, 3D tactile paper unroll typewriter notes, monochrome pen-and-ink engraving sketches with dashed optical focus masks, dark PCB orthogonal flowcharts, macro-to-micro camera zooms, golden film-burn light leaks, tilted navy-header dossier cards, delayed emotional piano BGM drops, and tactile SFX mastered to -14 LUFS.
---

# Editorial Archival Motion-Podcast Style Skill

A complete visual, typographic, animation, and sound-design blueprint for transforming raw vertical talking-head footage (`9:16`, `720×1280` or `1080×1920`, `30 fps`) into high-authority editorial documentary motion reels.

## 1. Visual Color System (5-Color Discipline)
Always add subtle organic 35mm film grain (`opacity: 0.05–0.09`) over all solid motion graphics canvases.

- **Dark Matte Charcoal**: `#0E1010` – `#191919` (archival paper backdrop, PCB flowchart canvas)
- **Archival Warm Paper / Bone**: `#F5F5F0` (dossier card body), `#DCDCD9` → `#9C9C96` radial vignette (editorial engraving canvas), `#C5C5BF` (torn physical paper note)
- **Crimson Accent Red**: `#C82326` – `#CB212B` (eyebrow pills, badge headers, `01.` indices, punchline underlines, convergence glow)
- **Signal Gold / Highlighter**: `#F5C81C` – `#F6CA18` (hero emphasis words, left-to-right marker sweep bars, convergence core dot)
- **Editorial Deep Navy**: `#132037` (dossier/definition card header bar)

## 2. Typography Hierarchy (4-Font Pairing)
Never use uniform single-font karaoke captions. Always contrast weights and serif/sans pairings inside the same frame:

1. **Bold Geometric Sans (`Montserrat 800/900`, ALL CAPS)**: Punchlines, card headlines, hero keywords, red pills.
2. **Editorial Serif (`Playfair Display` Regular & Italic)**: Setup/connector phrases above or below punchlines (`I'm like,`, `It's like`, `...yang sekarang lagi`) and dossier descriptions.
3. **Technical Monospace (`JetBrains Mono 500/700`, ALL CAPS, wide tracking `0.10–0.22em`)**: Archival metadata (`00+ // QUESTION`, `ARCHIVE REF. 01`, `DEFINISI 01`), HUD telemetry (`COGNITIVE FOCUS: HUMAN-LIKE`), card numbering (`01.`).
4. **Heavy Slab-Serif / Typewriter (`Arvo 700`)**: Strictly on physical torn paper notes with a vertical typing cursor `|`.

## 3. Signature Scene Archetypes & Pacing
Shift major visual scenes every **2.5–6 seconds**, alternating **A-Roll → Motion B-Roll → A-Roll** with deliberate clean visual breathers:

1. **Warm Moody Studio A-Roll Hook**: Low-key studio background (dark left shadow, warm brick/tungsten lamp right bokeh), subtle zoom (`1.00→1.05`), lower-third dark scrim, center-out red eyebrow pill + word-by-word bold white sans quote.
2. **High-Contrast B&W Noir Shift**: Hard cut on contradiction/escalation; crushed shadows + `1.08×` punch-in; italic serif setup + giant bold uppercase white sans + animated crimson horizontal underline.
3. **Tactile Archival Paper Note**: Dark matte canvas with faint top/bottom archival index headers + torn-edge cream paper card performing a **3D left-to-right page unroll** (~0.35s) with cylindrical shading, translucent left scotch tape, slab-serif typewriter text with blinking `|`, and a **metallic silver paperclip dropping** onto the top-right corner.
4. **Light Editorial Ink Engraving + Optical Metaphor**: Bright white exposure flash (~0.2s) into radial-vignette light paper canvas. Top-left monospace eyebrow + karaoke quote (muted gray `#B2B2AC` → dark ink `#1A1A18`) with left-to-right golden highlighter sweep on the core line. Centerpiece monochrome pen-and-ink cross-hatched engraving normalized to `#FFFFFF` paper and composited with `mix-blend-mode: multiply` (zero visible box!). Sync a **dashed pill-shaped Gaussian blur/focus lens** over the focal area + bottom-right monospace HUD telemetry.
5. **Dark PCB Orthogonal Flowchart → Macro-to-Micro Zoom**: Charcoal canvas, red header badge, dark white-outlined numbered cards lighting up in speech sync, animated `stroke-dashoffset` white right-angle circuit rails converging into a pulsing crimson-dashed/gold-core node. Zoom rapidly (`scale 1.0→1.95` + crossfade over `0.4s`) down the rails into a glowing hero convergence box with concentric solid-red & rotating gold-dashed target rings.
6. **Warm Golden Film-Burn Light Leak → White Flash**: Top-down amber/gold gradient flood (`0.25s`) → pure `#FFFFFF` flash (`0.18s`) dissolving cleanly into returning warm studio A-roll.
7. **3-Tier Gold Hero Caption & Tilted Editorial Dossier Card**: Upright serif → giant **signal gold** bold sans → italic serif. Close with a center-out crimson banner + **slightly tilted (`-1.5°`) physical dossier card** (deep navy header, off-white body, monochrome ink spot engraving via `multiply`, bold headline swept left-to-right by golden marker right on the spoken keyword).

## 4. Audio & Mastering Rules
- **Delayed Music Drop**: Keep the opening hook dry (voice + sharp tactile SFX only, ZERO BGM) to create tension. Introduce emotional felt-piano + warm soft pad right on the transition into the core metaphor scene.
- **Voice Processing**: High-pass `90 Hz`, adaptive denoise, warm `165 Hz` body boost, `-430 Hz` boxiness cut, `+3.2 kHz` clarity presence, `3:1` gentle broadcast compression.
- **Tactile Physical SFX**: Layer subtle realistic foley on every visual event (sub-whoosh on Noir/zoom, paper rustle + typewriter clacks + metallic paperclip ping, felt-tip marker swipes on highlights, muted UI pops on flowchart cards, bright airy whoosh on light leaks).
- **Auto Ducking & Loudness**: Duck BGM `-4.5` to `-6 dB` smoothly beneath active speech; master final stereo bus to **`-14 LUFS`** (`TP -1.5 dBTP`, `LRA ~4–5 LU`).

## 5. Included Automation Pipeline (`C:\Motion\tools\scripts\`)
- `build_aroll.py` — AI portrait segmentation (`rembg` `u2net_human_seg`), anti-halo edge decontamination, cinematic studio relighting, warm + B&W Noir grading.
- `motion_engine.html` & `render_motion.mjs` — Zero-dependency Node 24 + Headless Chrome CDP deterministic 30fps RGBA renderer.
- `build_audio.py` — Studio vocal cleanup, felt-piano documentary score synthesis, synced physical SFX, voice ducking, and `-14 LUFS` mastering.
- `compose_final.py` — Frame-accurate FFmpeg compositing of studio A-roll, RGBA motion layer, and mastered audio into delivery MP4.
