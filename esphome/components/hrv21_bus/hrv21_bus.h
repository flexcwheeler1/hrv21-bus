#pragma once

#include <vector>
#include "esphome/core/component.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/binary_sensor/binary_sensor.h"
#include "esphome/components/text_sensor/text_sensor.h"

namespace esphome {
namespace hrv21_bus {

// Liest den Bedienteil-Bus der Buderus Logavent HRV21 (D0 = Rahmen/Takt, D1 = Daten).
// Nur lesen. Protokoll siehe docs/protocol.md im Repo.
class Hrv21Bus : public Component {
 public:
  void set_d0_pin(InternalGPIOPin *pin) { this->d0_pin_ = pin; }
  void set_d1_pin(InternalGPIOPin *pin) { this->d1_pin_ = pin; }
  void add_raw_sensor(uint8_t addr, sensor::Sensor *s) { this->raw_.push_back({addr, s, -1.0f}); }
  void set_exhaust_rpm_sensor(sensor::Sensor *s) { this->add_pair_(0xB4, 0xB6, s, 30000, 5000); }   // hi, lo
  void set_supply_rpm_sensor(sensor::Sensor *s) { this->add_pair_(0xB0, 0xB2, s, 30000, 5000); }
  void set_airflow_raw_sensor(sensor::Sensor *s) { this->add_pair_(0xA0, 0xA2, s, 0, 3000); }  // eingesparte Heizleistung (W)
  void set_outdoor_temp_sensor(sensor::Sensor *s) { this->outdoor_temp_ = s; }                // 0xA6 Aussenluft (Frischluft)
  void set_supply_temp_sensor(sensor::Sensor *s) { this->set_outdoor_temp_sensor(s); }         // alter Name fuer 0xA6
  void set_supply_air_temp_sensor(sensor::Sensor *s) { this->supply_air_temp_ = s; }          // 0xAA, Kandidat Zuluft
  // Bezugsdrehzahlen aus dem Filterabgleich P14 (je Stufe gespeichert), siehe docs/protocol.md
  void set_supply_rpm_reference_sensor(sensor::Sensor *s) { this->add_pair_(0xA9, 0xAB, s, 0, 5000); }
  void set_exhaust_rpm_reference_sensor(sensor::Sensor *s) { this->add_pair_(0xAD, 0xAF, s, 0, 5000); }
  void set_exhaust_temp_sensor(sensor::Sensor *s) { this->exhaust_temp_ = s; }                // 0xAC, Kandidat
  void set_log_frames(bool v) { this->log_frames_ = v; }
  void set_validate_d0(bool v) { this->validate_d0_ = v; }
  void set_bus_timeout_ms(uint32_t v) { this->bus_timeout_ms_ = v; }
  void set_diagnostics_sensor(text_sensor::TextSensor *s) { this->diagnostics_ = s; }
  void set_bus_active_sensor(binary_sensor::BinarySensor *s) { this->bus_active_ = s; }
  void set_frames_rejected_sensor(sensor::Sensor *s) { this->frames_rejected_s_ = s; }
  void set_padding_anomalies_sensor(sensor::Sensor *s) { this->padding_anomalies_s_ = s; }
  void set_stage_sensor(sensor::Sensor *s) { this->stage_ = s; }
  void set_setpoint_sensor(sensor::Sensor *s) { this->setpoint_ = s; }
  void set_exhaust_raw_sensor(sensor::Sensor *s) { this->exhaust_raw_ = s; }
  void set_auto_mode_sensor(binary_sensor::BinarySensor *s) { this->auto_mode_ = s; }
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
  // Low-Phasen im Frame dauern hoechstens 3 U, die Pause danach mindestens 3 U. Pausen ab 4,5 U sind eindeutig,
  // kuerzere erkennt process_() an der festen Zahl von 42 D0-Runs je Frame.
  static constexpr uint32_t LOW_MIN_US = 3184;  // 4,5 U
  static constexpr uint8_t D0_RUNS = 42;
  static constexpr uint32_t FRAME_MIN_US = 56600;  // 80 U: frueher kann kein neuer Frame beginnen
  static constexpr uint32_t FRAME_END_US = 85000;  // 120 U: laesst Reserve fuer gelegentlich gedehnte Pulse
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
  void on_overflow_();
  // Zwei Register bilden eine 16-Bit-Zahl (Hi-Byte * 256 + Lo-Byte), nur aus demselben Polling-Zyklus
  struct Pair {
    uint8_t hi_addr, lo_addr;
    sensor::Sensor *sensor;
    uint32_t rate_ms;  // 0 = nur bei Aenderung, sonst hoechstens alle rate_ms
    int32_t max;       // groessere Werte sind Lesefehler (z. B. 0xA0 = 161 -> 41 kW), auch der Median laesst zwei davon durch
    uint8_t hi{0}, lo{0};
    uint32_t t_hi{0}, t_lo{0};  // Frame-Start in us
    bool fresh_hi{false}, fresh_lo{false};
    int32_t hist[3]{0, 0, 0};
    uint8_t n{0}, pos{0};
    uint32_t last_pub_ms{0}, last_update_ms{0};
    bool published{false}, stale{false};
    float last_value{-1.0f};
  };
  std::vector<Pair> pairs_;
  void add_pair_(uint8_t hi, uint8_t lo, sensor::Sensor *s, uint32_t rate_ms, int32_t max) {
    this->pairs_.push_back(Pair{hi, lo, s, rate_ms, max});
  }
  void update_pair_(Pair &p, uint8_t addr, uint16_t data, uint32_t now);
  void check_stale_(uint32_t now);
  sensor::Sensor *outdoor_temp_{nullptr};
  sensor::Sensor *exhaust_temp_{nullptr};
  sensor::Sensor *supply_air_temp_{nullptr};
  float last_outdoor_temp_{-1}, last_exhaust_temp_{-1}, last_supply_air_temp_{-1};
  static inline uint8_t val_(uint16_t data9) { return (uint8_t) (255 - (data9 & 0xFF)); }
  static bool is_known_addr_(uint8_t addr);
  // Begrenztes Seen-Set: true, wenn (key) neu ist und noch Platz war -> nur dann loggen (kein Log-Flut)
  bool first_seen_(uint32_t *set, uint8_t *n, uint32_t key);
  void publish_diag_(uint32_t now);
  bool d0_matches_(uint8_t addr);
  bool confirmed_(uint8_t addr, uint16_t data);
  void count_cycle_(uint8_t addr, uint32_t now);

