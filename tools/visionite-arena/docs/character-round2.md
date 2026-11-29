# Players, goalies and referees: round-2 critique

Judged 2026-11-12 against how an SHL broadcast looks and moves. Sources: `src/players.js`, `src/body.js`, `src/game.js`, `src/show.js`, `src/textures.js`, `src/main.js`; the builder's `shots/y-*.jpg` and `shots/z-*.jpg`; 28 new files `shots/r2-<name>.jpg` captured from the live app (contact sheets with bursts of 6–12 frames, 33–133 ms apart, one skater followed, plus two full main-camera frames); and five headless measurement scripts run over 300–600 s of simulated game at 60 Hz. No source file was edited.

Conventions as in `character-spec.md`. "Knee" is the interior angle (180° = straight). "Trunk" is the angle from vertical of the line pelvis joint → neck base, which is what the eye reads; it is not the `lean` variable in `pose()`.

Real-world numbers are typical values for elite hockey from general biomechanics knowledge. They were not measured from SHL footage in this round (see section D).

---

## A. Verdict

The rebuilt figure is a real step up: in a steady stride at speed it now reads as a hockey player (`r2-look-knees` bottom row, `y-20-stride`), the kit is recognisable, and the round-1 defects (squat, glove in face, bustle, brick skates) are gone. But the poses the builder verified are steady states that the live game almost never holds. The 2D simulation drives the skeleton with bang-bang motion (median acceleration 9 m/s², a "hockey stop" every 3.4 s per skater, the 55° start lean every 3.2 s, grip changes every 1.8 s), so in motion the figures twitch, pump up and down, swivel their skates, slide sideways and stride without pause. At rest the opposite happens: they stand at attention or glide as frozen statues, faceoffs are dropped before the centres are set (1 of 22 was set), and the goal celebration ends as a row of mannequins in the dark. Fix the motion inputs and the rest behaviour first (issues 1–9); the look issues (11, 13, 15, 20) matter, but nothing in the model is as damaging on the main camera as the way it moves.

---

## B. Issues, by impact on a broadcast viewer

### 1. Skaters accelerate like servos, not like 85 kg on ice

