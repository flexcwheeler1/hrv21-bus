#pragma once
// Minimaler Ersatz fuer ESPHome, nur fuer tests/test_cpp_component.py
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <string>
namespace esphome {
class Component {
 public:
  virtual ~Component() = default;
  virtual void setup() {}
  virtual void loop() {}
  virtual void dump_config() {}
  virtual float get_setup_priority() const { return 0; }
};
namespace setup_priority {
static const float HARDWARE = 800.0f;
}
}  // namespace esphome
