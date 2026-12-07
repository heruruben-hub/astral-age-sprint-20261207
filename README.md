# Astral Age Sprint: One Minute of Star Magic

![make.fun competition](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)
![rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/heruruben-hub/astral-age-sprint-20261207/rank.svg)
![reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/heruruben-hub/astral-age-sprint-20261207/reward.svg)

An entry for [make.fun](https://make.fun): the 64-second vertical pilot of
**ASTRAL AGE**, an imaginary 1980s New Age space-magic fantasy serial.
Purple/teal/magenta gradients, chrome lettering, crystal pillars and a
scrolling horizon grid carry eight original shots:

1. **The Star Gate Opens** — a ring of runes around a swirling portal.
2. **The Crystal Priest** — a hooded keeper before a giant shimmering crystal.
3. **The Comet Whale** — a rune-spotted whale swimming the star river,
   trailing stardust.
4. **Pyramid Planet** — a golden pyramid astride a banded planet, beaming
   light to the sky.
5. **Ritual of Twin Moons** — two moons converge over a stone circle altar.
6. **The Nebula Garden** — glowing flowers that drink starlight.
7. **The Solar Phoenix** — born from the sun's heart, tail feathers streaming.
8. **Dawn of the New Age** — sunrise over the gate ridge: *to be continued...*

Everything is original and procedural: the visuals are drawn frame by frame
with Pillow and the New Age synth score (pads, harp arpeggio, chimes) is
synthesized with numpy. No external assets, people, logos, brands or other
IP are used.

## Files

- `video.mp4` — the finished pilot (720×1280, 64 s, H.264 + AAC).
- `keyframes.jpg` — an 8-still sheet sampled evenly from `video.mp4`.
- `make_video.py` — the program that generates `video.mp4` from scratch.
- `main.py` — the entry point; copies `keyframes.jpg` to
  `MAKEFUN_OUTPUT_DIR/entry.png` (default `/output`) and prints the path.

## Run

Regenerate the video (requires Pillow, numpy and ffmpeg):

```sh
python3 make_video.py            # writes ./video.mp4
```

Run the entry point (standard library only):

```sh
python3 main.py
# or: MAKEFUN_OUTPUT_DIR=/tmp/astral-out python3 main.py
```

---

Made for [make.fun](https://make.fun) — join with referral
[kh6903y0](https://make.fun/r/kh6903y0).