- **Seen:** `r2-sprint-start` (LW#71 goes 0.7 → 5.2 m/s in 0.47 s and you see one and a half pushes), `r2-main-burst`, `r2-stop-side`. From the main camera the pack moves like insects: instant starts, instant reversals.
- **Measured (play, skaters):** |a| median 8.96 m/s², 53.2 % of frames above 8 m/s², 64.5 % above 5. Lateral acceleration v·ω above 7 m/s² in 15.5 % of frames; the lean shown falls short of the lean the path needs by more than 10° in 10 % of frames.
- **Real:** forward acceleration falls with speed, roughly a = (v_max − v)/τ with τ ≈ 1.2 s: about 6 m/s² off the mark, 3 at 5 m/s, under 1.5 above 7 m/s. 0 → 5 m/s takes 1.0–1.3 s, 0 → 8 m/s about 3 s. A player spends most of a shift below 3 m/s². Turns are limited to about 6.5 m/s² lateral (33° lean). Only a committed hockey stop reaches 7–9 m/s².
- **Root cause:** `game.js` `steer()` l.498–503. A proportional servo `(want − v)·4.5` clamped to one isotropic `amax = 10.5`, with `want` jumping whenever the target moves.
- **Fix:** split the acceleration in the skater's frame.
  - Forward: `min(6.5, (vmax − v)/1.2)`.
  - Coasting drag when not striding: `0.25 + 0.012·v²`.
  - Braking without a stop action: at most 2.5 m/s². Up to 7.5 only inside the latched stop of issue 2.
  - Lateral: at most 6.5 m/s², i.e. limit path turn rate to `6.5/max(v, 1.5)` rad/s.
  - Arrival: `want = min(vmax, sqrt(2·2.5·dist))` so players coast into a spot instead of braking at it.
  - Low-pass the target point itself (0.3 s) so formation jitter does not become acceleration.

### 2. The stop is a blend weight, so it shows as a chair or a water-skier

- **Seen:** `y-31-tight` (yellow, centre), `r2-main-burst` +0 ms (#57 sitting), `r2-stop-side` (leaning back on parallel skates), `r2-brake-tight` (legs kicked out sideways, torso upright, at 4 → 2.6 m/s).
- **Measured:** stop weight above 0.1 in 13.7 % of all skater frames; 81 % of those frames are partial blends (0.1–0.85). Blade angle to the direction of travel: median 44° (a stop needs 70–90°, a glide 0°). In the full pose: knees 107°/128°, hip height 0.74 m, hips 0.39 m behind the feet, trunk only 16°, stance 0.34 m. At half weight: skates 40°, hips 0.23 m back, trunk 17°. 17.4 stop events per skater-minute.
- **Real:** hips and both skates snap 70–90° across the travel direction in 0.15–0.25 s. Stance 0.45–0.55 m with the skates staggered 0.15–0.25 m. Knees 100–115°. The whole body line, skates to shoulders, tilts 25–35° away from travel, so seen along the travel direction it is a sideways lean, not a sit. Trunk 35–45° forward of the hips; shoulders stay within about 30° of the old heading. Lasts 0.5–0.8 s from 6 m/s, with spray. A skater does it a few times per shift, not every 3 s.
- **Root cause:**
  - `game.js` l.522: `brake` is a 0.14 s low-pass of "decelerating harder than 5.5 m/s²", which issue 1 makes true constantly.
  - `players.js` l.174: `wStop` multiplies that by two more smoothsteps, so it is rarely 0 or 1.
  - l.244: `lean` goes to 27 nominal, which is 16° effective (issue 7).
  - l.322: the pelvis is pushed 0.30 m back along travel while l.298 keeps the feet 0.34 m apart with no stagger.
- **Fix:** make the stop a latched action with its own clock, like a shot.
  - Trigger in `steer()` when v > 3.5 and the stopping distance at 2.5 m/s² overshoots the target by more than 1 m.
  - Duration `v0/7.5 + 0.15 s`. Record `stop` (0..1) and `stopSide` in `FIELDS`.
  - Pose by clock: 0–0.2 turn-in (ease), 0.2–0.8 hold, 0.8–1 rise into the first crossover step.
  - Hold pose: skates 80°, stance 0.50 m, stagger 0.20 m, knees 105°, trunk 40°, chest counter-rotated to within 30° of travel, lean 28° applied about the skate line.
  - No stop pose at all for milder braking: just rise 10° at the knees and glide.

### 3. Posture pumps with raw acceleration

- **Seen:** `r2-sideways-slide` +133 → +200 ms (deep crouch, trunk about 55°, to upright in 67 ms), `r2-sprint-side` +166 → +250 → +416 ms (upright, lunge, upright).
- **Measured:** trunk angle rate p95 109°/s, above 90°/s in 7.1 % of frames. Pelvis height rate p95 0.97 m/s (the stride bob alone is 0.26 m/s). The start pose (lean to 55, flex to 80) is more than half on in 16.5 % of play frames, 18.6 separate episodes per skater-minute.
- **Real:** trunk angle changes at 60–90°/s at most outside falls and hits; hip height at 0.3–0.4 m/s. A start lean is held for 3–5 pushes (1.0–1.5 s) and released over 0.5 s.
- **Root cause:** `players.js` l.167–169 and l.242: `startK = sat(acc/6)·(1 − smooth(5, 9, v))` feeds `flex` and `lean` directly from `accel`, which has a 0.12 s filter (`game.js` l.521) and flips sign several times a second. Same for `wStop` (l.244) and `moving` (l.160).
- **Fix:**
  - Latch `start` in `steer()`: set to 1 when v < 2 and forward demand > 3 m/s², hold while v < 4.5, release with τ = 0.5 s. Record it.
  - Use speed filtered at 0.3 s for `moving` and the gait weights.
  - Slew-limit the two posture scalars in the game, not in `pose()`: flex at most 120°/s, lean at most 70°/s, and pass them as fields. This keeps `pose()` stateless and replays exact.

### 4. Skates slip, swivel and moonwalk

- **Seen:** `r2-sideways-slide` (5.8 m/s across the heading on two parallel skates), `r2-brake-tight`, `r2-stickhandle-front`.
- **Measured (blade direction vs the runner's own velocity over the ice, runner on the ice):**

  | State | Median slip | p95 slip | Sideways speed p95 |
  |---|---|---|---|
  | Forward 0.6–2 m/s | 15.3° | 80.5° | 2.63 m/s |
  | Forward 2–4 m/s | 3.3° | 53.0° | 1.94 m/s |
  | Forward 4–6 m/s | 1.4° | 21.9° | 1.53 m/s |
  | Forward 6+ m/s | 1.4° | 17.4° | 1.86 m/s |
  | Travel 75–126° off heading | 36.1° | 85.4° | 7.36 m/s |

  The forward rows exclude braking, crossovers, shots and celebrations. Blade yaw rate while on the ice exceeds 300°/s in 15.1 % of frames (p99 1290°/s). Steady state: 11.4° at 3 m/s, as reported. With the start cadence (`accel` 6): 44.5° at 3 m/s and 67.7° at 1.5 m/s.
- **Real:** a gliding blade travels along itself (under 5° of slip), and it cannot yaw faster than the path turns, about 150°/s when carving. Below about 2.5 m/s a start is running steps: the turned-out skate (50–60°) is planted and does not move over the ice at all while the body passes over it.
- **Root causes (three, all confirmed by `r2-slip.mjs`):**
  1. *Edge roll moves the runner off the planned path.* The stride path is solved for the ankle (l.306), then l.357–362 roll the boot about the ankle to follow the shin. The contact point moves up to 6.4 cm sideways during the late push. The planned path slips 2.5° at 3 m/s; the rendered runner slips 11.4°.
  2. *Stride length ignores speed and cadence.* `xe = 0.50`, `ze = 0.44` (l.277) are covered in `0.7/fr` seconds. At 3.8 pushes/s the foot moves back faster than the body moves forward, the no-slip yaw hits its 60° clamp (l.287) and the skate travels backwards over the ice.
  3. *Sideways travel is a steady state.* Between 75° and 126° off heading the strides are switched off (`wPiv`, l.165–166, l.297) and the lower body turns only about 30° towards travel (`psiL`, l.172). At 90° off heading the skates sit 36° and 50° from the heading, so 40–54° across the travel direction. This zone is 11.2 % of play, at a median 4.1 m/s.

  The yaw solver (l.283–291) also reads unfiltered `turn`, `mdir` and speed, which is where the 300°/s swivels come from.
- **Fix:**
  1. Treat the path point as the ice contact. After the first `legIK`, add `D.ANKLE·(a2.x, a2.z)` to the ankle target (a2 is the boot's up axis), then re-solve. The ankle then sits above the contact along the boot.
  2. Add a run gait below 3.5 m/s, weight `1 − smooth(1.5, 3.5, v)`: the stance foot is pinned in the world (body-relative velocity exactly −v), x = ±0.22 m, yaw 52° out, 6–8 cm lift, step length = v × stance time. Above that, limit the push so peak backward foot speed is at most 0.9 v: `ze·S ≤ 0.47·v/fr`.
  3. Remove sideways travel as a state (issue 5).
  4. Feed the yaw solver `turn` and `mdir` filtered at 0.25 s.

### 5. Everybody defending faces the puck, so they skate backwards and sideways at sprint speed and spin on the spot

- **Seen:** `r2-turn-front` (LW#71 at 7.7 m/s is seen from the front at +250 ms and from behind at +416 ms, then keeps skating backwards at 8 m/s), `r2-backward-side` (the D pops upright mid-pivot at +333 ms).
- **Measured:** backward travel 5.2 % of play at up to 8.7 m/s (p90 6.96). Sideways zone 11.2 % with p90 8.09 m/s. Heading rate is at the 7 rad/s cap in more than 10 % of play frames (13.7 % above 4 rad/s). Standing skaters (< 1 m/s) rotate faster than 1.5 rad/s in 10.5 % of their frames with both skates planted: a turntable.
- **Real:** only defencemen in gap control skate backwards for long, at no more than about 80 % of forward top speed (6–6.5 m/s). Nobody travels sideways. A forward/backward pivot at speed is an open-hip (mohawk) step taking 0.45–0.6 s at 300–350°/s. Forwards watch the puck by turning chest (up to 60°) and head (up to 80°), not the skates. A standing player re-orients with small steps at no more than about 2.5 rad/s.
- **Root cause:** `game.js` l.320 (`face = puck` for every formation player whenever the team is "def"), l.297 and l.288 (same for whistles and faceoffs), l.512 (one heading rate limit, 7 rad/s, for all speeds).
- **Fix:**
  - `steer()` picks one of two body orientations: heading along velocity, or opposite to it. Backward only for LD/RD (and a forward for at most 1.5 s) when the puck is ahead of them within 25 m and v < 0.8·maxV.
  - The remaining angle to the puck goes to `look` plus a new `chestTo` field (±60°).
  - Switching orientation is a latched 0.5 s pivot: lead skate lifted 8–10 cm and re-planted turned 180°, pelvis following at no more than 6 rad/s, knees held at 115°.
  - Heading rate limit 2.5 rad/s below 1 m/s, 4 rad/s otherwise.
  - When standing and turning faster than 0.5 rad/s, step in place: alternate 3 cm lifts with 25° yaw steps at 2.5 steps/s.

### 6. They never stop striding, and at top speed they stride like they are strolling

- **Seen:** `r2-ref-skate` (6.5 m/s on almost motionless legs: a conveyor belt), `r2-pass` (7.9 m/s at effort 0.2–0.4).
- **Measured:** in play, skaters stride (effort ≥ 0.12) 93 % of the time, glide 3 %, stand 4 %. While holding more than 6.5 m/s, effort has median 0.36.
- **Real:** roughly a third to a half of a shift is gliding. Holding 8 m/s needs near-full strides. A typical pattern is 3–6 pushes, then 1–2.5 s of glide losing 0.5–1 m/s.
- **Root cause:** `game.js` l.515: `striding = (want − sp)/3 + (al > 3 ? 0.55 : 0) + (sp > 6 ? 0.3 : 0)`. The middle term is nearly always on because of issue 1. The last term gives a flat 0.3 at any high speed.
- **Fix:**
  - Derive effort from thrust: `thrust = a_forward + 0.25 + 0.012·v²`, `effort = sat(thrust/4.5)`.
  - Apply the same drag in the dynamics when not striding.
  - Add a per-player burst timer (seeded): when the demand is below 0.35, alternate 1.0–2.5 s glides with 3–5 pushes at effort 0.6.
  - Officials use the same model.

### 7. Everything is 25 % more upright than specified, and shots are taken standing up

- **Seen:** `r2-pass` (7.9 m/s on a narrow stance, trunk near vertical by +250 ms), `r2-slap` (+266 and +400 ms: backswing with straight legs), `r2-stop-side`, `y-22-shots`.
- **Measured:**

  | State | Knees | Trunk | Stance |
  |---|---|---|---|
  | Glide, any speed | 142° | 16° | 0.30 m |
  | Cruise (effort 0.3, 7 m/s) | 129° | 21° | |
  | Sprint | 106°/133° | 33° | |
  | Slap shot | 137° | 13° backswing, 23° impact | 0.39 m |
  | Wrist shot | 136° | 15° | 0.39 m |
  | Pass | 133–137° | 19° | 0.39 m |

- **Real:**

  | State | Knees | Trunk | Stance |
  |---|---|---|---|
  | Glide with the puck | 125–135° | 30–35° | 0.38–0.42 m |
  | Cruise | 115–125° (glide leg) | 38–42° | |
  | Sprint | 100–110° | 45–50° | |
  | Slap shot at impact | 105–115° | 50° | 0.65–0.75 m, weight on the front leg |
  | Wrist shot | 115–125° | 40° | 0.55–0.65 m |
  | Pass | | 35° | |

- **Root cause:**
  - `players.js` l.257 and l.327–329. The lean is spread 35 % at the pelvis, 65 % at the waist and 100 % at the chest over segments of 0.12, 0.20 and 0.24 m. The pelvis-to-neck line therefore leans only 0.74 × `lean`: the spec's 45° sprint renders as 33°.
  - l.242: glide flex is `16 + 24`, with no speed term.
  - l.276: `xa = 0.09 + 0.045(1 − S)` gives a 0.27–0.30 m stance.
  - l.201, 213, 221: shots add only 7°, 9° and 3° of lean and do not touch flex or stance.
- **Fix:**
  - Spine weights `pitP = 0.55`, `pitW = 0.90`, chest × 1.25, which makes the pelvis-to-neck line lean 0.98 × `lean`.
  - Glide: flex `16 + 34·moving`, lean `8 + 24·moving`, `xa = 0.19` when S < 0.2.
  - Action overlays also drive flex and stance: slap flex +30° and stance to 0.70 m by u = 0.37, lean +30° at u = 0.55–0.62; wrist flex +18°, stance 0.60 m, lean +22°; pass lean +12°.
  - Front foot (the one opposite `hand`) steps 0.15 m toward `aim`.

### 8. At rest they are mannequins

- **Seen:** `r2-look-fullbody` (soldier at attention), `r2-whistle-rest` (frames 2–6: one frozen pose sliding at exactly 2.5 m/s for 2 s), `r2-cele-low` (opponents #29 and #57), `z-cele`, `y-10-idle`.
- **Measured:** idle pose knees 169°, trunk 6°, stance 0.25 m. Of all skater frames below 1 m/s, 50.7 % are "stiff" (knee > 160° and trunk < 12°): 71 % during faceoffs, 73 % during the goal phase. Conceding skaters are stiff in 39.9 % of goal-phase frames. Officials are stiff in 26.9 % of theirs.
- **Real:** nobody stands at attention on skates. Resting stance is 0.38–0.45 m wide, knees 150–158°, trunk 15–25°, stick across the thighs or blade on the ice with weight on it, constant slow drift. Waiting for a faceoff is a ready stance: knees 130–140°, trunk 30–35°, stance 0.5 m, blade down. After a whistle players coast in arcs, slow to 0.5–1.5 m/s over 2–3 s, look to the bench or scoreboard, tap a teammate. After conceding: heads down, slow glide to the bench or crease.
- **Root cause:**
  - `players.js` l.242 (`flex = 16`, `lean = 8` at rest; the round-1 checklist item 1 asked for exactly this and should be withdrawn), l.276 (stance).
  - `game.js` l.297: whistle target is "keep going", `vmax = 2.5`, effort 0, so the pose is constant.
  - `game.js` l.295: conceding team skates to a point and stands.
  - Idle life in `pose()` is ±3 cm sway and 0.4 cm breathing, too small to read.
- **Fix:**
  - Add a `rest` field (0..1, τ = 0.6 s) set by the game with a `restKind` by hash: 0 hands on knees with stick across thighs (knees 140°, trunk 45°), 1 upright glide with stick in one hand (knees 155°, trunk 15°), 2 leaning on the stick, blade on the ice (trunk 25°).
  - Ready stance for wingers and D during faceoffs.
  - Whistle: speed decays to 0.6–1.2 m/s in an arc toward the next faceoff position (turn 0.3–0.5 rad/s). Head yaw targets change every 2–4 s.
  - Idle sway ±5 cm at 0.25 Hz, breathing 1 cm at the chest.

### 9. The faceoff is dropped while the centres are still arriving

- **Seen:** `r2-faceoff-side` (home centre comes in at 3.8 m/s, brakes at 9.7 m/s², puck drops as he arrives; a winger stands next to the dot), `r2-faceoff-tight` (the best case: the second centre arrives at pT 1.6 and the puck falls at 2.2).
- **Measured (22 faceoffs):** at the drop, centre crouch median 0.28 and centre speed median 2.96 m/s. Other skaters: median 0.88, p95 5.5 m/s. Both centres set (crouch > 0.9, v < 0.3) in 1 of 22. The crouch pose in `y-23-cele` is therefore almost never on screen.
- **Real:** both centres are down and still for 1–2 s with blades on the ice. Eight other skaters are motionless on the circle and hash marks. The linesman stands beside the dot, bent 35–45° with the puck at belt height, and backs out after the drop.
- **Root cause:**
  - `game.js` l.394–395: `ready` means "within 0.7 m", with no speed or crouch test and a `phaseT > 2.2` gate. A 7 s timeout drops regardless.
  - l.289: crouch starts only inside 0.6 m at rate 5/s.
  - l.498: `want = dist·2.2 + 0.4` brings them in at about 2 m/s.
- **Fix:**
  - `ready` = every skater on the ice within 0.5 m of his target with v < 0.3, and both centres with crouch > 0.95 for at least 1.0 s, and the linesman's `sigT` held at 0.6 for at least 0.6 s. Timeout 12 s.
  - Arrival speed from issue 1.
  - Centres' crouch rate 3/s.
  - Hold the drawn pose 0.25 s after the drop before `act = 7`.

### 10. Pose pops: about 1.5 per second somewhere on the ice

- **Measured with the builder's `check.mjs`:** 793 single-frame bone spikes in 240 s (step > 8° and > 2.5× its neighbours). Of the first 400, 190 exceed 20° and 42 exceed 45°; the worst is 160–171°. They form 184 distinct figure-frames in about 120 s. By state:

  | State | Figure-frames | Bones | Largest |
  |---|---|---|---|
  | Turning | 49 | feet | 37° |
  | Braking to a standstill | 36 | thighs, feet | 100° |
  | Officials | 26 | thighs, upper arm | 51° |
  | Sideways zone | 21 | thighs, shins | 50° |
  | Goalie | 13 | hands | 107° |
  | Receive | 5 | top hand | 160° |
  | Poke check | 5 | hand, upper arm | 127° |
  | Wrist shot | 3 | stick | 151° |

- **Root causes (the first two are confirmed in code; the last four are inferred from the code and the state at the pop, not stepped through):**
  1. *Feet in turns:* the yaw solver on raw `turn`/`mdir` (issue 4).
  2. *Legs at low speed:* `psiL`, `wBack` and `wPiv` are gated by `smooth(0.5, 1.5, v)` on instantaneous speed (l.164–172). Braking at 10 m/s² crosses that window in 6 frames while `psi` is up to 1.05 rad. `mdir` also stops updating below 0.3 m/s (`game.js` l.518).
  3. *Referee's arm:* l.486 sets the elbow pole `a5.set(s, 0, −0.2)` the instant `sig` becomes 3 or 4, not blended by `w` (51° at `sigT` 0.01).
  4. *Stick flip:* l.437 pushes the blade out to `dmin = 0.45` from the top hand along the current offset direction. When an action path carries the blade under or behind the top hand, that direction reverses. The wrist-shot load point (l.195) is `relX − 0.95·sin(aim) + …`, which lands under the opposite hip when aiming to the stick side; the receive and poke targets (l.225, l.230) are free in `aimRaw`.
  5. *Top-hand roll:* l.529 builds the hand's reference from `(shoulder − grip)·0.5 + constant` projected off the shaft. It degenerates when the shaft is parallel to it (receive, celebration).
  6. *Blocker:* l.534 `if (a4.dot(a2) < 0) a4.negate()` is a discrete sign choice.
- **Fix:**
  1. Issues 1, 4 and 5 remove the first two.
  2. Line 486: `a5.lerp(pole, w)`.
  3. Author every blade target in polar form around the top hand's ground point (azimuth, radius ≥ 0.5 m) with the azimuth restricted to the stick-side half plane ±100°. Clamp `aim` for forehand actions to +35° toward the backhand side and let the body turn for the rest.
  4. Take the hand roll reference from the chest frame (chest-back × 0.6 + chest-down × 0.4), which the shaft cannot be parallel to.
  5. Blocker: fix the sign from `hd`, never from a dot product.

### 11. Characters are underexposed, black in the goal show, and barely touch the ice

- **Seen:** `r2-main-2`, `y-30-main`, `r2-cele-tight`, `r2-cele-low`, `z-cele`.
- **Measured on `r2-main-2` (main camera):** home jersey averages sRGB (19, 47, 23), about 15 % luminance, against ice at 218. The yellow jersey renders (182, 138, 37) against an albedo of (245, 179, 22). One sample of the ice directly under a skater is 25 % darker than the ice beside it. During the goal show the lights drop to 26 % (`L = 1 − 0.74·dim`) and the figures become silhouettes on bright ice.
- **Real:** broadcast arenas are lit to 1500–2000 lux from the whole ceiling. Dark green still reads green, helmets carry a long highlight, each skater has a soft but distinct shadow and a dark contact line under the blades. In a goal show the scorer is picked out by follow spots.
- **Root cause:**
  - `players.js` l.26–41: the character materials have no `envMap`. `main.js` l.67–71 builds `world.env` but assigns it only to ice, glass, aluminium and ducts, so characters get hemisphere plus three directional lights and no specular.
  - `show.js` l.226–227 dims every light. The pools and beams (l.41–53) are unlit additive decals.
  - `show.js` l.35–38: one 1.5 m radial blob at the root.
  - `textures.js` l.252: the home palette `#0c4a35` / `#0a3f2d` is near black after ACES.
- **Fix:**
  - Set `envMap: world.env`, `envMapIntensity` about 0.9 on `kitMat`, `jerseyMat` and `VISOR` (pass `world.env` in from `startShow`). Raise the two fill lights from 0.35 to 0.7.
  - Home jersey `#0f6a48`, pants `#0c5238` (visibly darker than the jersey so hips and torso separate), helmet `#0e5c40`.
  - Goal show: never dim below L = 0.6 for the key, and add two `SpotLight`s tracking `game.scorer` (angle 0.22, penumbra 0.5).
  - Contact: two skate-shaped blobs per figure (0.36 × 0.16 m, opacity 0.55, placed and turned from `K.foot`/`K.yaw`) plus one 1.1 m body blob (opacity 0.35) offset 0.25 m away from the key light.
- **Targets:** home jersey G ≥ 85 and yellow jersey R ≥ 215 on the main camera. Ice under the skates ≥ 35 % darker than beside them. Jersey luminance in the goal show ≥ 55 % of normal.

### 12. The goal celebration is a clump, then a line-up

- **Seen:** `r2-cele-tight` (pT 3.5–4.5: five bodies in one blob, sticks at all angles; pT 6.0: five figures side by side, upright), `r2-cele-low`, `z-cele`.
- **Measured:** teammates within 0.7 m of the scorer (bodies are 0.59 m wide) in 19.4 % of their frames. Median distance 1.33 m.
- **Real:** the scorer glides 1–2 s with one or both arms up, usually toward the boards. Teammates arrive one after another over 1–2 s, each from a different side, into a hug with helmets together and one arm round a shoulder. After 3–4 s all five skate past their bench in single file for glove taps. The other team drifts away.
- **Root cause:**
  - `game.js` l.293–294: mates target `scorer + 1.0 m` at a random `seed` angle, all at once at phaseT 1.
  - l.537: `separate()` allows 0.6 m.
  - l.293: `cele` drops to 0 at 5.5 s with nothing scheduled after, so they stand in the idle pose.
  - `show.js` l.143–148 cuts back to the main camera on that.
- **Fix:**
  - Give each mate a slot on a 0.85 m ring (angles −80°, −30°, +30°, +80° about the scorer's heading) and an arrival delay of 0.5 s × rank by distance.
  - Keep `separate()` at 0.8 m in the goal phase.
  - From phaseT 5: single file past the home bench at 4 m/s, 1.5 m apart, bench-side glove raised (`act` 10).
  - Opponents: `rest` kind 0 or 1, head pitched down 20°, gliding at 1–2 m/s to bench or crease.

### 13. Goalie look: white egg, two planks and a clipboard

- **Seen:** `z-live-2`, `z-live-4`, `z-live-1`, `r2-look-details` (mask, front-quarter), `r2-goalie-shuffle`, `y-24-goalie`.
- **What is wrong:**
  - The home mask is a white ovoid with a green cap and two yellow wedges. It is the brightest object on the ice and reads as a ball.
  - The pads are flat 28 × 15 cm slabs with a visible gap to a thin dark leg behind them (side view).
  - Thighs and pants are skater-sized, so the silhouette is narrow against a 1.83 m goal.
  - The blocker is a thin rectangle seen edge-on. The trapper is a white ellipsoid.
- **Real:** mask shell with a chin that drops 5–6 cm below the jaw, a flatter forehead, the cage recessed in an eye opening, and paint in club colours (white is an accent, under 25 %). Pads 28 cm wide, 93–97 cm tall including an 18 cm thigh rise, 15–18 cm deep with a rounded outer roll, calf and knee wings wrapping the leg, boot break of 40–50°. Pants 55–60 cm wide. Chest and arm unit 70–75 cm across with 15 cm arm floaters. Blocker board 38 × 20 × 5 cm, top third bent back 20°, with a side wall over the index finger. Trapper 38–40 cm with a visible cuff, thumb and a T-web pocket.
- **Root cause:**
  - `body.js` l.346–358 (lofted egg plus cage patch) and `textures.js` l.519–527 (base `#f3f3ef`).
  - `body.js` l.389–397: one 6-ring loft at exponent 4, one box as the boot, one tube as the roll. Nothing behind the face, no thigh rise.
  - l.176 and l.209: `wP = 1.16` pants.
  - l.279–281: two boxes. l.268–271: box, ball and tube.
- **Fix:**
  - Mask: add a chin ring `[-0.06, .050, .062, .040]` and a forehead ring with exponent 3. Inset the cage 1.2 cm. Paint the base in `main`, with yellow leaf shapes and a white stripe.
  - Pads: add a thigh rise (rings up to +0.50, width .125), inner knee wing and calf wrap (two boxes 0.10 × 0.30 × 0.06 behind the face plate, skinned to the pad bone). Outer roll radius 0.035. Three horizontal break seams as 4 mm grooves in the loft.
  - Pants ×1.30. Arm tubes ×1.5 with a floater bulge at the elbow.
  - Blocker: bevelled 5 cm board plus a side wall.
  - Trapper: cuff box, thumb tube and a web strip between thumb and fingers, in `padSide` white with `main` trim.

### 14. Goalie motion: instant butterfly, saves at arm's length

- **Seen:** `r2-goalie-save` (stance at 0 ms, knees on the ice by +100 ms; the puck reappears at +233 ms a metre in front and nothing reached for it), `r2-goalie-shuffle` (eight frames, one pose, while moving 0.7 → 0.1 m/s).
- **Measured:** the puck is 1.07 m (mean, n = 13) from the goalie's centre when the save is decided.
- **Real:** the drop takes 0.18–0.25 s. Recovery takes 0.4–0.6 s, one leg first. The puck visibly meets a pad, the stick, the blocker (deflected to the corner) or the trapper (caught and held), and the goalie follows it with head and shoulders. Between shots he is never still: shuffles of 0.25–0.3 s and small depth adjustments.
- **Root cause:**
  - `game.js` l.277: `1 − exp(−14·dt)` reaches 0.9 in 0.16 s, and `players.js` l.157 `smooth(0, 0.9, …)` sharpens it.
  - `game.js` l.431–434: any "save" shot is stopped when within 0.85 m of the goalie's centre, and `save()` l.479–482 respawns the rebound 0.5 m in front.
  - `reach` only scales glove and toe positions (`players.js` l.272, 398, 494–495). No limb is aimed at the puck.
  - Step animation uses `gm` from lateral velocity (l.268–273) and is zero when he drifts forward or back.
- **Fix:**
  - Butterfly rate 9 down, 3 up, with the `reach`-side leg rising 0.15 s later.
  - On a shot, compute the crossing point in the goalie's plane (already done for `reach`). Choose the limb by height and side: pad < 0.30 m, stick for the five-hole, blocker or trapper above. Drive that limb's IK target to the point during the last 0.15 s.
  - Decide the save when the puck is within 0.25 m of that limb's world position. Start the rebound, or the freeze with the trapper closing on the ice, from there.
  - Idle: T-push or shuffle steps from any velocity component. Glove micro-motion ±3 cm at 0.5 Hz.

### 15. Silhouette: a slim man in a T-shirt and board shorts

- **Seen:** `r2-look-fullbody` (all four tiles), `r2-look-knees` (top row), `y-12-heads` (head back), `z-live-2` (#47's neck).
- **What is wrong:**
  - Shoulders slope and end at the arm. Sleeves are 13–14 cm tubes hanging straight down.
  - Pants are 44.6 cm wide, the same colour as the jersey, and end as a square-cut tube.
  - Legs below are long and thin.
  - A bare skin-coloured neck 8–10 cm long shows between helmet and collar from every angle, worst from behind.
- **Real:** shoulder caps stand 2–3 cm proud of the upper arm and are squared (60 cm across). Sleeves are baggy: 16–17 cm at the upper arm, 15 cm over the elbow pad, 13 cm at the forearm. Pants are a stiff shell 50–52 cm across the hips, each leg 25–26 cm wide at a flared hem that stays put when the thigh moves. Shin guards make the knee 15 cm and the calf 14 cm wide. The helmet's rear rim sits 3–4 cm above the collar, with a neck guard and hair in between; from behind no skin shows.
- **Root cause:**
  - `body.js` l.182 (torso rings; chest .275, shelf .290).
  - l.197 (cap ellipsoid 0.060 × 0.056 at x = 0.235, inside the shelf).
  - l.201 (sleeve radii .066–.072).
  - l.209–216 (pelvis .214, leg tube .110–.125 × .100).
  - l.297–298 (guard radius .062 up to +5.5 cm, then a .053 skin tube to +12.5 cm).
  - `D.NECK = 0.10` (l.13).
- **Fix:**
  - Caps: radius 0.075 × 0.062 × 0.11 at x = 0.262·wT, y + 0.492.
  - Sleeve rings `.082, .086, .082, .076, .080 (elbow, −.014), .070, .062, .054`.
  - Pants: pelvis ring .250 × .170, leg tubes `.124, .130, .130, .132, .138` × `.112`, weighted 65 % pelvis / 35 % thigh at the hem so the shell lags the thigh.
  - Shin rings +0.006 all round.
  - Neck: `D.NECK = 0.075`, guard to +0.075 at radius .066, skin tube radius .060, plus a hair band below the shell at the back (`JR.hair`, already in the atlas).
- **Targets:** shoulder width ≥ 0.60 m, pants ≥ 0.50 m, visible bare neck ≤ 4 cm in front and 0 from behind.

### 16. Bodies pass through each other

- **Seen:** `r2-slap` +133 ms (shooter and #7 share a torso), `r2-brake-tight` +83 ms, `r2-sideways-slide` +400 ms (two heads on one body), `r2-ref-penalty` (referee skating through a player), `r2-wrist` (a defender's stick through the goalie's pads), `r2-stickhandle-front` (skater inside the crease with the goalie).
- **Measured:** on average 0.48 pairs of figures are within 1.0 m of each other in any play frame, and 0.09 stick heels are inside another figure's body cylinder (r < 0.22 m).
- **Real:** contact is constant, but it is contact: shoulders meet, players bounce off or lean on each other, sticks are lifted or tied up, and nobody but the goalie stands in the crease.
- **Root cause:** `game.js` `separate()` l.534–540: a positional push-apart at 0.95 m, applied after movement, with no velocity response. Officials are included but have no avoidance. The crease is not an obstacle (only the goal frame, l.507).
- **Fix:**
  - Separation radius 1.05 m, with velocity exchange along the contact normal (restitution 0.2) and a 0.3 s "bump" overlay: chest roll ±8° away, inner arm tucked.
  - Add the crease (radius 1.83 m) to `steer()` as a soft obstacle for non-goalies.
  - Officials steer around skaters with a 2.5 m look-ahead.
  - Before posing, if the blade target of A lies inside B's cylinder, pull it to the surface.

### 17. Hands come on and off the stick every two seconds

- **Measured:** 32.6 grip changes per skater-minute. One hand on the stick in 44.9 % of play frames.
- **Real:** two hands in or near the play. One hand in a long sprint or back-check away from the puck, held for seconds. A change every 5–10 s at most.
- **Root cause:** `game.js` l.530–531: `two` is an instantaneous OR of thresholds (`effort < 0.45`, distance < 6 m) with a 0.14 s filter and no hysteresis. Effort itself oscillates (issue 6).
- **Fix:** go to one hand only after 1.0 s of effort > 0.7 with the puck more than 9 m away and not the intended receiver. Return to two at under 6 m or effort < 0.4. Minimum dwell 1.5 s. Transition 0.3 s.
- **Target:** at most 6 changes per skater-minute, one-hand share 15–25 %.

### 18. Starts have neither the cadence nor the steps

- **Measured:** 2.85 pushes/s mean (median 3.02) over the first 0.8 s. Because of issue 1 a start lasts under 0.5 s, so only 1–2 pushes are seen.
- **Real:** 3–5 short running steps at 3.3–3.8 per second, skates turned out 50–60°, lateral reach 0.25–0.30 m, trunk 50–55°, both arms driving.
- **Root cause:** `players.js` l.168 and `game.js` l.526 tie cadence to instantaneous `accel/6`, and the phase gate `smooth(0.1, 0.35, effort)` starts from an effort that takes 0.2 s to rise (`game.js` l.516).
- **Fix:** use the latched `start` of issue 3 for cadence (`fr = 2.1 + 1.6·start`). Set effort to at least 0.8 the frame `start` latches. Use the run gait of issue 4.
- **Target:** 3.3–3.8 pushes/s, and at least 3 pushes before 4.5 m/s.

### 19. Officials glide like chess pieces

- **Seen:** `r2-ref-skate`, `r2-faceoff-side` and `r2-faceoff-tight` (linesman bolt upright until the last frames), `r2-ref-penalty`, `r2-main-2` (two officials standing straight-legged).
- **Measured:** the referee in `r2-ref-skate` holds 6.5 m/s at effort 0.30 for the whole burst. Officials are stiff (knee > 160°, below 1 m/s) in 26.9 % of their frames. Backward share of their moving time is 23.8 %.
- **Real:** referees skate hard to keep position (trunk 25–35°, arms pumping, whistle hand closed) and stop with a real stop. They skate backwards a lot, facing the play. Standing, they bend slightly with hands on knees or hips. The linesman is already bent, puck at his belt, while the centres set.
- **Root cause:** same effort formula (issue 6) with `maxV` 6.5. `players.js` l.241 (`flex = 20 + 22·max(eff, 0.4·moving)`, `lean = 9 + 13·eff`). `game.js` l.557–560: the drop signal starts only when he is within 0.5 m, and the faceoff can drop 0.3 s later.
- **Fix:** issues 1, 5, 6 and 8 apply to officials. Upright set: flex `24 + 30·eff`, lean `12 + 20·eff`. Standing: `rest` kind "hands on hips". Start `sig = 5` when the linesman reaches the dot and hold it at 0.6 until the readiness test of issue 9 passes.

### 20. Kit and head details that show in the tight camera

- **Seen:** `r2-look-details`, `r2-look-fullbody`, `y-12-heads`.
- **Each with cause and fix:**
  - *Collar edge is saw-toothed and "furry".* The yoke is textured by a top-down planar projection (`body.js` l.191) onto a nearly vertical collar, so texels smear. Give rings `[0.565…0.60]` their own cylindrical strip in the atlas.
  - *Skate tongue is a detached plate standing in front of the shin; the boot is a smooth clog.* `body.js` l.244 (one box, rotated 0.35) and l.240–243. Loft the tongue as part of the boot's front two sections. Add a white lace panel (`KR.lace` exists and is unused) and a grey toe cap ring.
  - *Chin strap is a thick black V hanging 2 cm off the jaw.* l.330, radius 0.006 through points at z 0.058–0.086. Pull it onto the jaw line (z 0.05–0.07), radius 0.004.
  - *Face is a flat mask with a wedge nose.* l.304–309. Acceptable at tight-camera distance. Add cheek and brow rings (exponent 2.4) and move the eyes 4 mm deeper if a closer camera is ever used.
  - *Pants and jersey are the same green.* See issue 11.
  - *No captain's C or A.* Add as a chest patch by roster flag.
  - *Gloves are short.* Cuff 9 cm + hand 9 cm = 27 cm overall against 34 cm real. Lengthen the cuff ring to +0.11.

### 21. Stickhandling: the lean, not the hop, is the problem

- **Seen:** `r2-stickhandle-front`: a carrier at 3 m/s banked 35–40° with both skates together, like a motorcycle.
- **Measured:** blade heel height while dangling p95 2.9 cm, max 3.2 cm, as reported.
- **Real:** the blade does clear the puck (2.5 cm) when it changes side, but as a toe-up roll over 80–100 ms. At 3 m/s nobody leans past 15°.
- **Root cause:** the lean follows from `turn` up to 3.5 rad/s at any speed (`game.js` l.520, 523); issue 1's lateral limit fixes it. The hop is `ily = 0.03·(1 − sideF²)` (`players.js` l.407) with `sideF = tanh(2.5·cos)`, a 40 ms flip.
- **Fix:** use `tanh(1.4·cos)` so the crossing takes about 90 ms. Add blade roll (`cup`) of 35° through the crossing so the toe leads. Lift 2.6 cm.

### 22. Bench, penalty box and line changes

- **Seen:** `r2-bench-change`, `r2-ref-penalty` (last two tiles).
- **What is wrong:** ten identical sitters with sticks held vertical like spears. Three staff built from cylinders and spheres, far below the players' level of finish. A changing player skates to the boards and leaves again as someone else. The penalised player sits rigid.
- **Real:** some players sit, two or three stand at the door or lean on the boards, sticks at varying angles. The outgoing player steps through the door or over the boards while the incoming one jumps on 1–2 m away.
- **Root cause:** `players.js` l.611–644 (`buildBenches`: one sit pose, `rnd`-varied only in lean and blade position; staff from primitives). `game.js` l.259–266 swaps identity in place.
- **Fix:**
  - Bake three bench poses: sit upright, lean forward with elbows on knees, stand at the boards with forearms on the dasher.
  - Stick angle from −25° to +25°.
  - Build staff from the official body with a coat material.
  - Line change: at the boards, fade the outgoing figure over 0.3 s while a second `Skater` enters from the bench door 1.5 m away (needs one spare figure per team).

---

## C. Acceptance checklist for this round

Measured over a 600 s simulated game at 60 Hz with forced goals and penalties, skaters only unless stated. Current value in brackets.

**Motion inputs**

1. Acceleration magnitude in play: median ≤ 2.5 m/s², share above 8 m/s² ≤ 3 % [8.96; 53.2 %].
2. 0 → 5 m/s takes 1.0–1.4 s [about 0.5 s].
3. Lateral acceleration above 7 m/s² in ≤ 2 % of frames [15.5 %].
4. Committed stops: 2–5 per skater-minute [17.4]. During a stop: blade angle to travel ≥ 70° for ≥ 60 % of its frames [median 44°], stance 0.45–0.55 m [0.34], trunk 35–45° [16°]. No frame with stop weight between 0.15 and 0.85 outside the first and last 20 % of the stop clock [81 % of braking frames].
5. Backward travel only by defencemen (plus ≤ 1.5 s spells by forwards), never above 6.5 m/s [8.7]. Travel more than 60° off the body's forward or backward axis in ≤ 1 % of play frames [11.2 %].
6. Heading rate ≤ 4 rad/s outside a latched pivot [at the 7 rad/s cap in > 10 %]. Below 1 m/s, heading rate above 1.5 rad/s in ≤ 1 % of frames [10.5 %].

**Posture and gait**

7. Trunk angle rate p95 ≤ 60°/s and never above 150°/s [109; 8464 frames]. Pelvis height rate p95 ≤ 0.40 m/s [0.97].
8. Start pose episodes ≤ 4 per skater-minute [18.6]. Start cadence 3.3–3.8 pushes/s with ≥ 3 pushes before 4.5 m/s [2.85].
9. Blade slip on the ice (runner direction vs its own velocity):

   | Band | Target p95 | Now |
   |---|---|---|
   | 0.6–2 m/s | ≤ 20° | 80.5° |
   | 2–4 m/s | ≤ 12° | 53.0° |
   | Above 4 m/s | ≤ 8° | 17–22° |

   Steady state at 3 m/s ≤ 4° [11.4°]. On-ice blade yaw rate above 300°/s in ≤ 2 % of frames [15.1 %].
10. Gliding (effort < 0.12, v > 0.6) 30–50 % of play time [3 %]. Effort ≥ 0.7 whenever v > 0.85·maxV and not decelerating [median 0.36].
11. Trunk (pelvis → neck): glide 28–35° [16°], cruise 36–42° [21°], sprint 44–50° [33°]. Glide stance 0.38–0.42 m [0.30].
12. Slap shot at impact: knees ≤ 118°, trunk ≥ 45°, stance ≥ 0.62 m [137°, 23°, 0.39]. Wrist shot: knees ≤ 126°, trunk ≥ 36° [136°, 15°].
13. Pops (`check.mjs` definition): ≤ 20 bone events in 240 s and none above 30° [793; worst 171°].
14. Grip changes ≤ 6 per skater-minute, one-hand share 15–25 % [32.6; 44.9 %].

**Set pieces and rest**

15. Faceoffs with both centres set (crouch > 0.9, v < 0.3) for ≥ 1.0 s before the drop: ≥ 95 % [1 of 22]. All other skaters below 0.3 m/s at the drop [p95 5.5].
16. Skaters below 1 m/s with knee > 160° and trunk < 12°: ≤ 5 % of such frames in every phase [50.7 % overall; 73 % in the goal phase]. Rest stance 0.38–0.45 m [0.25].
17. Goal phase: teammates closer than 0.75 m to the scorer in ≤ 2 % of frames [19.4 % under 0.7 m]. No skater stationary for more than 1.5 s. A fly-by starts by phaseT 5.5.
18. Goalie: butterfly drop 0.18–0.25 s [about 0.10]. At every save the puck is within 0.25 m of a pad, glove, blocker or stick at the frame it stops [1.07 m from centre].
19. Contact: stick heels inside another body ≤ 0.02 per frame on average [0.09]. No two torsos closer than 0.7 m outside the goal phase.

**Look**

20. Main camera (`r2-main-2` framing): home jersey mean G ≥ 85 [47], yellow jersey mean R ≥ 215 [182], ice under the skates ≥ 35 % darker than beside them [25 % at one sample]. Goal show: jersey luminance ≥ 55 % of normal.
21. Shoulder width ≥ 0.60 m [0.59], pants width ≥ 0.50 m [0.446], upper-arm sleeve diameter ≥ 0.16 m [0.14]. Bare neck ≤ 4 cm in front and none from behind [8–10 cm].
22. Goalie: mask white area ≤ 25 %. No gap visible between pad and leg from the side. Pants ≥ 0.55 m wide. Blocker ≥ 4 cm thick with a side wall.

**How to measure.** The numbers above come from five scripts in the scratchpad, run with `node --import ./register.mjs <script>` from that folder. They are not part of the repo; copy them into `tools/` if they should survive the session.

- `/private/tmp/claude-501/-Users-p950mbc--claude-spares-spare-1ReFtF/7b448212-f291-470c-9a7e-346761b23103/scratchpad/r2-measure.mjs` (slip by state, lean and height rates, stiffness, braking, faceoffs, turntable, grip changes, goal phase, officials)
- `/private/tmp/claude-501/-Users-p950mbc--claude-spares-spare-1ReFtF/7b448212-f291-470c-9a7e-346761b23103/scratchpad/r2-dyn.mjs` (accelerations, stops per minute, blade yaw rate, slip by condition above 4 m/s)
- `/private/tmp/claude-501/-Users-p950mbc--claude-spares-spare-1ReFtF/7b448212-f291-470c-9a7e-346761b23103/scratchpad/r2-more.mjs` (static pose table, start episodes, backward and sideways speeds, save distance)
- `/private/tmp/claude-501/-Users-p950mbc--claude-spares-spare-1ReFtF/7b448212-f291-470c-9a7e-346761b23103/scratchpad/r2-slip.mjs` (planned path vs rendered runner)
- `/private/tmp/claude-501/-Users-p950mbc--claude-spares-spare-1ReFtF/7b448212-f291-470c-9a7e-346761b23103/scratchpad/r2-boards.mjs` (stick heels inside bodies and outside the boards, 300 s)

Pops are counted by the builder's `check.mjs` in the same folder.

---

## D. Not checked

- **No reference footage.** I had no SHL video or stills to put beside the frames, and I did not open the Björklöven reference photo used in round 1. The "real" numbers are typical values for elite hockey. The home green in particular should be compared with a real broadcast frame before the palette is changed.
- **No continuous video.** Everything visual was judged from stills and bursts. "Twitchy" and "pumping" are inferred from the rates in section C plus the bursts, not watched at 60 fps.
- **Pop causes 3–6 in issue 10** are from reading the code against the state logged at the pop. I did not single-step them.
- **Pop totals.** The 793 figure is `check.mjs`'s own summary. Its dump is capped at 400 events, so the per-state table covers roughly the first half of the run.
- **Butterfly timing** is from frames 33 ms apart and the code constant. My automated timer was faulty and is not quoted.
- **Shadow darkness** rests on one clean sample. The second sample landed on an ice logo.
- **Replays.** The `playback()` path in `show.js` was not inspected; neither was whether new latched fields (`stop`, `start`, pivot, `rest`) need the `MIX` clock treatment. They do need adding to `FIELDS`.
- **A clean low-speed start from the front** (`r2-start-fq`) was not captured: no skater met the condition in 1000 s of simulated play.
- **Penalty box up close.** The glass and boards hide most of the figure from every camera I tried.
- **Performance and draw calls** after the proposed changes; the net camera; sound.
- **The live page was left with `world.manualCam = true`,** as I found it. Press A or reload to return to the director's cameras.
