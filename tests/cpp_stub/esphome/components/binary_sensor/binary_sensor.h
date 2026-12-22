#pragma once
#include <cstdio>
#include "esphome/core/hal.h"
namespace esphome::binary_sensor {
struct BinarySensor {
  const char *name;
  void publish_state(bool v) { printf("%s\t%.3f\t%d\n", name, fake_us / 1e6, v); }
};
}  // namespace esphome::binary_sensor
