# Prompt: "Matchdag", a LövGlöd ad film rendered in Blender

> **Historical.** The original brief for the film, kept as a record. The
> finished film differs (70 s, not 86 s); `README.md` describes what was built.

> Paste everything below the line into a new Claude Code session (Fable 5.2)
> opened in the repository root. The plan was agreed with the user in an
> earlier session; this prompt is the full brief.

---

## Your task

Build an ~86 second, 16:9, 1080p advertisement film for **LövGlöd**, rendered
entirely in Blender from Python, with every asset made procedurally in code.
This is meant to show what you can do at the edge of your ability: a believable
lived-in interior, a winter exterior, a time-lapse day, a hockey broadcast on
a TV, and a lamp whose real firmware light is what lights the room.

Address the user as **Doomhammer**. Talk to them in English; the repository
itself (code, comments, file names, docs) is Swedish — follow that convention,
exactly like `tools/produktfilm`.

Work in `tools/match-day-movie/`. Don't touch `tools/produktfilm` behaviour:
if you reuse its code, import or factor it out so the product film still
builds byte-for-byte the same (`python3 tools/produktfilm/bygg.py --stillbild 70`
before and after is a good check).

## What LövGlöd is (read these first)

- `README.md`: the product. A 25 cm 3D-printed lamp in the shape of IF
  Björklöven's leaf crest, with an ESP32 and a 30-diode LED strip behind the
  crest's yellow band. It follows every SHL match live and shows it in light.
  You never touch it.
- `docs/GLODEN.md`: the light language, mode by mode. Pay special attention to
  *Vann senast* (green comets from a win until the next match window opens),
  `LED_LIVE`, the walk-on modes `LED_WALKON_BLOCKS` / `LED_WALKON_LINE`, the
  final-minutes heartbeat, `LED_GOAL`, and `LED_DANCE`.
