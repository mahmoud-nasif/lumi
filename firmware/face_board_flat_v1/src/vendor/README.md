# Vendor drivers (Waveshare ESP32-S3-Touch-LCD-2.1)

The panel (ST7701), touch (CST820), IMU (QMI8658), I2C and IO-expander (TCA9554) drivers are
Waveshare's code from their demo package. They are **not in this repository** because the package
carries no licence that allows redistribution.

Recreate them (once, after cloning) from the repository root:

```bash
python3 firmware/tools/fetch_waveshare_drivers.py path/to/ESP32-S3-Touch-LCD-2.1-Demo.zip
```

Download the zip from the Waveshare wiki page *ESP32-S3-Touch-LCD-2.1* (Resources → Demo). The script
extracts `Arduino/examples/LVGL_Arduino/*` and applies Lumi's five small edits: no LVGL include, wider
IMU ranges (8 g, 512 °/s), a missing prototype, and the raw touch-point count exposed.
`--check` verifies the result byte for byte.
