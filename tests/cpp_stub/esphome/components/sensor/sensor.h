#pragma once
#include <cstdio>
#include "esphome/core/hal.h"
namespace esphome::sensor {
struct Sensor {
  const char *name;
  void publish_state(float v) { printf("%s\t%.3f\t%g\n", name, fake_us / 1e6, v); }
};
}  // namespace esphome::sensor
