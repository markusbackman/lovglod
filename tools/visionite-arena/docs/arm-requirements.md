# Arms, hands and stick — critique and requirements

Source frames: `shots/arm-01…08-*.jpg` (30 poses × 5 angles: front, front-quarter, right side, back, left side;
a left-shot and a right-shot skater side by side). Captured with `tests/helpers.js` (`__studio`, `__sheet`).

## What is wrong now

1. **Hands clasped at the belly.** In idle, glide, stride, turns and carry both gloves sit almost together in
   front of the navel/crotch, on the body midline. It reads as hands folded, not as holding a stick.
2. **Chicken wings.** Both elbows flare out sideways symmetrically. From behind the player looks like he has his
   hands on his hips (arms akimbo); from the front the upper arms form a diamond.
3. **Stick too upright and between the legs.** The shaft drops almost straight down from the hands and the blade
   lands between or just in front of the skates, so the stick crosses the body centre in front views.
4. **Arms do nothing while the body moves.** Stride phases, left/right turns and crossovers show the same frozen
   arm shape; no shoulder counter-rotation, no stick leading into the turn, no reach.
5. **Wrist shot wind-up (`wrist1`)**: forearms cross over the chest and the lower arm disappears behind the top
   arm; elbows point up and out.
6. **Slap-shot follow-through (`slap3`)**: stick ends up high across/behind the head with both arms folded in
   front of the face while the legs are in a wide squat — it should finish low-to-mid, pointing at the target,
   arms extended.
7. **One arm vanishing.** From side views the far arm is fully hidden and the near arm is folded tight against
   the torso; from quarter views the lower-hand arm is foreshortened into a stub.
8. **Proportions.** Upper arms read short and the shoulder-to-elbow sleeve bulges; forearm + glove look thin
   compared with the shoulder cap; elbows have no pad volume.
9. **Left/right handedness** mirrors correctly, but because of 1–3 both handednesses look nearly identical from
   the front — handedness should be obvious at a glance.

## Requirements (the sub-agent must verify every one, for a left-shot AND a right-shot skater)

Conventions: "top hand" = hand at the butt end; "lower hand" = hand down the shaft; "stick side" = the side the
blade is on (lower-hand side). Distances in metres, angles in degrees, measured from the posed skeleton by script.

### A. Two-handed neutral (idle, glide, stride, carry, turns)
- A1. Top hand sits in front of the **top-hand-side hip**: 0.10–0.25 m lateral from the body midline on its own
  side, 0.15–0.35 m in front of the pelvis, between hip and lower-rib height. Never across the midline.
- A2. Lower hand is 0.35–0.55 m down the shaft from the top hand and lies **on or outside the midline toward the
  stick side**, 0.25–0.50 m in front of the pelvis, lower than the top hand.
- A3. Hand separation in 3D ≥ 0.35 m in every two-handed pose.
- A4. Shaft angle to the ice 35–55° in idle/glide/stride/carry; blade centre 0.7–1.2 m from the pelvis,
  forward and to the stick side (lateral offset ≥ 0.25 m to the stick side). The shaft never passes between the
  legs and never crosses the far leg in a front view.
- A5. Elbow flare: each elbow's lateral distance from the trunk axis ≤ shoulder half-width + 0.10 m. Top-hand
  elbow points back/down (behind the hand), lower-hand elbow points down/outward-forward with the arm
  clearly extended (elbow angle ≥ 120° in idle/glide, ≥ 100° in carry).
- A6. Top-hand elbow angle 70–120°.
- A7. No interpenetration: upper arm, forearm and glove capsules stay ≥ 1 cm outside the torso and pants
  volumes, and gloves do not intersect each other or the thighs.

### B. Visibility / silhouette
- B1. From front and both front-quarter views (±45°) both arms are individually visible: each forearm projects
  ≥ 60 % of its length outside the other arm's projection, and neither glove is hidden behind the other.
- B2. From behind, elbows do not protrude more than 0.08 m beyond the shoulder line on either side (no akimbo).
- B3. From the main broadcast camera (≈ (0, 12, 29) looking at centre ice) handedness is recognisable: blade and
  lower hand clearly on the stick side.

