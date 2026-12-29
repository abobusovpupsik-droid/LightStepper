/*
 * Automatic blind for Arduino Nano + 28BYJ-48 + ULN2003 + LDR.
 *
 * Simple compile-ready logic using only Arduino core libraries.
 * Hardware calibration is required for the actual LDR, motor direction and travel.
 *
 * Wiring:
 *   D8..D11  -> ULN2003 IN1..IN4
 *   A0       -> LDR divider midpoint
 *   LDR: 5V -> LDR -> A0 -> 10k -> GND (A0 high = bright)
 *   D2/D3    -> optional limit switches to GND (INPUT_PULLUP)
 *   Motor common/red and ULN2003 COM/+ -> regulated +5V motor supply
 *   Nano GND, ULN2003 GND and motor supply GND -> common GND
 *
 * Full-step mode: two phases on, 2048 steps per output revolution.
 * USB bench power: the laptop USB 5V rail may supply Nano + driver + motor only
 * if the port and cable can provide the measured load without excessive sag.
 * Do not power the motor through Nano VIN or its small onboard regulator.
 * For a permanent installation use a regulated 5V supply rated at least 1 A.
 *
 * Fabric model: 150 mm vertical travel plus one complete remaining layer.
 * The small adapter pilot is accepted as a real, tight fit; its diameter is
 * intentionally not assumed here. Beam outside diameter is 17 mm.
 */

#include <Arduino.h>
#include <EEPROM.h>
#include <ctype.h>

// ---------------- Pin map ----------------
const uint8_t MOTOR_PINS[4] = {8, 9, 10, 11};
const uint8_t LDR_PIN = A0;
const uint8_t LIMIT_UP_PIN = 2;    // optional, to GND when raised
const uint8_t LIMIT_DOWN_PIN = 3;  // optional, to GND when lowered

// ---------------- Mechanical calibration ----------------
// Full-step mode. If you use an 8-step half-step sequence, use 4096 instead
// and replace the sequence below with the appropriate half-step table.
const long STEPS_PER_REVOLUTION = 2048;
const float BEAM_RADIUS_MM = 8.5;             // outside Ø17 mm beam
const float FABRIC_THICKNESS_MM = 0.30;       // example: change to your fabric
const float DROP_TRAVEL_MM = 150.0;           // vertical travel
const float REMAINING_LAYERS = 1.0;           // one full layer stays on beam
const float ATTACHMENT_ALLOWANCE_MM = 10.0;   // sewing/attachment allowance
const float CUT_MARGIN_MM = 5.0;              // additional cutting margin

// These are starting values only. Calibrate them with the serial commands D/B.
// With the divider orientation above: low raw = dark, high raw = bright.
uint16_t darkThreshold = 100;
uint16_t brightThreshold = 400;

const bool REVERSE_MOTOR = false;  // set true if the first manual move is reversed

// Keep the last coil state energized to hold position. This uses holding current.
// Disable only if your mechanism is self-locking and cannot back-drive.
const bool HOLD_COILS_WHEN_IDLE = true;

// ---------------- EEPROM calibration ----------------
const uint32_t CAL_MAGIC = 0x424C4944UL; // "BLID"
struct Calibration {
  uint32_t magic;
  uint16_t dark;
  uint16_t bright;
};
Calibration cal;

long positionSteps = 0;       // 0 = raised/wound, travelSteps = fully lowered
long travelSteps = 5500;      // recalculated in setup()
int stepIndex = 0;
bool curtainClosed = false;
unsigned long lastLightSample = 0;
unsigned long manualHoldUntil = 0;

// Full-step sequence: two phases are on in every state.
const uint8_t FULL_STEP[4][4] = {
  {1, 1, 0, 0},
  {0, 1, 1, 0},
  {0, 0, 1, 1},
  {1, 0, 0, 1}
};

float woundLengthForTurns(float turns) {
  // Archimedean spiral, no gaps: r(turns)=r0+turns*thickness.
  // L = pi/thickness * (r^2-r0^2).
  if (FABRIC_THICKNESS_MM <= 0.0) return 0.0;
  float r = BEAM_RADIUS_MM + turns * FABRIC_THICKNESS_MM;
  return PI / FABRIC_THICKNESS_MM *
         (r * r - BEAM_RADIUS_MM * BEAM_RADIUS_MM);
}

