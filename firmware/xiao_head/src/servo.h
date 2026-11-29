// Hobby servo (SG90 / GH-S37D, 5 V) on one XIAO pin, 50 Hz PWM from the LEDC peripheral.
// Nothing is driven until the first servoMove(): a freshly flashed board leaves the signal pin idle.
// All calls are safe from any task (loop() ramps, the HTTP task handles /servo).
#pragma once
#include <stdint.h>

#define SERVO_PIN D4            // GPIO5, see docs/HARDWARE.md pin map
#define SERVO_MIN_US 600        // SG90 datasheet: 500..2400 us; stay inside it until the real end stops are known
#define SERVO_MAX_US 2300
#define SERVO_LIMIT_MIN_DEG 30  // software range around the centre: do not hold the horn against a stop
#define SERVO_LIMIT_MAX_DEG 150

void servoMove(float deg);             // target 0..180, clamped to the limits; reaches it at servoSetSpeed()
void servoSetSpeed(float degPerSec);   // 5..360, default 60
void servoOff();                       // stop the pulses: the servo goes limp
void servoUpdate();                    // call from loop(), at least every 20 ms
bool servoActive();
float servoPosition();                 // the commanded (ramped) position in degrees, not a measurement
float servoTarget();
void servoSnapshot(bool *active, float *pos, float *target);  // all three at one instant

class Print;
// Self-test of the signal at the XIAO pin: runs the pulses at 90 degrees, reads the pad back for 120 ms and writes one JSON line with the
// measured pulse width and period and a verdict (stuck low = short to ground, stuck high, wrong pulses, or OK). Proves the XIAO's output and
// the first part of the wire; it cannot see the servo's own power or the servo. Leaves the servo as it was (off stays off).
void servoSelfTest(Print &out);
