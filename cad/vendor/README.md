# Vendor 3D models

The CAD scripts place the real electronics from their makers' 3D models, converted to cadgen's
`.xbf` format. Those models belong to their makers and are **not redistributed here**. Download the
STEP files from the sources below, convert each to `.xbf` with cadgen, and save it in this folder
under the file name shown.

| File | Part | Source |
|---|---|---|
| `waveshare_2p1B.xbf` | Waveshare ESP32-S3-Touch-LCD-2.1**B** (round display, face board) | Waveshare wiki, *ESP32-S3-Touch-LCD-2.1*, Resources → 3D drawing |
| `seeed_xiao_s3_sense.xbf` | Seeed XIAO ESP32-S3 Sense | Seeed wiki, *XIAO ESP32S3 Sense*, Resources → 3D model |
| `adafruit_3006.xbf` | Adafruit 3006, MAX98357A I2S amplifier | [adafruit/Adafruit_CAD_Parts](https://github.com/adafruit/Adafruit_CAD_Parts) |
| `adafruit_3968.xbf` | Adafruit 3968, 40 mm 4 Ω 3 W speaker | Adafruit_CAD_Parts |
| `adafruit_4090.xbf` | Adafruit 4090, USB-C breakout | Adafruit_CAD_Parts |
| `adafruit_1463.xbf` | Adafruit 1463, 16-LED ring (only used by older CAD versions) | Adafruit_CAD_Parts |
| `sg90_tower_pro.xbf` | Tower Pro SG90 micro servo | any SG90 STEP that matches the Tower Pro datasheet |

The printable parts do not depend on these files: they only position parts and check the fit.
Without them the model scripts that import a missing vendor file stop with a file-not-found error.
