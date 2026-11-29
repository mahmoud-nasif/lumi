// UART link to the face board: Serial1 on D6 (TX) / D7 (RX), pins per docs/HARDWARE.md (VERIFY against the Seeed wiki).
// The face board runs firmware/face_board: line commands in, "OK"/"ERR" replies and "EV ..." events out.
#pragma once
#include <Arduino.h>

void uartLinkBegin();  // call from setup()

// args is the text after "uart": "ping <count> [len]", "baud <n>", "face <command>" or "" (status). Prints one reply line to out
// (USB serial or the Wi-Fi control client).
void uartLinkCommand(const String &args, Print &out);

// Send one command line to the face board and wait for its reply ("OK ..." / "ERR ..."). Events that arrive meanwhile are printed.
// Returns false when the link is busy or the board does not answer within timeoutMs; reply then holds the reason.
bool uartLinkSend(const String &cmd, String &reply, uint32_t timeoutMs = 300);

// Call from loop(): prints events from the face board to USB serial as "FACE EV ..." (touch down/up/tap/long) and sends them to the
// Wi-Fi control client as "EV FACE ...".
void uartLinkPoll();

// Raw transfer to the face board (the firmware update, src/faceota.cpp). Holds the link lock from begin to end, so no other command
// or event reader touches Serial1. begin() switches both ends to wantBaud when the face board agrees (else stays at the current
// speed and returns the speed in use through *baudOut); end() puts both ends back to 115200.
bool uartLinkTransferBegin(uint32_t wantBaud, uint32_t *baudOut);
void uartLinkTransferWrite(const uint8_t *data, size_t len);
// One reply line from the face board ("EV ..." lines are skipped). false on timeout.
bool uartLinkTransferReadLine(String &out, uint32_t timeoutMs);
void uartLinkTransferEnd();