  struct RawEntry {
    uint8_t addr;
    sensor::Sensor *sensor;
    float last;  // zuletzt veroeffentlichter Wert (-1 = noch keiner)
  };
  std::vector<RawEntry> raw_;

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
  binary_sensor::BinarySensor *auto_mode_{nullptr};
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

  // Diagnose
  text_sensor::TextSensor *diagnostics_{nullptr};
  binary_sensor::BinarySensor *bus_active_{nullptr};
  uint32_t bus_timeout_ms_{10000};
  int8_t bus_active_state_{-1};
  std::string last_diag_str_;
  bool d1_overflow_{false};
  uint32_t frames_ok_{0};        // gueltig dekodiert und weitergegeben
  uint32_t frames_invalid_{0};   // zu viele Flanken
  uint32_t no_reply_{0};         // D1 ruhig: Rahmen ohne Daten
  uint32_t bit8_errors_{0};      // Datenbit 8 = 0: verrutschter Frame, verworfen
  uint32_t cycles_short_{0};     // Polling-Zyklen ohne 0xB6
  uint32_t cycles_full_{0};      // Polling-Zyklen mit 0xB6
  bool b6_in_cycle_{false};
  bool b6_seen_{false};
  uint32_t last_b6_ms_{0};
  uint32_t b6_max_gap_ms_{0};
  uint16_t last_data_[256]{};    // letzter Wert je Adresse, fuer die Entprellung
  uint32_t unknown_addr_{0};     // Adresse nicht unter den 26 bekannten
  uint32_t buffer_overflows_{0}; // Ereignisse des Flankenpuffers gingen verloren
  void note_unknown_stage_(uint8_t addr, uint16_t data);
  uint32_t unknown_stage_{0};    // 0xBD/0xB9 mit unbekanntem Datenwert
  uint32_t bc_unexpected_{0};    // 0xBC mit anderen Datenbits als beobachtet
  static constexpr uint8_t SEEN_MAX = 8;
  uint32_t seen_stage_[SEEN_MAX];
  uint8_t n_seen_stage_{0};
  uint32_t seen_addr_[SEEN_MAX];
  uint8_t n_seen_addr_{0};
  uint32_t seen_bc_[SEEN_MAX];
  uint8_t n_seen_bc_{0};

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
  int8_t auto_state_{-1};    // -1 unbekannt, 0 manuell, 1 auto
  int8_t filter_state_{-1};  // -1 unbekannt, 0 aus, 1 an
  float last_stage_{-1};
  float last_setpoint_{-1};
  float last_exhaust_{-1};
};

}  // namespace hrv21_bus
}  // namespace esphome
