// Lumi link v1: everything the PC app needs over Wi-Fi, because the XIAO's USB link drops out.
// The XIAO is the server. One client per port: a new connection replaces (closes) the old one.
//
// Control, TCP 8100, text lines ending "\n":
//   On connect the XIAO sends "EV HELLO lumi-link 1".
//   PC -> XIAO: the USB serial commands (list at the top of main.cpp). "snap" and "rec" answer "ERR usb only".
//   Every command gets exactly one reply line, in the order the commands arrived; a reply never starts with "EV ".
//   Empty lines are ignored (no reply). Lines longer than LINK_LINE_MAX answer "ERR line too long".
//   Extra commands (also on USB): ver -> "OK lumi-head link 1"; vol <0..100> -> "OK vol <n>" (speech volume, default 40);
//   spk -> {"playing":..,"buffered_ms":..,"underruns":..,"volume":..,"client":..,"amp_on":..}; spk stop -> "OK" (flush now, barge-in).
//   Unsolicited lines, always starting "EV ":
//     EV FACE <event>   every face-board event without its own "EV " (face "EV TAP 240 200 1" -> "EV FACE TAP 240 200 1")
//     EV SPK START      playback started (speech from 8102, or a test tone)
//     EV SPK END        playback finished (ring empty for 150 ms); after "spk stop" (sound off at once) it comes when the
//                       discard below is over, so after EV SPK END new audio on 8102 is played again
//   A slow or dead client never blocks the XIAO: events it cannot take at once are dropped.
//
// Microphone, TCP 8101: from connect on, raw PCM s16le mono 16 kHz, no header, sent in pieces of at most 32 ms.
//   A slow client loses whole 32 ms chunks (counted as mic_chunks_dropped in /status). While a client is connected,
//   the USB commands "rec" and "level" answer "ERR mic busy" (one reader on the I2S port at a time).
//
// Speaker, TCP 8102: the PC writes raw PCM s16le mono 16 kHz. A 1 s ring buffer is read from the socket only when it
//   has room, so TCP flow control paces the PC. Playback starts at 60 ms buffered (or when the client closes, or 50 ms
//   after the last data); the end is declared after 150 ms with an empty ring. "spk stop" also throws away what is still
//   arriving on the socket until it has been quiet for 100 ms (at most 1 s), so the PC should stop writing first.
//   While playing, the face mouth follows the loudness ("MOUTH <n>"), and is released ("MOUTH -1") at the end.
#pragma once
#include <Arduino.h>
#include <stddef.h>
#include <stdint.h>

#define LINK_PORT_CONTROL 8100
#define LINK_PORT_MIC 8101
#define LINK_PORT_SPK 8102
#define LINK_VERSION 1
#define LINK_LINE_MAX 160  // longest command line accepted on the control port

// Runs one control-port command line. out collects the reply; preHandled is true for "spk stop", whose action the link
// task has already taken so that barge-in does not wait for loop().
typedef void (*LinkCommandHandler)(const String &line, Print &out, bool preHandled);

// Call once Wi-Fi is up: opens the three listening sockets and starts the control task. Safe to call again.
bool linkBegin(LinkCommandHandler handler);
// Call from loop(): runs queued control-port commands and sends their replies.
void linkPoll();
// Send one unsolicited line (text must start with "EV ", no line end) to the control client. Never blocks for long;
// false if there is no client or the line was dropped. Safe from any task.
bool linkSendEvent(const char *text);

// Pause everything on the link ports (OTA update): clients are closed and no new ones accepted until resumed.
void linkPause(bool pause);
bool linkPaused();

bool linkControlConnected();
uint32_t linkEventsDropped();
int linkListenSocket(uint16_t port);  // -1 before linkBegin()

// Socket helpers for the mic and speaker tasks.
// If a new connection waits on listenFd, close clientFd first (frees its socket), accept the new one into clientFd
// and return true. Non-blocking.
bool linkAcceptReplacing(int listenFd, int &clientFd);
void linkCloseSocket(int &fd);
