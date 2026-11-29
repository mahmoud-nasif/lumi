# The face

Lumi's face runs on the Waveshare ESP32-S3-Touch-LCD-2.1B: a round 480 × 480 screen with touch and
an IMU. The XIAO (and through it the PC app) decides *what* Lumi feels; the face board decides *how it
looks and moves*.

Source of truth for exact values: the command list at the top of `firmware/face_board/src/main.cpp`
and the `EMOS` table in `firmware/face_board/src/face.cpp`.

![All faces](images/faces.png)

## 1. The look — "visor"

- A dark navy visor fills the screen with a soft glow in the middle.
- **Ring eyes**: a coloured ring, a dark inside and one round glint upper left. The glint moves a
  little further than the eye when the gaze moves, for a touch of parallax.
- A small crescent mouth in the eye colour; tapered brows where the emotion needs them; blush only on
  happy, love, wink and laugh.
- Everything moves on springs (≈ 26 rad/s, damping 0.5; gaze 36 rad/s with a little overshoot), the
  eyes breathe (1.2 % every 3.8 s) and blink (55 ms down, 20 ms hold, 85 ms up).

| Token | Value |
|---|---|
| Background | radial navy, RGB 8 12 24 at the edge → 20 29 50 in the middle, 2 × 2 dither |
| Eye | ring 54 × 64 half-axes, 19 px ring, centres ±96 px, y 222 |
| Colours | blue (neutral, surprised, cool, dizzy) · aqua (happy, wink) · pink (love) · periwinkle (sad) · red (angry) · lilac (sleepy) · gold (laugh, stars) |
| Blush | RGB 255 120 168, Gaussian radius 28 px, strength 0.30–0.36 |

## 2. Faces and what triggers them

| Face | Touch | IMU / timers | Life effect |
|---|---|---|---|
| neutral | default | calms down after any reaction | breathing, wandering gaze, blinks |
| happy | tap | touched while lonely | sparkles twinkle |
| love | hold still 0.8 s, slow stroke, swipe left/right | | heartbeat pulse |
| surprised | 4–6 taps within 5 s, waking it | | eyes pop with overshoot |
| sad | | 2 min without touch or command (*first value*) | a tear rolls down |
| angry | 7+ taps within 5 s | | the face trembles |
| sleepy | swipe down | 5 min without touch or command (*first value*) | snoring mouth, zzz in sync |
| dizzy | | shaking (4+ fast jolts in ≈ 1 s) or spinning | spiral eyes, the head sways |
| wink | double tap | | sparkle |
| cool | swipe up | | sunglasses |
| laugh | scratching (4 fast reversals within 1 s) | | the whole face shakes |
| thinking | | while the PC prepares an answer | hand on chin, gaze up |

<img src="images/thinking.gif" alt="The thinking face: eyes scanning, finger tapping the chin" width="240" align="right">

While Lumi speaks, the XIAO sends `MOUTH n` from the loudness of the sound it is playing; the mouth
opens with the voice and the whole face bobs and sways with it. The PC app picks one emotion per
sentence from a tag the language model writes before it (`[happy] Nice to see you!`).

The touch controller reports one finger only, so "tickling" is detected from fast reversals of a
single finger, and slow movement counts as petting.

## 3. Protocol

Lines end with `\n`; every command gets one reply starting with `OK` or `ERR`. 115200 baud at power-up;
`#BAUD n` switches (tested up to 921600).

