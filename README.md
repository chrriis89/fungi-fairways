# Fungi Fairways

A 3D mushroom-forest golf game for iPhone and iPad, built as a web page (no Mac or App Store needed).

**Play:** https://chrriis89.github.io/fungi-fairways/ (once GitHub Pages is on: Settings → Pages → Deploy from branch → `main` / root).
In Safari, Share → **Add to Home Screen** for a full-screen, app-like feel.

## How to play
- **Putter ranges:** 15, 30, 60 or 120 ft (full putt on a flat green). The game picks the smallest range that covers the putt; tap the range button in the club panel to change it. 20 ft with the 30 ft putter is about 2/3 power, more uphill, less downhill.
- **Putting:** drag the aim point on the green (it shows its distance in feet), then tap the lower screen twice like a full shot: speed (full bar = your putter range on a flat green), then accuracy on the white line. The grid's lines turn red where the green is higher than your ball and blue where it is lower; the dots drift downhill. The top-left card shows distance and height to the hole.
- **Swing meter (two taps):** the cursor sweeps across the bar. Tap once to lock power. It swings back toward the white line on the left; tap again on the line for a straight shot. Early tap = hook left, late = slice right, miss it entirely = mis-hit.
- **Camera:** drag up or down in the upper part of the screen to raise or lower the camera for a better look at the hole (near the top of the screen when putting). Resets each shot.
- **Landing marker:** grab it and drag it anywhere up to the club's max (shown as "yd max" in the club panel); the label shows the exact yardage, so 40 yd with an 80 yd club means about half power.
- **Aim** by dragging sideways anywhere in the upper part of the screen, or with the ‹ › arrows (or arrow keys). Swing taps only count in the lower third of the screen, near the meter. A flag marker shows where the pin is, and points to it from the screen edge when it's out of view.
- On the green, distances are shown in feet.
- Aiming detail: The white ring is the landing zone for a 100% shot with the club in hand (on flat ground, before wind and lie). Carry scales with power: 50% goes half as far.
- **Golfer:** swings back on your first tap and through on your second; the ball is struck at impact.
- **Clubs:** picked automatically for the distance; change with ‹ › in the club panel.
- **Lie view (bottom left):** a close-up of how the ball sits and the power you'll get from that lie (e.g. Rough 80–90%). Slopes still affect the shot, but you read them yourself.
- **Spin:** drag the red dot on the ball next to the lie view. Low on the ball = backspin (higher flight; wedges and short irons check or spin back, woods and long irons just take a softer bounce), high = topspin (lower, runs out), left/right = draw/fade. Double-tap to re-centre. Resets each shot.
- **Distance card:** live yardage and height while the ball flies; shows carry once it lands.
- **Wind** is shown top right; the arrow points the way it blows relative to your view.
- **Flyover** zooms out to show the rest of the hole. Two fingers anywhere: drag to glide around the course, pinch to zoom. Tap **Back to ball** to return.
- **Heartbeat:** an approach from 50+ yards that is tracking to finish within 5 ft (or drop) slows down, a heartbeat thumps faster as the ball nears the hole, the screen edges darken and a camera behind the cup watches it come in. Inspired by the old Tiger Woods PGA Tour games.

## Courses
Choose a course in the picker before each round:
- **Mushroom Forest:** two original holes.
- **Pebble Beach (18 holes, par 72):** every hole built from real map outlines (OpenStreetMap) and real elevation data, with the Pacific all around. Unofficial fan recreation; see `assets/CREDITS.md`.
- **Journey at Pechanga (18 holes, par 72):** the Temecula hills course, built the same way from OpenStreetMap and elevation data. Unofficial fan recreation.
- **Tuhaye, Park City (18 holes, par 72):** the Talisker Club mountain course near Hideout, Utah. The map has its tees, fairways and greens but no hole numbers, so the routing was reconstructed from the layout and the real par sequence. Unofficial fan recreation.
- **Heron Lakes Great Blue, Portland (18 holes, par 72):** every hole, lake and bunker from OpenStreetMap (which also carries its scorecard), with real elevation. Played from the back (green) tees. Unofficial fan recreation.


To build another real hole: download OpenStreetMap data for the area and Terrarium elevation tiles, then run `tools/build_osm_hole.py` (usage in the file).

### Mushroom Forest
**Rainbow power-ups:** glowing crystals float over the fairway (a light column marks each one from the tee). Hit one with the ball and your next shot gets a shimmering rainbow green 25% wider in every direction, plus a rainbow trail. If that shot finishes on the big green, it stays until your next stroke.

- **Hole 1** (par 4, ~400 yd dogleg right)
- **Hole 2** (par 3, ~175 yd from an elevated tee, all carry over the crab's pond to a bunkered green)

Before each round, pick a golfer (Thomas, Anna, The Great Moomsi, TeeHubz, Fun Guy the mushroom, or make your own: gender, cap or no hat, skin, hair, shirt, pants and shoes), then a course. The pin moves to a new spot on the green every time you play a hole. The end-of-hole card shows your running total.

### Hole 1 details
- Giant mushrooms: fly over them, or bounce off their stems and caps
- Rough, deep rough, bunkers, a pond guarded by a giant crab who eats your ball (+1 stroke), out-of-bounds stakes (+1 stroke)
- Ball flight with drag, backspin lift, side spin and wind; sloped green with break

## Tech
Photo sky, HDR lighting and grass and sand textures from Poly Haven (CC0); see `assets/CREDITS.md`. The game falls back to a drawn sky if they can't load.
Trees on the real courses are 3D models (EZ-Tree, MIT) shown as baked impostors in the distance, and the picture goes through a small post-processing chain (bloom, sun shafts, filmic grade, FXAA) plus mirror reflections on the water, all borrowed from Fish On!.
Plain HTML + [three.js r128](https://threejs.org) (bundled in `vendor/`, MIT licence). No build step.
Blue daytime sky (custom shader) with a high sun, physically based lighting with image-based light from the sky, ACES tone mapping, 3D grass around the ball, procedural textures (no image assets).
