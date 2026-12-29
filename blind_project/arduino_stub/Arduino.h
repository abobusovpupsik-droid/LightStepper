#ifndef ARDUINO_H
#define ARDUINO_H
#include <stdint.h>
#include <stddef.h>
#include <math.h>
#include <ctype.h>
#include <algorithm>
#ifndef PI
#define PI 3.1415926535897932384626433832795
#endif
#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT 0
#define INPUT_PULLUP 2
#define F(x) x
static const uint8_t A0 = 14;
using std::sqrt;
using std::min;
using std::max;
inline void pinMode(uint8_t, uint8_t) {}
inline void digitalWrite(uint8_t, uint8_t) {}
inline int digitalRead(uint8_t) { return HIGH; }
inline int analogRead(uint8_t) { return 0; }
inline void delayMicroseconds(unsigned int) {}
inline unsigned long millis() { return 0; }
class SerialClass {
public:
  void begin(unsigned long) {}
  int available() { return 0; }
  int read() { return -1; }
  template <typename T> void print(const T&) {}
  template <typename T> void print(const T&, int) {}
  template <typename T> void println(const T&) {}
  template <typename T> void println(const T&, int) {}
  void println() {}
};
static SerialClass Serial;
#endif