float activeFabricLengthMM() {
  // At full drop the hanging part is DROP_TRAVEL_MM and one layer remains.
  return DROP_TRAVEL_MM + woundLengthForTurns(REMAINING_LAYERS);
}

float cutFabricLengthMM() {
  return activeFabricLengthMM() + ATTACHMENT_ALLOWANCE_MM + CUT_MARGIN_MM;
}

long calculateTravelSteps() {
  if (FABRIC_THICKNESS_MM <= 0.0) return 5500;
  float rInitial = sqrt(BEAM_RADIUS_MM * BEAM_RADIUS_MM +
                        activeFabricLengthMM() * FABRIC_THICKNESS_MM / PI);
  float initialTurns = (rInitial - BEAM_RADIUS_MM) / FABRIC_THICKNESS_MM;
  // Only the change in turns moves the curtain; the last layer stays wound.
  float movedTurns = initialTurns - REMAINING_LAYERS;
  return (long)(movedTurns * STEPS_PER_REVOLUTION + 0.5);
}

void saveCalibration() {
  cal.magic = CAL_MAGIC;
  cal.dark = darkThreshold;
  cal.bright = brightThreshold;
  EEPROM.put(0, cal);
}

void loadCalibration() {
  EEPROM.get(0, cal);
  if (cal.magic != CAL_MAGIC || cal.dark >= cal.bright ||
      cal.dark > 1023 || cal.bright > 1023) {
    darkThreshold = 100;
    brightThreshold = 400;
    saveCalibration();
  } else {
    darkThreshold = cal.dark;
    brightThreshold = cal.bright;
  }
}

void writeCoils(const uint8_t state[4]) {
  for (uint8_t i = 0; i < 4; i++) {
    digitalWrite(MOTOR_PINS[i], state[i] ? HIGH : LOW);
  }
}

void allCoilsOff() {
  for (uint8_t i = 0; i < 4; i++) digitalWrite(MOTOR_PINS[i], LOW);
}

void applyStep(int direction) {
  int d = REVERSE_MOTOR ? -direction : direction;
  stepIndex = (stepIndex + d + 4) % 4;
  writeCoils(FULL_STEP[stepIndex]);
}

bool upLimitTriggered() {
  return digitalRead(LIMIT_UP_PIN) == LOW;
}

bool downLimitTriggered() {
  return digitalRead(LIMIT_DOWN_PIN) == LOW;
}

// Move to an absolute position. Blocking is intentional for this simple sketch:
// the LDR is sampled between moves, not in the middle of a step pulse train.
void moveTo(long target) {
  if (target < 0) target = 0;
  if (target > travelSteps) target = travelSteps;

  int direction = (target > positionSteps) ? 1 : -1;
  long remaining = (target > positionSteps) ? target - positionSteps
                                             : positionSteps - target;

  for (long i = 0; i < remaining; i++) {
    // Optional end stops. Unconnected inputs stay HIGH because of INPUT_PULLUP.
    if (direction > 0 && downLimitTriggered()) {
      positionSteps = travelSteps;
      break;
    }
    if (direction < 0 && upLimitTriggered()) {
      positionSteps = 0;
      break;
    }

    // Gentle ramp at the beginning and end of the move.
    long left = remaining - i;
    int ramp = 32;
    if (i + 1 < ramp) ramp = (int)(i + 1);
    if (left < ramp) ramp = (int)left;
    int delayUs = 1200 + (32 - ramp) * 40;

    applyStep(direction);
    delayMicroseconds((unsigned int)delayUs);
    positionSteps += direction;
  }

  curtainClosed = (positionSteps > travelSteps / 2);
  if (!HOLD_COILS_WHEN_IDLE) allCoilsOff();
}

void openCurtain() {
  moveTo(0);
}

void closeCurtain() {
  moveTo(travelSteps);
}

