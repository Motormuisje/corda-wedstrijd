# Breathing sequence: UI export

A snapshot of the guided-breathing screen as it stood on 12 December 2026. It contains the look and
the on-screen sequence only. The sound and measurement parts are not in this folder; they live in
`tools/` one level up, and `tools/pacer_window.py` is the copy the real session uses.

## What is in here

| File | What it is |
|---|---|
| [pacer_window.py](pacer_window.py) | The screen itself: artwork, layout, colours, animation. |
| [pacer_demo.py](pacer_demo.py) | Runs the screen on its own, with the sequence and the texts. No sound, no microphone. |
| [screens/](screens/) | One picture per screen state, 1274 × 1274 pixels. |

## The six states

| Picture | Headline | Small line | When |
|---|---|---|---|
| [1-settle-in](screens/1-settle-in.png) | SETTLE IN | SIT CLOSE TO THE SCREEN / STARTING IN 7 | First 10 seconds |
| [2-breathe-in](screens/2-breathe-in.png) | BREATHE IN | FOLLOW THE CIRCLE | Ring growing |
| [3-breathe-out](screens/3-breathe-out.png) | BREATHE OUT | FOLLOW THE CIRCLE | Ring shrinking |
| [4-new-pace](screens/4-new-pace.png) | NEW PACE (or RELEASE before the free block) | FOLLOW THE CIRCLE (or NEXT: BREATHE FREELY) | 4-second pause between blocks |
| [5-breathe-freely](screens/5-breathe-freely.png) | BREATHE FREELY | NO NEED TO FOLLOW ANYTHING (or COUNT YOUR BREATHS UNTIL THIS SCREEN CHANGES) | Natural-breathing block |
| [6-complete](screens/6-complete.png) | COMPLETE | THANK YOU | Last 3 seconds |

Always visible: "BREATHING SEQUENCE" top left, "ESC STOP" top right, and three readouts along the
bottom: PACE, STAGE and REMAINING.

## Design sheet

**Direction:** an instrument dial. Dieselpunk in spirit (gauge face, brass on oil-black, engineered
lettering, deco rules); modern in execution (flat colour, thin lines, empty space, no textures,
rivets or cartoon gears).

### Colours

| Name | Hex | Used for |
|---|---|---|
| Oil black | `#0e0d0b` | Background, darkening slightly towards the corners |
| Dial face | `#14120f` | Inside the bezel |
| Gunmetal | `#3c3830` | Fine ticks, track, dividers, travel-limit dashes |
| Steel | `#686154` | Bezel, hour ticks, corner brackets |
| Brass | `#daa64e` | Breathing ring while breathing in, marker, hub, lit arc, headline rule |
| Dim brass | `#967034` | Breathing ring while breathing out, inner and outer companion rings |
| Ember | `#1e180f` | Fill of the breathing disc |
| Bone | `#e9e1cd` | Headline and readout values |
| Muted | `#857e6d` | Labels and small text |

### Lettering

| Use | Font | Size (share of window side) |
|---|---|---|
| Headline | Bahnschrift SemiBold Condensed | 4.6 % |
| Readout values | Bahnschrift SemiBold Condensed | 3.0 % |
| Small line | Bahnschrift Light Condensed | 1.85 % |
| Corner labels | Bahnschrift Light Condensed | 1.65 % |
| Readout labels | Bahnschrift Light Condensed | 1.55 % |

All text is upper case with wide spacing: one space between letters, three between words.
Bahnschrift ships with Windows; on another system pick a DIN-style condensed face.

### Layout

The window is a square, 80 % of the smaller screen dimension. Positions are shares of its side.

| Element | Position |
|---|---|
| Headline, brass rule, small line | 7.9 %, 12.2 % and 15 % from the top, centred |
| Dial centre | 52.5 % from the top, centred |
| Breathing ring | radius 8.5 % (empty) to 25.2 % (full) |
| Bezel | radius 28.2 %, with 60 fine ticks and 12 longer ones just outside |
| Track for the marker | radius 34.6 % |
| Readout strip | rule at 89.3 %, labels at 92 %, values at 95.1 %; columns at 23.3 %, 50 % and 76.7 % |
| Corner brackets | 2.8 % in from each edge, arms 3.4 % long |

### Motion

- One breath is one lap. A brass marker travels clockwise round the track once per breath, starting at the top.
- Breathing in takes 40 % of each breath and breathing out 60 %. That first 40 % of the track is lit in brass.
- The ring grows and shrinks with a soft start and stop (cosine easing), never at constant speed.
- The ring is bright brass while breathing in and dim brass while breathing out.
- Between blocks the ring rests at its smallest for 4 seconds. In the free block it sits still at mid-size, on purpose: movement there would steer the breathing.
- Default sequence: 10 s settle, three paced blocks of 45 s (15, 10 and 7.5 breaths per minute), one free block of 45 s, 3 s close. About 3.5 minutes.

## Running the preview

It needs Python with `numpy` and `tkinter`. From this folder, with the project's own environment:

```
..\.venv\Scripts\python.exe pacer_demo.py --speed 10
```

| Option | Effect |
|---|---|
| (none) | Full sequence at normal speed |
| `--speed 10` | Ten times faster |
| `--freeze 10.9` | Hold one moment for 6 seconds; the number is seconds into the sequence |
| `--paces 12,18,free` | Other paces |
| `--count-free` | Free block asks the person to count |

Esc closes the window.

## Known limits of this version

- Windows only as written (font, sharp rendering on high-density screens, dark title bar).
- Fixed square window; it does not resize.
- The static artwork has smooth edges, but the moving ring and marker are drawn without edge smoothing. On a high-density screen this is hard to see; on a low-density screen it will show.
- Built in Python's standard window toolkit. Moving it into the final app means redrawing it there from this design sheet; the code is a reference, not a component to embed.
