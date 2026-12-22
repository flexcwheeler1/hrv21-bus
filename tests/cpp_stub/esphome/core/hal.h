#pragma once
#include <cstdint>
#define IRAM_ATTR
namespace esphome {
extern uint64_t fake_us;
inline uint32_t micros() { return (uint32_t) fake_us; }
inline uint32_t millis() { return (uint32_t) (fake_us / 1000); }
namespace gpio {
enum InterruptType { INTERRUPT_ANY_EDGE };
}
struct ISRInternalGPIOPin {
  bool digital_read() { return false; }
};
struct InternalGPIOPin {
  void setup() {}
  bool digital_read() { return false; }
  ISRInternalGPIOPin to_isr() { return {}; }
  template<typename T> void attach_interrupt(void (*)(T *), T *, gpio::InterruptType) {}
};
}  // namespace esphome