// Home using the upper limit switch. If no switch is connected, this performs
// one calibrated full travel and then assumes the raised position.
void homeCurtain() {
  // moveTo() checks the upper limit on every step. If no switch is connected,
  // this performs one calibrated full travel and then assumes raised position.
  positionSteps = travelSteps;
  moveTo(0);
  positionSteps = 0;
  curtainClosed = false;
}

void printStatus() {
  Serial.print(F("position=")); Serial.print(positionSteps);
  Serial.print(F(" travel=")); Serial.print(travelSteps);
  Serial.print(F(" raw=")); Serial.print(analogRead(LDR_PIN));
  Serial.print(F(" dark<=")); Serial.print(darkThreshold);
  Serial.print(F(" bright>=")); Serial.print(brightThreshold);
  Serial.println();
}

void printFabricCalculation() {
  Serial.print(F("active_mm=")); Serial.print(activeFabricLengthMM(), 3);
  Serial.print(F(" cut_mm=")); Serial.print(cutFabricLengthMM(), 3);
  Serial.print(F(" travel_steps=")); Serial.println(travelSteps);
}

void handleSerial() {
  if (!Serial.available()) return;
  char command = (char)Serial.read();
  if (command == '\n' || command == '\r' || command == ' ') return;
  command = toupper(command);

  if (command == 'P') {
    printStatus();
  } else if (command == 'D') {
    // Cover the sensor or make it dark, then send D.
    darkThreshold = analogRead(LDR_PIN);
    if (darkThreshold >= brightThreshold) brightThreshold = min(1023, darkThreshold + 50);
    saveCalibration();
    Serial.println(F("Dark threshold saved"));
  } else if (command == 'B') {
    // Shine light on the sensor, then send B.
    brightThreshold = analogRead(LDR_PIN);
    if (brightThreshold <= darkThreshold) darkThreshold = max(0, brightThreshold - 50);
    saveCalibration();
    Serial.println(F("Bright threshold saved"));
  } else if (command == 'U') {
    manualHoldUntil = millis() + 10000;
    openCurtain();
  } else if (command == 'C') {
    manualHoldUntil = millis() + 10000;
    closeCurtain();
  } else if (command == 'H') {
    manualHoldUntil = millis() + 10000;
    homeCurtain();
  } else if (command == 'L') {
    printFabricCalculation();
  } else if (command == 'O') {
    allCoilsOff();
    Serial.println(F("Coils off; mechanism must be self-locking"));
  }
}

void setup() {
  Serial.begin(9600);
  for (uint8_t i = 0; i < 4; i++) {
    pinMode(MOTOR_PINS[i], OUTPUT);
    digitalWrite(MOTOR_PINS[i], LOW);
  }
  pinMode(LDR_PIN, INPUT);
  pinMode(LIMIT_UP_PIN, INPUT_PULLUP);
  pinMode(LIMIT_DOWN_PIN, INPUT_PULLUP);

  travelSteps = calculateTravelSteps();
  loadCalibration();
  // If a limit switch is already active, use it to establish the initial state.
  positionSteps = downLimitTriggered() ? travelSteps : 0;
  curtainClosed = (positionSteps > travelSteps / 2);
  if (HOLD_COILS_WHEN_IDLE) writeCoils(FULL_STEP[0]); // holding state
  else allCoilsOff();
  Serial.println(F("Automatic blind ready"));
  printStatus();
  Serial.println(F("Commands: D=dark cal, B=bright cal, U=up, C=close, H=home, P=status, L=length, O=coils off"));
}

void loop() {
  handleSerial();

  unsigned long now = millis();
  if (now - lastLightSample < 250) return;
  lastLightSample = now;

  // Do not fight a manual command for 10 seconds.
  if ((long)(now - manualHoldUntil) < 0) return;

  int raw = analogRead(LDR_PIN);
  // Hysteresis: between darkThreshold and brightThreshold nothing changes.
  if (raw < darkThreshold && curtainClosed) {
    openCurtain();
  } else if (raw > brightThreshold && !curtainClosed) {
    closeCurtain();
  }
}
