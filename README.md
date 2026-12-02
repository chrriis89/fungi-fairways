# Fungi Fairways

A 3D mushroom-forest golf game for iPhone and iPad, built as a web page (no Mac or App Store needed).

**Play:** https://chrriis89.github.io/fungi-fairways/ (once GitHub Pages is on: Settings → Pages → Deploy from branch → `main` / root).
In Safari, Share → **Add to Home Screen** for a full-screen, app-like feel.

## How to play
- **Putting:** drag down for power and sideways to aim (pull right to aim left), then let go. No roll preview: read the break from the grid on the green, where dots drift downhill (faster = steeper). Tap **Move grid** to drag the grid anywhere.
- **Swing meter (two taps):** the cursor sweeps across the bar. Tap once to lock power. It swings back toward the white line on the left; tap again on the line for a straight shot. Early tap = hook left, late = slice right, miss it entirely = mis-hit.
- **Aim** with the ‹ › arrows on the sides of the screen (or arrow keys). The white ring is the landing zone for a 100% shot with the club in hand (on flat ground, before wind and lie). Carry scales with power: 50% goes half as far.
- **Golfer:** swings back on your first tap and through on your second; the ball is struck at impact.
- **Clubs:** picked automatically for the distance; change with ‹ › in the club panel.
- **Lie view (bottom left):** a close-up of how the ball sits, the power you'll get from that lie (e.g. Rough 80–90%), and the slope (uphill/downhill, ball above or below your feet). Adjust your club, power and aim to compensate.
- **Wind** is shown top right; the arrow points the way it blows relative to your view.
- **Flyover** zooms out to show the rest of the hole.

## Prototype: Hole 1 (par 4, ~400 yd dogleg right)
- Giant mushrooms: fly over them, or bounce off their stems and caps
- Rough, deep rough, bunkers, a pond (+1 stroke), out-of-bounds stakes (+1 stroke)
- Ball flight with drag, backspin lift, side spin and wind; sloped green with break

## Tech
Plain HTML + [three.js r128](https://threejs.org) (bundled in `vendor/`, MIT licence). No build step.
Moody purple dusk sky (custom shader) with sunset-lit clouds, physically based lighting with image-based light from the sky, ACES tone mapping, 3D grass around the ball, procedural textures (no image assets).
