# Security

Lumi is a networked device with a camera and a microphone, so security reports are taken seriously.

## Reporting

Please **do not open a public issue** for a vulnerability. Use GitHub's private vulnerability reporting
(*Security → Report a vulnerability* on this repository).

## Current model and known limits (prototype)

- Lumi is designed for a **trusted home network**. The control, microphone and speaker ports
  (TCP 8100–8102) and the HTTP endpoints are not authenticated or encrypted yet.
- Firmware updates over Wi-Fi need a token derived from the update password and a fresh nonce. The
  password is compiled into the firmware image, so it only protects against other devices on the LAN.
- Audio and camera frames go to the PC on the local network only; only text is sent to a language model.
- Secrets live in `firmware/config/.env` and environment variables, never in source files.

Hardening the link (authentication, pairing, TLS where the ESP32-S3 allows it) is planned before any kit
ships.
