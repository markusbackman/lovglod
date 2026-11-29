# Players, goalies and referees: critique and build spec

Grounded in `/Users/p950mbc/Development/3d-printing/björklöven-esp32/tools/visionite-arena/src/players.js`, `game.js` (`steer()`), `textures.js`, `show.js`, all 29 `x-*` frames and the Björklöven reference photo. No files were edited. All angles below that I attribute to the current build are computed from the constants in `players.js`.

Conventions: model faces +z, left is +x, `hand = +1` means blade on the left. "Interior knee angle" is 180° for a straight leg.

---

## 1. APPEARANCE ISSUES (most damaging first)

1. **Permanent toilet squat** (every frame; worst in x-a-1..6, x-c-1..4, x-g-1..4). `hipH` 0.83 idle / 0.76 at effort with a 0.89 m leg gives an interior knee angle of about 98° standing still and 87° skating. Target: 155–165° idle, 135–140° coasting, 105–120° on the glide leg in a stride.
2. **Top-hand glove sits in front of the face** (x-a-1..6, x-c-1..4, x-b-1..3, x-d-1). The stick is forced through `B=(0.34,0,0.98)` at a 52° shaft angle and extended 1.5 m, so the butt lands at y≈1.13–1.18 m, level with the chin of a crouched player. Target: top hand at hip-to-lower-rib height (0.85–1.0 m), 10–20 cm ahead of and outside the off-side hip; shaft 35–50° to the ice.
3. **Pants swing out behind like a bustle** (x-a-1..6, x-c-2, x-h-1..2). `G.pants` is parented to the torso group, which pitches 27–54° as one rigid block. Target: a separate pelvis taking about 35% of the trunk lean, with the rest spread over waist and chest.
4. **No shoulders, no neck; the torso is a tube.** The loft is 52 cm at the chest and 47 cm at the hip (ratio 1.11), with the neck ring buried inside the head. Target: 58 cm across the shoulder pads, 44–45 cm pants width (ratio 1.28–1.36), squared pad shelf, visible 5–6 cm neck with a dark neck guard.
5. **Head is a ball stack** (x-b-1..3, x-g-1..4). A hemisphere dome sits on a featureless sphere face; no ear guards, rim, vents, jaw or nose. The 16%-opacity visor reads as a grey blindfold. Target: shell 20.5 cm wide × 27.5 cm long, rim 2.5 cm above the brows, ear guards down to the earlobe, occipital drop at the back, chin strap, visor 8.5 cm tall with a visible top band.
6. **Skates are black bricks, and steel renders black.** The boot is two boxes with no holder or tongue. The runner uses `metalness 0.9` but the scene has no `scene.environment`, so it reflects nothing. The boot only yaws: it never rolls onto an edge or pitches at toe-off (x-a-3, x-a-5). Target: four readable parts (boot, tongue, white holder, bright runner), with the boot oriented in yaw, pitch and edge roll.
7. **Rigid roll lifts and sinks the skates** (x-b-1..3: outside foot floating as a "hoof"). `tilt.rotation.z = -roll` rotates the whole body about the ice origin; at 0.42 rad a foot 0.47 m out moves ±19 cm vertically. Target: runners stay on the ice; the lean is taken by pelvis shift and leg IK.
8. **Gloves are 14.5×20×15 cm cubes** with no cuff, fingers or thumb, and do not wrap the shaft. Target: 34 cm overall, flared cuff 15 cm wide overlapping the sleeve, three backhand rolls, four finger rolls curled around the shaft, separate thumb.
9. **Stick is wrong in four ways.** The blade is built perpendicular to the shaft (real lie is about 135° between shaft and blade), so the toe sits roughly 11 cm off the ice in the carry pose. The blade points along the direction of travel like a ski instead of presenting its face to the puck. It is a flat 1.2 cm slab with no curve. The away stick is solid cream; there is no tape or knob. Target: shaft 30×19 mm, blade 27 cm × 7 cm × 6 mm with a 12–15 mm curve, lie 5.5, taped blade, white butt knob.
10. **Limbs are bare capsules.** No elbow pads, no knee-cap bulge, no pant-hem bell, no sock-into-skate taper. The thigh capsule is pants-coloured, so pants, thigh and jersey merge into one dark blob for the home team (x-i-main-wide).
11. **Kit detail is wrong against the reference photo.**
    - Sleeve stripes repeat on upper arm and forearm because both meshes reuse the 0..1 sleeve UV (x-b-1..3, x-a). The real shirt has one triple stripe at the elbow and a yellow number on the upper arm.
    - Jersey texture is 512×256, so names are about 30 px tall and soft in tight shots. Target: numbers 25–30 cm tall, names 7.5–10 cm.
    - Missing: white sponsor patches on the yoke and under the number (use the project's fictional sponsors), small white helmet-back numbers.
    - The hem is an open zero-thickness ring; it should hang loose over the top 35–45% of the pants.
12. **Shading is toy plastic.** Everything except helmets is `MeshLambertMaterial` with flat colours: no AO at armpit, crotch or hem, no fabric response, no gloss difference between nylon pants, jersey, plastic and leather. Renderer `antialias` is false, so sticks are 1 px shimmering hairlines on the main camera (x-i).
13. **Goalie** (x-f-1..2).
    - Head is a ball covered by a `wireframe: true` `MeshBasicMaterial`: triangle diagonals show and it ignores scene lighting.
    - Pads are elliptical cylinders with no flat face, outer roll, knee stack or boot break; black thigh stubs show above them.
    - Blocker is a floating plaque and the trapper a white disc; both are held at identity rotation, tight to the ribs, with arms effectively invisible.
    - Shoulders are too narrow (62 cm; target 68–70 cm with a boxy chest protector).
    - Stick blade points up-ice instead of lying across the five-hole.
14. **Referee** (x-g-1..4, x-a-4, x-h-1..2).
    - Black cube gloves; officials are bare-handed with a finger whistle.
    - Orange bands appear on forearms as well as upper arms. Target: upper arms only, referees only, about 9 cm wide; linesmen none.
    - The shirt hem is a hard box skirt; trousers are two thin capsules ending in bricks. Target: straight trousers 22 cm wide at the hem, covering the skate tongue.
15. **No individuality.** Height varies only 0.97–1.03, with no build variation, no hair or beard under the helmet, and five flat skin colours. Target: height ±5%, shoulder and hip width ±6% independently, both hashed from the number.

---

## 2. MOVEMENT ISSUES

1. **There is no skating stride** (x-a-1..6). Feet are body-local sinusoids. The push leg peaks at an interior knee angle of about 111° and is never extended; the push foot goes only 0.30 m out and 0.40 m back; recovery lift is 9 cm; nothing ever plants or glides.
   - Real stride: glide knee 105–120°; push leg extends to 160–170° at toe-off, ending 0.50–0.55 m lateral and 0.25–0.35 m behind the pelvis, with the heel lifting last (boot pitch −20 to −30°).
   - Recovery: a low arc 8–15 cm high passing close behind the support heel, landing under the centre of mass.
   - Each skate is on the ice about 58% of its cycle, giving roughly 16% double support.
2. **Cadence is inverted.** `phase` rate `(5.2+0.55·v)(0.35+0.65·effort)` gives about 1.65 pushes/s from a standstill and 3.1 at 8.5 m/s. Real: 3.3–3.8 pushes/s for the first 3–4 choppy strides, 2.0–2.3 at 5–6 m/s, 2.4–2.8 at top speed (8–9.5 m/s), zero when coasting.
3. **Skates side-slip.** Yaw is `0.14+0.55·push·effort` regardless of speed. A blade can only travel along itself, so the turn-out must fall with speed: 50–60° on starts, about 12° at 8 m/s.
4. **No weight transfer or counter-rotation.** Hip sway is ±3.5 cm, bob 1.2 cm, twist ±6°. Real: pelvis shifts ±8–10 cm over the glide skate, bob 3–5 cm, pelvis yaw ±8°, chest counter-rotates ±10–12°. Trunk lean should be about 8° idle, 22° coasting, 35° cruising, 45° sprinting, 55° on starts; currently it is 27° at rest.
5. **Both hands are welded to the stick and the blade is always on the ice.** A skater sprinting without the puck carries the stick in the top hand and pumps the free arm diagonally (shoulder +40°/−25°, elbow about 95°); the blade swings ±0.35 m and lifts 5–15 cm.
6. **Turns** (x-b-1..3). Rigid roll, no crossovers, no inside-foot lead. Real lean is `atan(v·ω/g)` (47° at 7 m/s and 1.5 rad/s) with both skates on edge, the inside skate 0.15–0.30 m ahead and the inside knee about 20° more flexed. Above roughly 0.8 rad/s under power the outside leg crosses 10–15 cm past the midline at 2.5–3 steps/s.
7. **Backward and lateral skating do not exist.** `steer()` lets `h` face the puck while velocity points elsewhere, and the forward cycle plays regardless. Real backward skating: C-cuts with both skates always on the ice, stance 0.45–0.55 m, knees about 110°, trunk 15–25°, alternating heel-out carves of 0.25–0.35 m at 1.6–2.2 per second, one hand on the stick.
8. **No stops.** Deceleration is a coast. A hockey stop takes 0.35–0.6 s: hips and both skates turn 70–90° to travel, body leans back 20–30° from the direction of motion, knees at 90–100°.
9. **Puck handling** (x-c-1..4). A ±20 cm blade sine at 1.4 Hz with the puck glued to one side and no blade roll. Real: 2.5–3.5 Hz below 4 m/s, with the blade switching forehand to backhand each half-cycle and cupping ±20–30°. Above 6 m/s the puck rides on the forehand 0.9–1.2 m ahead and to the side, pushed every 0.5–0.7 s; the lower hand is 0.40–0.50 m below the top hand.
10. **Shot** (x-d-1..5). One 0.55 s pendulum.
    - The blade lifts 55 cm while the puck slides along the ice underneath it.
    - At release (`shoot = 0.5`) the blade is still about 0.7 m behind and 0.3 m in the air.
    - Chest twist snaps by about 25° on the first frame and back on the last.
    - Legs keep striding; hands do not slide; there is no weight transfer or shaft flex.
    - Real wrist/snap shot, 0.45–0.5 s: load 0.20 s (puck drawn to beside the back skate, blade closed 20°, chest −35°), sweep 0.10–0.12 s over 0.9–1.1 m with the blade on the ice, release ahead of the front skate with wrists rolling, chest to +40°, back leg extending and lifting.
    - Real slap shot, 0.9–1.0 s: backswing 0.35 s to a blade height of 1.2–1.7 m with the lower hand 0.55–0.65 m down the shaft, downswing 0.15–0.18 s striking the ice 0.25 m behind a stationary puck, 5–8 cm shaft bow, follow-through 0.3 s toward the target.
11. **Passing and receiving have no animation.** The puck simply leaves. Real pass: 0.30–0.35 s sweep with the head turning to the target 0.2 s early and the blade finishing low (≤15 cm) pointing at the receiver. Receive: blade presented 0.3 s early, then cushioned back 0.15–0.20 m over 0.12 s.
12. **Celebration** (x-e-1..2). Every player holds the same pose (stick in both hands overhead), wobbling in unison at `sin(t·9)`, stacked in a clipping conga line. Real: the scorer raises one or both arms with the stick in one hand, drops to a one-knee glide, or fist-pumps (0.35 s per pump); teammates arrive staggered into hugs and glove taps.
13. **Faceoff** (x-h-1..2). The centre's stance is too narrow (0.60 m; real 0.75–0.90 m) and the blades interpenetrate on the dot. The lower hand should slide to 25–40 cm above the heel, trunk 50–60°, head up. The linesman stands upright with arms hanging: `p.dropping` exists in `game.js` but is not a pose field. He should bend 30–40° at the hips with the puck hand at belt height (0.9–1.0 m), flick the hand down, and back out. Wingers idle in the default squat.
14. **Goalie.** Feet never move relative to the body: no shuffle (0.25–0.3 s) and no T-push (0.4–0.5 s). Stance is too narrow and upright (x-f); gloves do not track the puck. Butterfly is one lerp with pads following the shin line; I could only assess this from code because no frame shows it. Real butterfly: drop in 0.18–0.22 s, pad faces vertical toward the shooter, knees sealed, toes 1.0–1.2 m apart, trunk 10–15°; recovery 0.35–0.45 s, one leg at a time.
15. **Referees** (x-g-1..4: essentially one pose across four frames). Stride amplitude is halved onto an already tiny stride. No backward skating, although officials do it constantly. Arm swing should be ±0.30 m with elbows at 100–120°. No signals at all: goal point, washout, delayed-penalty arm, icing arm.
16. **No idle life and no blending.** There is no breathing, weight shift, stick tap or rest-on-knees. `sit` and the shot overlay switch as hard steps.

---

## 3. BUILD SPEC

### 3.1 Skeleton and mesh

One `THREE.SkinnedMesh` per character with a flat skeleton: every bone is a direct child of the root and `pose()` writes absolute transforms, so the existing IK carries over.

- **Bones (22 for a skater):** pelvis, waist, chest, neck, head, upper arm ×2, forearm ×2, hand ×2, thigh ×2, shin ×2, foot ×2, hem, stickUpper, stickLower. Goalie adds pad ×2. Officials omit the stick bones.
- **Skinning:** each part is rigid to one bone, with two-bone blends over 6–10 cm at waist, shoulder, elbow, knee and pant leg. Shoulder caps are 60% chest / 40% upper arm; pant legs 70% thigh / 30% pelvis; hem ring 100% hem bone.
- **Geometry groups:** group 0 uses the per-identity jersey material; group 1 uses a per-team kit atlas.
- **Bench and penalty box:** pose once, then CPU-skin into the existing static merge (about 20 lines).

### 3.2 Proportions (size 1.0 = 185 cm barefoot, 1.93 m helmet top on skates)

| Segment | Length (m) | Notes |
|---|---|---|
| Ice to ankle joint | 0.115 | sole at 0.055 |
| Shin | 0.43 | |
| Thigh | 0.46 | hip joints ±0.095; hip height 1.005 standing straight |
| Pelvis to waist | 0.12 | |
| Waist to chest | 0.20 | |
| Chest to neck base | 0.24 | shoulder joints ±0.20, 0.05 below neck base |
| Neck | 0.10 | |
| Head | 0.23 + 0.03 shell | |
| Upper arm / forearm | 0.30 / 0.27 | grip centre 0.09 past the wrist |

### 3.3 Shapes

`loft()` gains a superellipse exponent `n` per ring (2 = ellipse, 3.5 = boxy). Rings are `[y from hip line, half-width, half-depth, z-offset]`.

- **Jersey**, 24 segments: hem `[-0.14, .250, .175, -.01]`, `[-0.05, .245, .170]`, waist `[0.12, .225, .150]`, ribs `[0.28, .250, .160, +.01]`, chest `[0.40, .275, .165, +.015]`, pad shelf `[0.49, .290, .150]` with n=3.5, `[0.535, .265, .130]`, collar `[0.565, .120, .105]`, `[0.60, .085, .090]`. Add a 1.5 cm inward lip at the hem. Keep back at u=0.25 and chest at u=0.75, but stop v at the pad shelf so the texture is not squeezed into the collar.
- **Shoulder caps:** half-ellipsoids 0.13×0.09×0.15 at x=±0.245.
- **Sleeves**, 12 segments: radius 0.075 → 0.062, elbow-pad bulge 0.072 biased 1.2 cm to the rear, forearm 0.060 → 0.050 tucked into the cuff. Dedicated UVs so the stripe and number appear once.
- **Pants:** pelvis block 0.225×0.165, y +0.10 to −0.10, 2 cm tailbone bulge. Leg tubes y −0.06 to −0.36, 0.118 → 0.125 (bell) × 0.105, front flattened (n=3.5) as the thigh guard. Hem ends 5–6 cm above the knee. Colour 12–15% darker than the jersey.
- **Shin and sock**, 12 segments, rings by distance below the knee: `[+0.07, .062, .068]`, knee cap `[0, .072, .078, +.022]`, `[-0.07, .060, .066, +.012]`, calf `[-0.18, .064, .070, -.008]`, `[-0.32, .050, .054]`, `[-0.40, .046, .050]`. Clear-tape gloss bands at −0.09 and −0.36.
- **Skate** (origin at ankle):
  - Boot lofted along z through six sections, from heel (z −0.085, width 0.062, tendon guard to y +0.11) to toe cap (z +0.205, width 0.085). Overall length 0.29, maximum width 0.098.
  - Tongue: plate 0.07 wide, up to y +0.13, tilted 20° forward.
  - Holder: two white pillars from y −0.060 to −0.100 with a bridge.
  - Runner: 0.288 × 0.016 × 0.005, bottom at y −0.115, ends radiused upward. Material: `0xcfd6dc`, roughness 0.3, metalness 0.3, a little emissive so it never renders black.
- **Glove:** flared cuff (radius 0.058 → 0.070×0.055, 9 cm long), three backhand rolls (10.5 × 3.5 × 2.8 cm), four finger rolls curled 100° around a 3 cm grip, thumb capsule, lighter palm.
- **Head:** skull ellipsoid 0.078×0.115×0.098, tapered jaw, nose wedge 2.2 cm, brow shadow painted, 5 cm stubble or hair band below the shell by hash.
- **Helmet:** shell 0.103×0.138 half-extents with front rim, ear guards, occipital drop, two 6 mm ridges, painted vents, chin strap, neck guard. Visor: arc ±75°, radius 0.108, 8.5 cm tall, opacity 0.28, with an opaque top band and a light edge line. A rear number decal quad samples the jersey texture.
- **Stick:** 1.55 m. Shaft eight-sided 30×19 mm in two bones (flex up to 6°). Blade in 10 segments along a 13 mm curve, 27×7 cm, set at lie 5.5 with the face open 6°. Tape from heel to toe in black or white by hash; 6 cm knob.
- **Goalie:**
  - Pads 28 cm wide × 94 cm × 15 cm, flat face (n=4), outer roll, three knee breaks, boot break of 40°.
  - Trapper 38 cm with a T-pocket; blocker board 38×20 cm curved at the top.
  - Chest and arms 68 cm across; pants 52 cm.
  - Mask shell with an alpha-tested cat-eye cage texture (`alphaTest 0.5`, lit).
  - Stick paddle 66×9 cm, blade 39×9 cm.
- **Officials:** fitted shirt with an elastic hem, straight trousers, bare skin hands with a silver finger whistle (referee), orange 9 cm bands on upper arms (referee only).

### 3.4 Materials and textures

- **Per-identity jersey texture, 1024×1024, cached as today:** torso wrap, both sleeves (number plus one triple stripe at the elbow), collar, helmet-number patch, sponsor patches.
- **Per-team kit atlas, 1024×1024, canvas-drawn:** colour plus a roughness map. Roughness: helmet 0.25, jersey 0.8, pants 0.9, leather 0.6, tape 0.4.
- **`MeshStandardMaterial` throughout,** with baked vertex-colour AO at armpits, crotch, under the hem, inside cuffs, under the helmet rim and behind the knees (0.55–0.8 multiplier).
- **Anti-aliasing:** enable MSAA, or widen the shaft with distance, so sticks are at least 2 px on the main camera.

### 3.5 Budget

- **Triangles:** skater about 5,500 (cap 9,000). Roughly: jersey 1,350, sleeves 480, pants 520, shins 430, skates 520, gloves 600, head 260, helmet 620, stick 220. Goalie up to 8,500. Sixteen characters total under 110k.
- **Draw calls:** two colour groups, one visor, two shadow-pass draws: at most 5–6 per character, down from about 22 plus 22 for shadows.

### 3.6 State fields

Keep the existing fields and add the following, all computed in `steer()` or the game and all smoothed there.

| Field | Meaning |
|---|---|
| `mdir` | velocity bearing relative to heading (rad) |
| `turn` | turn rate (rad/s), 0.15 s smoothing |
| `accel` | signed longitudinal acceleration (m/s²) |
| `hands` | 0..1 two-hand blend |
| `act` | action id: 0 none, 1 wrist, 2 slap, 3 forehand pass, 4 backhand pass, 5 receive, 6 poke, 7 faceoff draw |
| `aim` | target bearing relative to heading (rad) |
| `sig`, `sigT` | official signal id and progress; includes the linesman drop |
| `gmove`, `reach` | goalie lateral intent and save side, each −1..1 |

- `shoot` stays as the 0..1 action clock. Duration becomes per action: wrist 0.50 s, slap 0.95 s with release at 0.62, pass 0.32 s.
- `mdir`, `act`, `sig` and `aim` must be added to the no-lerp wrap list in `playback()`, which currently exempts only indices 2, 4 and 9.
- Change `roll` to `atan(speed·turn/9.81)`, clamped to ±0.6.
- Change phase rate to `π·f`, where `f = 2.1 + 1.5·sat(accel/6)·(1−sat(v/6)) + 0.5·smoothstep(6,9,v)` pushes per second, gated by `smoothstep(0.1, 0.35, effort)`.

### 3.7 Motion layers (all pure functions of state and `t`)

**Layer 1: gait weights.** Forward, backward (|`mdir`| > 2.1), crossover (|`turn`| > 0.8, effort > 0.4, v > 3), stop (`accel` < −6, v > 3) and idle, built from smoothsteps and normalised.

**Layer 2: feet in the ground frame.** Forward stride per leg, `u` = cycle 0..1, other leg offset by 0.5, `S` = effort:

| Phase | u range | Path |
|---|---|---|
| Glide | 0.92 → 1.15 | x 0.09 → 0.11, z +0.10 → +0.06, on the ice |
| Push | 0.15 → 0.50 | x = 0.11 + 0.42·e·S, z = 0.06 − 0.32·e·S, with e eased in and out |
| Toe-off | 0.50 → 0.56 | boot pitch to −25°, y to 0.05 |
| Recovery | 0.56 → 0.92 | x 0.53 → 0.09, z −0.26 → +0.10, y = 0.02 + 0.10·sin(πr)·S |

- **No-slip yaw:** `ψ = atan2(ẋ, v + ż)` from the analytic path derivative, clamped 0–60°, using 55° below 1.5 m/s.
- **Edge roll:** equal to the shin's inclination in the frontal plane.
- **Backward:** C-cut path with y = 0 always.
- **Crossover:** the outside foot's x target reaches −0.12.
- **Stop:** both feet yaw ±80°.

**Layer 3: pelvis.** Sits over the support-weighted feet plus a lateral offset of `hipHeight·tan(roll)`; feet stay on the ice. Sway ±0.09 m, bob 0.04 m at twice the leg frequency, yaw ±8°, hike ±6°.

| State | Glide-knee flexion | Trunk lean |
|---|---|---|
| Idle | 18° | 8° |
| Coast | 40° | 22° |
| Cruise | 60° | 35° |
| Sprint | 75° | 45° |
| Start | 80° | 55° |
| Faceoff | 80° | 55° |
| Backward | 70° | 20° |
| Official | 25–45° | 10–25° |

**Layer 4: legs.** Two-bone IK with the knee pole along the foot's yaw direction (knee tracks over the toes).

**Layer 5: spine and head.** Lean split 35/30/35 across pelvis, waist and chest. Chest counter-twist ±11°. Side-bend of −0.4·roll so the head stays level. Head aims at `look` with yaw ±80° and pitch −20..+40°, split 65/35 between head and neck.

**Layer 6: stick and arms.**
- Solve the blade first: contact point, yaw and cup roll. The shaft leaves it at the lie angle.
- Top hand sits at stick length along the shaft and is clamped to at most chest height −0.15 m and at least 0.12 m from the head, by pushing the blade outward. This removes the glove-in-face bug.
- Lower hand slides by state: 0.45 m carry, 0.60 m shot, 0.30 m faceoff.
- `hands < 0.5`: top-hand carry with the free arm swinging.
- `bladeWorld()` returns the mid-blade face contact point at ice level, offset by puck radius to the cupping side. Add `puckWorld()` for the stationary puck during a slap backswing.

**Layer 7: action overlays.** Hermite keyframes on blade target, cup, chest twist, pelvis weight shift, hand slide and back-leg kick. Each is windowed by a weight that ramps in over the first 15% and out over the last 20%, and is strictly additive so nothing pops. Covers wrist shot, slap shot, forehand and backhand pass, receive, poke check, faceoff draw, three celebration variants plus a teammate hug (variant chosen by number hash, timing offset by `rnd`), and official signals.

**Layer 8: secondary motion.** Hem bone lag proportional to speed and `sin(2φ)`, shaft flex, breathing at 0.27 Hz, idle weight shifts every 3–6 s from hashed noise on `t`.

**Goalie.** Stance 0.60 m wide, knees at 120°, trunk 38°. Gloves 0.45 m out, 0.35 m ahead, at 0.8 m height, tracking the puck bearing. Blade flat across the five-hole 0.35 m ahead of the toes. Shuffle or T-push chosen from `gmove`. Pad bones rotate independently of the shins in the butterfly.

---

## 4. ACCEPTANCE CHECKLIST

1. **Idle posture:** interior knee angle ≥155°, trunk lean ≤12°, helmet top at 1.90–1.96 m at size 1.0.
2. **Sprint, side view:** push-leg knee reaches ≥160° at every toe-off; glide knee 100–115° at mid-push.
3. **Push extent:** at full extension the push skate is ≥0.50 m lateral and 0.25–0.35 m behind the pelvis centre.
4. **Ground contact:** stance runners stay within ±5 mm of the ice for any roll up to 0.6 rad; recovery lift is 8–15 cm.
5. **No side-slip:** stance-skate yaw is within 8° of that skate's world velocity direction above 2 m/s.
6. **Cadence:** 3.3–3.8 pushes/s in the first 0.8 s from rest; 2.3–2.8 at ≥8 m/s; none when effort <0.1.
7. **Top hand:** never above chest height −0.10 m and never within 0.12 m of the head centre outside celebrations; the face is unobstructed in a side screenshot.
8. **Blade on ice:** in carry and faceoff, blade heel and toe are both within 1.5 cm of the ice; shaft 35–50° to the ice; puck centre within 5 cm of mid-blade.
9. **Stickhandling:** below 4 m/s the blade oscillates at 2.5–3.5 Hz, ±0.15–0.20 m, changes side of the puck each half-cycle, and rolls ±20–30°.
10. **Wrist shot:** at release the blade is ≤2 cm off the ice and within 10 cm of the puck; chest twist range ≥60°.
11. **Slap shot:** blade apex ≥1.2 m, duration 0.85–1.0 s, back skate lifts ≥10 cm in the follow-through.
12. **Continuity:** no bone rotates more than 8° between consecutive 60 fps frames at any action or state boundary.
13. **Turns:** lean equals `atan(v·ω/g)` within 5°; inside skate leads by 0.15–0.30 m; the outside foot crosses the midline under power.
14. **Backward skating:** when velocity is more than 120° off heading, both runners stay within 1 cm of the ice and carve 0.25–0.35 m laterally.
15. **Proportions:** shoulder-to-pants width ratio 1.28–1.36; head plus helmet is 12.5–14% of total height; a neck is visible.
16. **Kit:** back number 25–30 cm tall, one stripe group and one number per sleeve, hem covering 35–45% of the pants, no see-through at the hem.
17. **Skate close-up:** boot, tongue, white holder and runner are all distinguishable, and the runner is brighter than mid-grey.
18. **Goalie:** skates 0.55–0.70 m apart in stance; gloves ≥0.40 m from the midline; butterfly puts both knees within 3 cm of the ice in ≤0.22 s with pad faces within 15° of vertical and toes 1.0–1.2 m apart.
19. **Officials:** bare hands; bands only on referees' upper arms; arm swing ±0.25–0.35 m; the linesman's puck hand is at 0.9–1.0 m with a 30–40° hip bend before the drop.
20. **Celebration and performance:** at least three distinct poses among the five celebrating skaters; at most 6 draw calls and 9,000 triangles per character; a replay reproduces live bone matrices to within 1e-3.
