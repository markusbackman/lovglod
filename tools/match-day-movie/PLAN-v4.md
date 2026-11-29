# Derbykvällen v4 — rework plan

> **Done.** All phases carried out; the final v4 film was rendered on Runpod
> 2026-11-20 (`ut/kvall/lovglod-derbykvall-v4.mp4`). Kept as a record.

Goal: someone who has watched a derby at home thinks "that's exactly how it
feels — I want that lamp". Not "nice render".

Ground rule: the lamp is never shown brighter than it really is (an ad that
oversells the product is misleading, and the people who buy it will notice).
We get drama from darkness, timing, framing and sound — not from turning up
the LEDs. Today the render uses 0.6 W per LED (`scen.DIOD_W`), 30 LEDs. Before
anything else, check that against a photo of the real lamp in a dark room.

## What's wrong today (v3), biggest first

1. The person reads as a CG avatar (MakeHuman): plastic skin, rubber-suit
   shirt, no face reaction. Every shot they're sharp in exposes the film.
2. The goals don't hit. At 1–1 the lamp is a small dot and the room doesn't change.
3. The sound has a 10–14 dB hole from 14 to 29 s, and there's no TV
   crowd, no room sound — half of the feeling of watching a game is missing.
4. The TV close-ups (34, 37 s) show the game simulation; it looks like a video game.
5. Small things: the hard-to-read blurry-leaf shot at 13–15 s, the black TV
   rectangle with a light blob in the end card.

## Phases — each ends in a cheap check before any money is spent

### 1. Sound (no render needed) — ~1 h
- One continuous bed: the intro music stays under the whole game at about
  −4 dB, never −12. Total range over the film within ~4–5 LU (today 14).
- TV crowd under the whole game, low, from `ljud/freesound-icmusic-detroit-publik-268932.mp3`
  (the crowd file we already use for roars), filtered like a TV speaker.
- 1–1: a real lift — crowd roar + the music opening up, not a lone roar in silence.
- Heartbeat section and the 2–1 drop stay as they are (they work).
- Room: a few quiet foley moments (couch creak when he leans in, a bottle
  set down) — only if they sound real; none is better than fake.
- **Check:** loudness curve per second + you listen to the new mix on top of v3's picture.

### 2. Story and edit (script only, `kvall_manus.py`) — ~2 h
Rework the shot list around three beats, so the 57 s feel like a game evening:
- **Before (0–10 s):** quiet room, the lamp breathing in standby, the team
  comes out → the lamp wakes. (Keep — this works.)
- **The game and 1–1 (10–27 s):** replace the blurry-leaf shot with a clear
  one; at 1–1 cut to a frame where the green light visibly moves over the
  room and the person (wall, ceiling, face in silhouette), not a wide shot
  where the lamp is a dot.
- **Final minutes and 2–1 (27–47 s):** heartbeat; the lamp and the fan in the
  same frame; the strobe on 2–1 in the lamp and on the wall right behind it
  (the fan sits ~3 m away: the real lamp doesn't reach him, so we don't
  pretend it does).
- **After (47–57 s):** keep the calm pull-back and end card; fix the black
  TV blob in the end card.
- No shot gets close to the TV picture; the TV is always out of focus or far away.
- **Check:** animatic — `--kvalitet skiss`, every third frame, ~30 min on the Mac — sent to you.

### 3. The person — make them the viewer's stand-in, not a character — ~3 h
MakeHuman will not pass as a real person in a sharp close-up, whatever we do.
Ads with CG people solve it by never letting you study them:
- Backlit by the TV and the lamp: a silhouette with green light on the edge
  of the face and shoulders. Never front-lit, never in sharp focus up close.
- Focus on the lamp, the person soft in the foreground or background.
- Show what a fan does, in details: hands on the scarf, the bottle, leaning
  in during the final minutes, the arms up at the goal — in silhouette.
- Keep today's fixes (shirt hugging the skin, fist-pump instead of arms
  straight up). Add a scarf around the neck — it also hides the neck/shoulder joint.
- Alternative if this isn't enough: a scan-based human (paid add-ons such as
  Human Generator or Character Creator). Costs money and a day of work;
  I'd only go there if the silhouette approach fails the check.
- **Check:** 6 stills at film quality of the shots with the person.

### 4. Light at the goals — ~2 h
- During the game the room lights are dimmed (realistic: people do this
  for a big game) so the lamp is the light that changes the room.
- Exposure per shot so the green actually reaches walls, ceiling and the
  person — within what 30 LEDs at the real power can do.
- **Check:** the same stills; compare to the photo of the real lamp.

### 5. Finish — ~1 h
- Grade, grain and a touch of lens imperfection, the same over all shots.
- Motion blur on the cheering if it's not already on.
- **Check:** 10 film-quality stills across the film.

### 6. Full render on Runpod
- Only after phases 1–5 are approved. Same setup as v3: 8 GPUs, ~30–40 min, ~$4.
- Build, measure (frames, loudness ~−14 LUFS, curve), send you the phone copy.

## Decisions (Doomhammer, 2026-11-19)
1. Person: the silhouette approach.
2. Room lights: a soft dim during the game. Not dark.
3. Reference photo: `referens/lampan-vardagsrum.jpg`, the real lamp in the living
   room in the evening, in standby (warm amber).
   What the photo says, and what the render must match:
   - The edge LEDs read as separate dots along the leaf outline; the face is dark,
     the text lit from the edge only.
   - With the room lamps on, the lamp's light reaches the tabletop and things
     within ~30 cm (the cable, the base). It does not light the walls.
   - So at the goals, with a soft dim, the honest effect is green on the table,
     on nearby objects and on the person's face and hands if they're close —
     not a green room. Phase 4 has to work within that: put the person and
     objects near the lamp rather than turning the lamp up.
   - Phase 4 check: a still framed like the photo, side by side with it.

## Status
- Phase 1 done: mix in `kvall_bygg.py`. −14.4 LUFS, LRA 4.0 LU (was 14), no hole;
  TV crowd bed from 76 s in the crowd file; intro music −4 dB under the game,
  full at 1–1; the pause before 2–1 is still ~16 dB down.
  Listening copy: `ut/kvall/lovglod-derbykvall-v3-nyttljud-mobil.mp4`.
- Phase 2 + 3 (changed by Doomhammer 2026-11-19): **no person in the picture.** The
  MakeHuman fan looked too bad. The camera is the viewer instead
  (`kvall_manus.py`, `blickar()` in `kvall.py`): walks in from the kitchen and
  sits down (0–5 s), watches from the sofa at eye height with the bottles and chips
  in the room, jumps up at 1–1 and sits down again, leans in during the final
  minutes, jumps up at 2–1, celebrates at the sofa and sinks back content while
  the lamp dances (no walk to the lamp: Doomhammer). Goal shake calmed to ~0.4°; the fist-pump bob stops ~3 s after 2–1 (a longer rhythmic bob read as footsteps), then he stands still until he sits at ~44 s. Lamp close-ups and the room shots in between are unchanged. No shot
  shows the empty sofa. `personen.py` is kept but not built (`PERSON = False`).
- Phase 4: `DIOD_W` 1.4 → 0.25 W per LED (≈3.5 lm at full, against the 14 W ≈ 200 lm
  shelf lamp), the room lamps dim to 38 % at puck drop and come back to 70 % after
  the win (`dampa()` in `kvall.py`).
- Phase 5: motion blur, bloom, vignette, AgX contrast and grain were already on.
