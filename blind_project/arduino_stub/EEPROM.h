#ifndef EEPROM_H
#define EEPROM_H
class EEPROMClass {
public:
  template <typename T> void put(int, const T&) {}
  template <typename T> void get(int, T&) {}
};
static EEPROMClass EEPROM;
#endif
