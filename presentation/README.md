# Presentation: Two Doors Into the Agent

A scroll-driven story deck for the Dec 12 presentation. It is plain HTML, CSS and JavaScript, with no build step, and it works offline.

## Run it

```bash
cd presentation
python3 serve.py
```

Then open http://localhost:8640. Open it through the server: loading the file directly blocks the scripts.

## Controls

| Key | Action |
|---|---|
| Scroll, → ↓, Space, Page Down | next beat |
| ← ↑, Page Up | previous beat |
| Touchscreen: tap, swipe left or up | next beat |
| Touchscreen: tap the left edge, swipe right or down | previous beat |
| `N` | speaker note for the current beat |
| `T` | definitions of the technical terms on the current slide; `T` again hides them |
| `P` | presenter window with notes and a timer, kept in sync |
| `F` | fullscreen |
| Home / End | jump to the start or end |

The URL hash keeps your place, so a refresh lands on the same beat.

## Files

| File | What it holds |
|---|---|
| `storyboard.md` | the plan: every beat, what's on screen, who speaks, timing |
| `js/steps.js` | the talk, one entry per beat, with speaker notes. Reorder the talk here. |
| `js/scenes.js` | markup for the opening and chapter 1 |
| `js/scenes2.js` | markup for chapters 2–8 |
| `js/glossary.js` | term definitions for `T`, and which terms each scene shows |
| `js/engine.js` | the step engine |
| `js/map.js` | the campus map and camera |
| `js/characters.js` | the cast |
| `js/mascot.js` | Cyber-Bruno |
| `cast.html` | the cast sheet: every character in every mood |
| `fonts/` | the bundled fonts: Kalam, Caveat, Nunito and JetBrains Mono, each under the SIL Open Font License (`OFL-*.txt`) |

Elements appear by beat through `data-in` / `data-out`. `data-cls="3:cls"` adds a class from beat 3 on. Counters use `data-count="1:2000000;6:0"`.

Every real number comes from the paper's 1,020 runs. Chapter 1 (the $2M heist) is labelled on screen as a dramatization.
