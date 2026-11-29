# Bill of materials

Parts for one Lumi prototype (CAD v6). Prices are left out on purpose: they vary a lot by shop and
week. Buy the exact part numbers where given — the CAD is built on their 3D models.

## Electronics

| Part | Qty | Note |
|---|---|---|
| Seeed **XIAO ESP32-S3 Sense** | 1 | main board: camera (OV3660), PDM mic, Wi-Fi. A pair of small heat sinks helps (it runs 62–70 °C) |
| Waveshare **ESP32-S3-Touch-LCD-2.1B** | 1 | the face: round 480 × 480 display with curved glass, touch, IMU. The **B** (curved) variant |
| Adafruit **3006** MAX98357A I2S amplifier | 1 | another breakout works if its size fits the tray |
| Adafruit **3968** speaker, Ø40 mm, 4 Ω, 3 W | 1 | sits in the head's rear cap, 25 mm deep |
| Tower Pro **SG90** micro servo (or equal) | 1 | pan; the head adapter takes the double-arm horn |
| Adafruit **4090** USB-C breakout | 1 | the single power socket |
| USB-C charger, 5 V 3 A, and cable | 1 | check the label: 3 A or more |
| Schottky diode **1N5819** | 2 | in each board's 5 V feed |
| Electrolytic capacitor 1000 µF, ≥ 10 V | 1 | across the servo's power leads |
| SH1.0 4-wire cable | 1 | XIAO ↔ face board UART (often in the Waveshare box) |
| Optional: OV5640 autofocus camera for the XIAO Sense | 1 | a sharper image; the stock camera is enough |

## Wiring

| Part | Qty | Note |
|---|---|---|
| Male pin headers: 6 × (1 × 2), 2 × (1 × 6) | — | printed wiring board v3 |
| Female–female Dupont jumpers | ≈ 15 | four of them cut to 3 cm for the two diode plugs |
| Bare wire, 22 AWG hook-up wire, heat shrink | — | |
| 5-way lever connectors (Wago 221 type) | 2 | only for the open bench setup, instead of the wiring board |

## Fasteners (v6)

All structural screws are **M2** machine screws (pan, button or socket head up to Ø4.4); they cut their
own thread in Ø1.7 printed pilots. An M2 assortment with 6–12 mm lengths covers everything.

| Screw | Qty | Where |
|---|---|---|
| M2 × 6 | 4 | ears (2), USB-C breakout (2) |
| M2 × 8 | 17 | camera pod and strap, head to adapter, display plate, cap, arms, tail, feet |
| M2 × 10 | 12 | frame legs, bearing tower, display plate to the display's standoffs |
| M2 × 12 | 4 | body shell to tray |
| M3 × 8 | 2 | wiring board lid |
| SG90's own screws | 3 | servo tabs, horn |
| Cable ties 2.5 mm, 3 mm foam tape | — | amp and wiring on the tray, speaker and mic seals |

## Printing

Bambu A1-class printer (the largest part fits a 256 mm bed), 0.4 mm nozzle, 0.2 mm layers, **no
supports, no brim**. One colour per part:

| Material | Colour | Parts |
|---|---|---|
| PETG | any | camera pod and strap (next to the hot XIAO) |
| PLA or PETG | grey | base tray, servo frame, bearing tower, head adapter, display plate, speaker cup, body shell, head front, rear cap |
| PLA | white | ears, arms, feet, tail |
| PLA | pink | ear inlays, cheeks, collar with bow |
| PLA | dark grey / black | lens bezel, chest buttons |

Print the **screw test coupon** first: it checks the pilot diameter in your filament.
