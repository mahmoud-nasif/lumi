// No secrets in source files: the Wi-Fi details come from firmware/config/.env (firmware/config/pio_env.py defines them at build time).
// These fallbacks only apply when a build bypasses PlatformIO's extra script; an empty SSID means "USB only".
#pragma once
#ifndef WIFI_SSID
#define WIFI_SSID ""
#endif
#ifndef WIFI_PASSWORD
#define WIFI_PASSWORD ""
#endif