| Command | Effect |
|---|---|
| `E <name>` | show a face: `neutral happy love surprised sad angry sleepy dizzy wink cool laugh` |
| `G x y` | gaze, −100…100, held 5 s |
| `THINK 0\|1 [ms]` | thinking look (hand on chin, eyes scanning); ends by itself |
| `LISTEN 0\|1 [ms]` | listening ring pulsing at the rim; goes out by itself |
| `MOUTH 0..100\|-1` | mouth opening (−1 = back to the face's own mouth) |
| `BLINK`, `TALK 0\|1`, `AUTO 0\|1`, `BL 0..100` | blink, chatter, idle behaviour, backlight |
| `TOUCH <gesture>` | play a touch reaction without a finger (for tests) |
| `IMU` | accelerometer, gyro, dizziness meter |
| `IDLE <sad_s> <sleep_s>` | lonely and sleepy timers |
| `DEMO` | a 33 s tour of all faces |
| `STAT`, `VER`, `PING` | frame rate and render time, version, liveness |
| `OTA BEGIN <bytes> <md5>` … | firmware update over the UART (sent by the XIAO) |

**Events** from the face board: `READY DOWN UP TAP DOUBLE MAD LONG PET STROKE SWIPE TICKLE TICKLE_END
LONELY CHEER SLEEP WAKE SHAKE DIZZY_END`. They reach the PC as `EV FACE <event>`.

Try it without the PC app: `http://<robot>/face?c=E%20happy`.

## 4. How the look is built

```mermaid
flowchart LR
    A["pc/face_visor_style.py<br/>the look: colours, shapes"] --> B["pc/make_face_assets.py<br/>bakes 35+ sprites"]
    B --> C["firmware/face_board/assets/lumi.bin<br/>RGB565 + alpha, ≈ 1.2 MB"]
    B --> D["firmware/face_board/src/lumi_assets.h<br/>sprite + glint tables"]
    C --> E["face.cpp<br/>composites per frame in internal-RAM bands,<br/>flips on vsync"]
    D --> E
```

1. `pc/face_visor_style.py` is the single source of the look and renders the preview PNGs.
2. `pc/make_face_assets.py` renders every element with the preview's own functions at its real
   position and bakes it into premultiplied RGB565 sprites with an alpha plane.
3. The firmware embeds the blob, copies it to PSRAM at boot and composites sprites per frame: background
   (from a look-up table), blush, mouth, eyes plus glint, brows, props. Mouths and blush are drawn per
   pixel with the preview's formulas.
4. **Check without hardware:** `pc/host_face/` compiles the real `face.cpp` and the real sprite blob on
   the PC and renders every face to an image (commands in the header of `host_render.cpp`).

To change the look: edit `pc/face_visor_style.py`, run `pc/make_face_assets.py`, build and flash
`firmware/face_board`.

## 5. Firmware variants

| Path | What |
|---|---|
| `firmware/face_board/` | the face (visor look), UART protocol, touch, IMU, timers, update over UART |
| `firmware/face_board_glass_v1/` | an earlier "glass" look, builds on its own |
| `firmware/face_board_flat_v1/` | the first flat-dots face |
| `firmware/face_board_echo/` | UART echo used to qualify the board link |

The display/touch/IMU drivers in `src/vendor/` are Waveshare's and are rebuilt from their demo package:
see `firmware/face_board/src/vendor/README.md`.

## 6. Performance

19.5–20.3 fps on the board with the visor look (render ≈ 36 ms: background 4–5 ms, PSRAM copy
11–20 ms). The app image uses about 1.5 MB of the 6.5 MB slot. Ideas if it ever feels laggy:
interleave colour and alpha in one word, skip empty sprite rows, copy only the changed region.

## 7. Acceptance tests

| Given | When | Then |
|---|---|---|
| neutral face | the screen is tapped 7 times within 5 s | angry shows within 300 ms and the XIAO receives `EV MAD` |
| neutral face | one finger moves slowly across the screen | love shows, not laugh |
| neutral face | one finger scratches, 4 reversals within 1 s | laugh shows and `EV TICKLE SCRATCH` is sent |
| neutral face | the board is shaken, 4+ jolts in about a second | dizzy shows, `EV SHAKE` is sent, it ends within 6 s after the shaking stops |
| no touch for the sad timer | the timer runs out | sad shows and `EV LONELY` is sent; a touch then shows happy and sends `EV CHEER` |
| an utterance has ended | the reply is being prepared | the thinking face shows within 300 ms and stays until the first sentence plays |
| a sentence is playing | the voice gets louder and quieter | the mouth follows the loudness and returns to rest within 500 ms of the end |