### C. Motion coupling
- C1. Stride: shoulders counter-rotate against the hips (chest yaw ±6–12° in opposite phase to the pushing leg);
  hands move with the chest and the blade sweeps 0.10–0.25 m laterally per stride; arms are not rigid.
- C2. Sprint one-handed (hands = 0): free arm swings fore–aft 0.35–0.60 m at the hand in opposite phase to the
  same-side leg, elbow 80–110°, hand stays outside the torso; the stick arm drives the stick forward/back with
  the blade on or just above the ice; the stick does not cross in front of the legs.
- C3. Turns and crossovers: blade and hands lead to the inside of the turn (blade lateral offset shifts
  ≥ 0.20 m toward the inside compared with straight skating), inside shoulder drops with the lean; left and
  right turns are mirror images for a given handedness only in the lean, not in the grip.
- C4. Backward skating: stick in front on the ice, top hand at the hip or one-handed with the free arm out for
  balance; no clasped hands.
- C5. Hockey stop: stick stays on the ice in front, arms brace forward, not folded.

### D. Shots and passes (check wind-up, load, release, follow-through)
- D1. Wrist shot: wind-up pulls the puck back on the stick side with the lower arm extended down the shaft and
  the top hand in front of the chest/hip — forearms never cross each other; at release the lower hand pushes
  through and the top hand pulls back; follow-through ends with the blade pointing at the target at 0.3–1.0 m
  height, both arms extended forward (elbows ≥ 140°), chest rotated toward the target.
- D2. Slap shot: backswing blade apex 1.2–1.7 m behind/above on the stick side with the lower arm nearly straight;
  top hand stays below chin height; follow-through ends with the shaft pointing at the target between waist
  and shoulder height, arms extended, weight on the front leg — the stick must NOT end across or behind the
  head and neither glove may pass in front of the face.
- D3. Forehand and backhand pass: blade sweeps along the ice; backhand pass has the blade on the top-hand side
  with the lower arm crossing in front of the body below chest height — the only pose where a hand may cross
  the midline, and by ≤ 0.25 m.
- D4. Receive, poke check, faceoff: blade on the ice, both arms visible, poke check extends the lower arm or goes
  one-handed with a straight arm.
- D5. In every action frame: gloves ≥ 0.20 m from the head (except celebrations), and no arm segment passes
  through the torso.

### E. Rest and celebration
- E1. Rest poses: stick across the thighs/knees or planted on the ice; hands at least 0.30 m apart; no clasping.
- E2. Celebration poses keep elbows ≤ 150° hyper-extension limits and the shoulders plausible (upper arm within
  170° of elevation); stick not through the helmet.

### F. Joints and proportions
- F1. Elbow angle always within 35–175°; shoulder twist continuous (no flips) across each action's 0→1 clock and
  across a full stride cycle (max per-frame bone step ≤ 8° at 60 Hz for arm bones).
- F2. Upper arm 0.30–0.34 m, forearm 0.27–0.30 m (for the 1.85 m reference skater); visible elbow-pad volume;
  forearm/glove width ≥ 70 % of upper-arm width; shoulder cap blends into the sleeve without a ball-on-stick look.

### G. No regressions
- G1. `tests/check.mjs` pop count not higher than before (51 events / 240 s, none > 30°).
- G2. `tests/arm.mjs`, `tests/replay.mjs`, `tests/smoke.mjs`, `tests/stats.mjs` still pass / stay in range
  (150–190 shots, 4–8 goals per 60 min); blade still flat on the ice and puck on the blade when carrying.
- G3. Goalies, referees and linesmen checked for the same faults (A7, B1, F1) and fixed where they share the code.
- G4. Draw calls per character unchanged; ~100 fps.

## Evidence required
Regenerate the same 30-pose × 5-angle sheets after the fix (`shots/arm2-*.jpg`), add a main-camera sheet, a
stride-cycle burst, a wrist-shot burst and a slap-shot burst (8 frames each), and a table of A1–G4 with
measured before → after numbers for both handednesses.
