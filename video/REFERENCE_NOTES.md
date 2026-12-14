# Reference notes (v3 film)

Frames were pulled with ffmpeg (1 per 2 s, plus 4 per s for the chosen one). Nothing was played aloud.

## What was looked at

| File | Length, size | What it is | Use as reference? |
|---|---|---|---|
| D:\Users\user\Downloads\final.mp4 | 92.9 s, 1920x1080, 30 fps | Raw screen capture of a game-engine XR editor and simulator | No: a capture, not a reel |
| D:\Users\user\Downloads\kernel-code-landing.mp4 | 7.0 s, 1920x1382, 30 fps | Landing-page scroll with a 3D voxel mark, then a particle globe | Partly: type and layout are good, but its look depends on particles (banned) |
| **D:\Users\user\Downloads\wealthcore_investment.mp4** | **6.9 s, 1920x1404, 40 fps** | **Product landing reel: hero, then the real dashboard floats forward, one caption line, back to hero** | **Yes: the polished product reel. Match its grade.** |
| C:\Users\user\Downloads\Mobile Devices\...reference reel.mp4 | 11.9 s, 1080x1920, 60 fps | Phone film of a monitor playing a vendor keynote clip, with a social caption | No: shows another company's brand; filmed off a screen |
| C:\Users\user\Downloads\onq-film-v5-day-in-life.mp4 | 165 s, 1920x1080 | Our own earlier film: generated people plus a HUD | No: no live product UI |

The film never names or shows the reference's brand.

## The chosen reference, in numbers

- **Cuts:** 0 hard cuts in 6.9 s (ffmpeg `scdet`, threshold 8). It is one camera move: a hero hold, then the product, then the hero again.
- **Rhythm:** a new state every 0.75 to 1.75 s. Hero hold 0 to 1.75 s. The hero dims to about 40% while glass cards slide forward, 1.75 to 2.5 s. The cards join into the full dashboard, 2.5 to 3.25 s. The dashboard holds, 3.25 to 5.0 s, while one caption line reveals left to right (about 3.7 to 4.5 s, 7 words in 0.8 s). It reverses to the hero, 5.0 to 5.75 s.
- **Easing:** smooth in-out on every move, about 0.5 to 0.75 s (close to `power2.inOut`). No overshoot, no bounce, no blur trails.
- **Type:** the headline is a light grotesk (weight about 300 to 400). Each line is about 5.2% of frame height (73 px at 1404). Leading is about 1.05. Three centred lines. The caption line is weight 300, about 3.6% of frame height, light grey on the gradient. UI labels are about 1.2% of frame height, uppercase and tracked.
- **Product UI framing:** the real dashboard is one floating dark panel, about 75% of frame width. Its centre sits at about 55% of frame height. Corner radius is about 2.5% of panel width, with a soft shadow. The ground is a single soft monochrome light sweep with fine grain. There is no device frame and no 3D tilt. A large, slow cursor shows where to look. There are no click flashes.
- **Numbers:** they sit in the UI as is (60% / 40%, $18,420,500). Numerals are about 3% of frame height. They do not count up. The camera frames them, they do not animate.
- **Colour:** grayscale with one light source and no accent colour.
- **Sound:** the AAC track measures -70 LUFS with a -inf peak (digital silence). There is no sound design to copy. The v3 sound map follows the owner's rules instead (`SCRIPT_V3.md`).

## How v3 matches it

- Long, calm camera moves over real recordings (0.6 to 0.9 s, `power2.inOut`). A hard cut only between stories. No whip, blur or zoom-through.
- Product shots float as one panel, about 75% of frame width, radius 24 px, soft shadow, on our dark ground with one soft light sweep (CSS on the ground only, never on footage).
- Type: Geist 300/400 for lines (about 56 to 64 px, 1.05 leading), Geist 700 only for the one key word in a beat. JetBrains Mono for numbers. One caption line at a time.
- Numbers land by framing and a slow push-in, plus one quiet low hit. No counters, except the single 74,541 roll in story 1.
- One accent (#3B82F6). Red only on a real HALT or an outdated fact.