- `tools/produktfilm/`: the existing product film. **Read all of it**:
  `README.md`, `manus.py`, `ljusspar.py`, `scen.py`, `bygg.py`. It already
  solves the hard parts:
  - `ljusspar.py` ports `src/leds.cpp` to Python and computes every diode's
    colour for every film frame (120 Hz simulation, sampled down to 30 fps).
    Modes available: `av`, `uppstart`, `glod`, `live`, `hjarta`, `mal`,
    `seger`, `vann`, `intag_block`, `intag_linje`, `dans`. It currently
    imports `manus` from its own folder; make it take the script/timeline as
    a parameter instead of copying it.
  - `scen.py` assembles the lamp from the STLs in `hardware/v2` (leaf 30.5 mm
    up in the base, 32 mm in from the base's front), measures the core's outer
    wall where the strip sits, and builds a lookup so the yellow window shows
    each diode as a point of light with a soft glow between, read from the
    light track.
  - `bygg.py` renders, then cuts with ffmpeg: titles in Barlow, the logo,
    fades, the music, H.264.
- Blender **5.2.2 LTS** is at `/Applications/Blender.app`. Run headless:
  `blender -b --factory-startup -P …`. Machine: M2 Max.

## The story

**"Matchdag"** (Match day). A November match day in a Björklöven fan's
apartment in Umeå, against **Skellefteå AIK**, the biggest rival (the
Västerbotten derby). Björklöven won their last match, so the film opens with
the lamp's green comets and closes with them again: one win to the next.

The excitement builds all day toward 19:00. **No people are ever shown**, but
you must feel that someone lives there and has just left the frame: steam from
a mug, a half-eaten sandwich, a jersey that moves between cuts, a light switch
that clicks off with no hand in frame, a cushion on the floor after the goal,
two mugs on the table at the end (someone had company for the derby).

### The fan's home
- A living room with an open doorway to the kitchen, and a window toward the
  street. Scandinavian, warm, a bit cluttered: real, not a showroom.
- A TV bench with the TV, and **LövGlöd standing right next to the TV**. Its
  back cover throws the leaf outline in light onto the white wall behind it.
  The TV and the lamp share the frame in most living-room shots.
- Fan things: a framed *SM-guld 1987* poster, a green Björklöven jersey on the
  wall and another on a hanger, scarves over the sofa back, green and gold
  cushions, a signed puck on a shelf, a stick and boots in the hallway, a
  Löven mug, a wall clock.
- The fridge: the season's schedule with tonight circled twice in red,
  *IFB – SKELLEFTEÅ AIK · 19:00*.
- Use the Björklöven crest (it *is* the lamp) and the colours: forest green,
  crest gold. The `bjorkloven-design` skill has the measured palette and
  fonts. Skellefteå appears by **name and colours only (black and yellow)**:
  no Skellefteå logo anywhere.
- Players on TV wear numbers only: no names, no faces close up.

### The exterior
A 3–4 storey Umeå apartment block in snow: plaster or brick, balconies, bare
**birch trees** (Björklöven means "the birch leaves"), streetlights, snowed-in
cars, steady snowfall. One window is ours. At the goal, several other windows
in the block flash with LövGlöd light too: the whole town scores.

### Light and time
- Umeå (63.8° N) in mid-November: sunrise about 08:15, sunset about 15:00,
  the sun peaks at only ~8–9° elevation. Use a physical sky (Nishita) with the
  sun keyed through the day, so the time-lapse shadows sweep low and long.
- The lamp's light comes from `ljusspar.py` frame by frame and **lights the
  room**: the window emission, the light spill onto the TV bench and wall, and
  the leaf projection through the transparent back contour
  (`hardware/v2/plate-2/bjorkloven_back_glow.stl`). Its colour and brightness
  must follow the diode track; how you get there physically (emissive mesh,
  a gobo-textured spot, light linking) is your call, as long as it reads true.
- The TV is a light source too, and it flickers with what it shows.

## The music

Four Suno variants are in `tools/match-day-movie/musik/`. The user generated
them from a brief asking for 120 BPM, a quiet intro, a build, a silence, and a
euphoric drop. Measured loudness curves:

| File | Length | Tempo | Shape | Fit |
|---|---|---|---|---|
| `euphoric-drop-0.mp3` | 172.7 s | ~121 | slow climb, no clear drop | poor |
| `euphoric-drop-1.mp3` | 164.0 s | ~132 | big hit only at 158 s | poor |
| **`euphoric-drop-2.mp3`** | **86.8 s** | **120** | **intro 0–8, build, quiet dip 40–45.5, hit 46, pre-drop pull 57.5, drop 58.05, loud plateau to 76.5, outro to 86** | **use this** |
| `euphoric-drop-3.mp3` | 124.2 s | ~120 | drop at 50, second peak at 90 | backup |

Use **`euphoric-drop-2.mp3` from 0 s, uncut**. The film is as long as the
track. Bars are 2 s and land on even seconds; strong hits at 8.0, 18.0, 22.0,
26.0, 30.0, 38.0, 46.0 and **58.05 (the drop)**. There is no true silence
before the drop, so make one: duck the music to silence over 57.5–58.0, then
let the drop hit with the goal. Verify these times yourself before locking the
edit (ffmpeg plus a small analysis script is enough; no numpy in system Python).

## Shot list (times are film seconds = track seconds)

Each line: shot · what we see · the lamp's light mode.

**Act 1: Morning, still glittering from the last win (0–12)**
1. 0–4 · Exterior, 07:30, blue darkness, snowfall. Slow push toward one window
   flickering green. · `vann`
2. 4–8 · Living room through the window glass: the lamp next to the dark TV,
   green comets over gold glow. Steam from the Löven mug, foreground, soft
   focus. · `vann`
3. 8–12 *(hit at 8)* · Fridge: close-up of the schedule, rack focus to the
   double circle around *IKVÄLL 19:00*. · (lamp off-screen)

**Act 2: The day gets closer (12–38)**
4. 12–18 · Locked-off time-lapse of the living room: the low sun sweeps across
   the room, shadows from the window frame cross the wall, the mug vanishes,
   mail piles up on the bench. The lamp glitters on. · `vann`
5. 18–22 *(hit at 18)* · Wall-clock inserts on the beats: 09:12, 12:40,
   15:05. Each one closer. · `vann` in the background
6. 22–26 *(hit at 22)* · Blue hour at 15:30: daylight fades and the leaf on
   the wall comes back. · `vann`
7. 26–30 *(hit at 26)* · Preparation, between cuts: the jersey moves from the
   hanger to the sofa, chips appear in a bowl. · `vann`
8. 30–34 *(hit at 30)* · 18:45, the match window opens: the comets fade out
   and the lamp turns to the amber, faster match glow. · `vann` → `live`
9. 34–38 · The ceiling light clicks off with no hand in frame. Now the TV and
   the lamp light the room. · `live`

**Act 3: The walk-on (38–46)**, the showcase sequence
10. 38–42 *(hit at 38)* · Wide shot of the room: the lamp switches green and
    gold blocks like the arena boards and the whole room changes colour with
    it. On TV, a darkened arena with spotlights sweeping the ice. · `intag_block`
11. 42–44 · Close two-shot of the TV and lamp: arena and lamp in the same
    rhythm. (The music dips here: let it be tense, not loud.) · `intag_block`
12. 44–46 · Extreme close-up of the band: the green line spreads out from the
    middle. · `intag_linje`

**Act 4: The match (46–58)**
13. 46–52 *(hit at 46)* · Puck drop on the TV; the lamp settles into the
    amber match glow. Rack focus from a scarf in the foreground to the TV and
    lamp. · `live`
14. 52–57.5 · Final minutes: the score bug reads *IFB 2–2 SKE*, the wall clock
    21:14, the lamp's heartbeat getting stronger. · `hjarta`
15. 57.5–58.05 · Held breath: near-black, music ducked to silence. · `av`

**Act 5: GOAL (58–76)**
16. 58.05–62 *(the drop)* · Wide: the goal on TV (puck in the net, the goal
    light behind it) and the lamp's strobe and comets hit the room in the same
    frame. The leaf on the wall blazes. That is the TV-delay feature, shown
    without a word. · `mal` (weight 255)
17. 62–66 · Exterior: several windows in the block flash gold and green. · `mal`
18. 66–70 · Final whistle: the victory dance, gold and green chasing out from
    the middle. A cushion lies on the floor, the chip bowl is tipped. · `dans`
19. 70–76 · Wide room, still dancing. Two mugs on the table. · `dans` → `seger`

**Act 6: Full circle (76–86)**
20. 76–86 · Night. A slow pull back to the first living-room framing: green
    comets next to the dark TV, the jersey left on the sofa. Titles from ~79 s:
    the LövGlöd logo, *Glöden från läktaren, hemma hos dig.*, and `nurb.dev`.
    Fade to black by 86. · `vann`

The firmware timings are compressed to fit (the real walk-on is 2.5 min and the
goal up to 22 s), just as in the product film, but each mode is drawn exactly
as the lamp draws it. Small on-screen time stamps in Barlow (lower left,
*07:30*, *18:45*, *18:57* …) are welcome if they help the story; decide after
the animatic.

## The TV picture

Render the broadcast as its own Blender scene to an image sequence, then map
it as an emissive texture on the TV (with a believable panel look) so it
lights the room. Wide broadcast angle, stylized but convincing: the rink, the
boards, crowd as a blur of colour, green Björklöven players vs. black-and-yellow
Skellefteå, a puck, a minimal score bug in Barlow (*IFB 0–0 SKE* → *2–2* →
*3–2*), a game clock. Timeline: dark arena with sweeping spotlights during the
walk-on, puck drop at 46, the deciding goal at exactly 58.05 (the goal light
behind the net goes on in the same frame as the lamp's strobe), celebration
after. No real broadcast graphics, no SHL or broadcaster logos.

## How to work: four checkpoints with the user

Stop at each checkpoint and show the user before moving on.

1. **Script and light track.** Write `tools/match-day-movie/manus.py` in the
   same shape as `tools/produktfilm/manus.py` (LJUS, TAGNINGAR, texts, music,
   plus whatever the new scenes need: sky/sun keys, TV timeline, prop states
   per shot). Render the light track to `ut/ljusspar.png` and show it.
2. **Style frames.** One draft still per shot (20 stills), at `utkast`
   quality. This is where the look is approved: the room, the exterior, the
   TV, the wall projection. Expect a round of changes.
3. **Animatic.** The whole film at draft quality with the music and the cuts.
   Approve timing here.
4. **Final.** Estimate the render time from a few final-quality frames first
   and tell the user before starting a long render. 2,580 frames at 30 fps;
   aim for no more than ~30 s per frame at final quality on the M2 Max (use
   adaptive sampling and the denoiser, and render shots at different sample
   counts if that helps). Run long renders in the background.

## Deliverables

- `tools/match-day-movie/` with `README.md` (Swedish, in the style of
  `tools/produktfilm/README.md`: how to build, what each file does, how to
  change the film), `manus.py`, a scene builder, a build script, and any
  shared code factored out of `tools/produktfilm`.
- Output in `tools/match-day-movie/ut/`. Add it to `.gitignore`, as
  `tools/produktfilm/ut/` already is.
- The final film: `ut/lovglod-matchdag-final.mp4`, 1920×1080, 30 fps, H.264,
  with the music.

## Rules

- All geometry, materials and textures are made in code. No downloaded
  models, HDRIs or textures. The fonts in `tools/produktfilm/typsnitt/` and
  the logo in `brand/` are fine.
- Don't commit, tag or push unless the user asks. The repo's `CLAUDE.md` says
  to ask stable vs. pre-release before any commit; follow it.
- Be honest at the checkpoints about what doesn't look right yet.
