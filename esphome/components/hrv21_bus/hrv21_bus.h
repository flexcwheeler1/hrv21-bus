#pragma once

#include "esphome/core/component.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/binary_sensor/binary_sensor.h"

namespace esphome {
namespace hrv21_bus {

// Liest den Bedienteil-Bus der Buderus Logavent HRV21 (D0 = Rahmen/Takt, D1 = Daten).
// Nur lesen. Protokoll siehe docs/protocol.md im Repo.
class Hrv21Bus : public Component {
 public:
  void set_d0_pin(InternalGPIOPin *pin) { this->d0_pin_ = pin; }
  void set_d1_pin(InternalGPIOPin *pin) { this->d1_pin_ = pin; }
  void set_log_frames(bool v) { this->log_frames_ = v; }
  void set_validate_d0(bool v) { this->validate_d0_ = v; }
  void set_frames_rejected_sensor(sensor::Sensor *s) { this->frames_rejected_s_ = s; }
  void set_padding_anomalies_sensor(sensor::Sensor *s) { this->padding_anomalies_s_ = s; }
  void set_stage_sensor(sensor::Sensor *s) { this->stage_ = s; }
  void set_setpoint_sensor(sensor::Sensor *s) { this->setpoint_ = s; }
  void set_exhaust_raw_sensor(sensor::Sensor *s) { this->exhaust_raw_ = s; }
  void set_filter_warning_sensor(binary_sensor::BinarySensor *s) { this->filter_warning_ = s; }

  void setup() override;
  void loop() override;
  void dump_config() override;
  float get_setup_priority() const override { return setup_priority::HARDWARE; }

 protected:
  struct Edge {
    uint32_t t;
    uint8_t pin;    // 0 = D0, 1 = D1
    uint8_t level;  // Pegel nach der Flanke
  };

  static constexpr uint32_t BUF_SIZE = 2048;  // Zweierpotenz
  static constexpr float UNIT_US = 707.5f;    // Basiseinheit U
  static constexpr uint32_t LOW_MIN_US = 5660;  // 8 U: Pause vor Frame-Start
  static constexpr uint32_t FRAME_END_US = 64000;  // 90 U nach Start fertig
  static constexpr uint8_t MAX_D1_EDGES = 160;
  static constexpr uint8_t NBITS = 19;  // 8 Adresse + 9 Daten + 2 Padding
  static constexpr uint8_t MAX_D0_EDGES = 48;
  static constexpr uint8_t D0_RUN_A = 20;  // High-Run, Index ab Frame-Start: 4 U (gerade) / 3 U (ungerade)
  static constexpr uint8_t D0_RUN_B = 36;  // 2 U (gerade) / 3 U (ungerade)

  static void isr_d0_cb_(Hrv21Bus *self);
  static void isr_d1_cb_(Hrv21Bus *self);
  inline void push_(uint8_t pin, bool level) {
    uint32_t h = this->head_;
    Edge &e = this->buf_[h & (BUF_SIZE - 1)];
    e.t = micros();
    e.pin = pin;
    e.level = level ? 1 : 0;
    this->head_ = h + 1;
  }

  void process_(const Edge &e);
  void start_frame_(uint32_t t);
  void finish_frame_();
  void handle_frame_(uint8_t addr, uint16_t data9);
  bool d0_matches_(uint8_t addr);

  InternalGPIOPin *d0_pin_{nullptr};
  InternalGPIOPin *d1_pin_{nullptr};
  ISRInternalGPIOPin isr_d0_pin_;
  ISRInternalGPIOPin isr_d1_pin_;
  bool log_frames_{false};
  bool validate_d0_{true};
  sensor::Sensor *frames_rejected_s_{nullptr};
  sensor::Sensor *padding_anomalies_s_{nullptr};

  sensor::Sensor *stage_{nullptr};
  sensor::Sensor *setpoint_{nullptr};
  sensor::Sensor *exhaust_raw_{nullptr};
  binary_sensor::BinarySensor *filter_warning_{nullptr};

  Edge buf_[BUF_SIZE];
  volatile uint32_t head_{0};
  uint32_t tail_{0};
  uint32_t dropped_{0};

  // Dekoderzustand (nur in loop())
  bool d0_low_{false};
  uint32_t d0_fall_t_{0};
  bool d1_level_{true};
  bool frame_active_{false};
  uint32_t frame_t0_{0};
  bool d1_start_{true};
  uint8_t n_d1_{0};
  uint32_t d1_t_[MAX_D1_EDGES];
  uint8_t d1_lvl_[MAX_D1_EDGES];
  uint8_t n_d0_{0};
  uint32_t d0_t_[MAX_D0_EDGES];  // d0_t_[0] = Frame-Start (steigende Flanke), danach alle D0-Flanken

  uint32_t frames_rejected_{0};
  uint32_t padding_anomalies_{0};
  uint32_t last_diag_ms_{0};
  uint32_t diag_pub_rej_{0xFFFFFFFF};
  uint32_t diag_pub_pad_{0xFFFFFFFF};

  // Werte
  uint32_t frames_{0};
  uint32_t last_frame_ms_{0};
  uint32_t first_frame_ms_{0};
  uint32_t last_bc_ms_{0};
  int8_t filter_state_{-1};  // -1 unbekannt, 0 aus, 1 an
  float last_stage_{-1};
  float last_setpoint_{-1};
  float last_exhaust_{-1};
};

}  // namespace hrv21_bus
}  // namespace esphome
