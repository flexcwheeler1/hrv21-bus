#pragma once
#include <cstdio>
#include <string>
#include "esphome/core/hal.h"
namespace esphome::text_sensor {
struct TextSensor {
  const char *name;
  void publish_state(const std::string &v) { printf("%s\t%.3f\t%s\n", name, fake_us / 1e6, v.c_str()); }
};
}  // namespace esphome::text_sensor
