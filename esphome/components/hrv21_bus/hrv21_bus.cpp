#include "hrv21_bus.h"

namespace esphome {
namespace hrv21_bus {

static const char *const TAG = "hrv21_bus";

// Lueftungsstufe aus Adresse 0xBD und 0xB9 (11 Datenbits), siehe docs/protocol.md
// 9 Datenbits (die 11-Bit-Werte der Doku ohne die 2 Padding-Bits am Ende)
static const uint16_t STAGE_BD[4] = {0b101110110, 0b101110101, 0b101110100, 0b101110011};
static const uint16_t STAGE_B9[4] = {0b111110001, 0b111101101, 0b111100101, 0b111011101};

// Die 25 Adressen des Polling-Zyklus (siehe docs/protocol.md)
static const uint8_t KNOWN_ADDR[25] = {0xA0, 0xA2, 0xA4, 0xA6, 0xA7, 0xA8, 0xA9, 0xAA, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF,
                                       0xB0, 0xB1, 0xB2, 0xB4, 0xB6, 0xB7, 0xB8, 0xB9, 0xBA, 0xBB, 0xBD, 0xBE};
// 0xBC (Hypothese Filterwarnung): bisher einmal beobachtet mit 11111110111 = 9 Datenbits 111111101 + Padding 11
static const uint16_t BC_EXPECTED9 = 0b111111101;

bool Hrv21Bus::is_known_addr_(uint8_t addr) {
  for (uint8_t a : KNOWN_ADDR)
    if (a == addr)
      return true;
  return false;
}

bool Hrv21Bus::first_seen_(uint32_t *set, uint8_t *n, uint32_t key) {
  for (uint8_t i = 0; i < *n; i++)
    if (set[i] == key)
      return false;
  if (*n >= SEEN_MAX)
    return false;  // Set voll: weiter zaehlen, nicht mehr loggen
  set[(*n)++] = key;
  return true;
}

void IRAM_ATTR Hrv21Bus::isr_d0_cb_(Hrv21Bus *self) { self->push_(0, self->isr_d0_pin_.digital_read()); }
void IRAM_ATTR Hrv21Bus::isr_d1_cb_(Hrv21Bus *self) { self->push_(1, self->isr_d1_pin_.digital_read()); }

void Hrv21Bus::setup() {
  this->d0_pin_->setup();
  this->d1_pin_->setup();
  this->isr_d0_pin_ = this->d0_pin_->to_isr();
  this->isr_d1_pin_ = this->d1_pin_->to_isr();
  this->d0_low_ = !this->d0_pin_->digital_read();
  this->d0_fall_t_ = micros();
  this->d1_level_ = this->d1_pin_->digital_read();
  this->d0_pin_->attach_interrupt(Hrv21Bus::isr_d0_cb_, this, gpio::INTERRUPT_ANY_EDGE);
  this->d1_pin_->attach_interrupt(Hrv21Bus::isr_d1_cb_, this, gpio::INTERRUPT_ANY_EDGE);
}

void Hrv21Bus::dump_config() {
  ESP_LOGCONFIG(TAG, "HRV21 Bus (nur lesen)");
  LOG_PIN("  D0 (Rahmen/Takt): ", this->d0_pin_);
  LOG_PIN("  D1 (Daten): ", this->d1_pin_);
  ESP_LOGCONFIG(TAG, "  Frames loggen: %s", this->log_frames_ ? "ja" : "nein");
  ESP_LOGCONFIG(TAG, "  D0-Adressbit pruefen: %s", this->validate_d0_ ? "ja" : "nein");
  ESP_LOGCONFIG(TAG, "  Bus-Timeout (Heartbeat): %u ms", (unsigned) this->bus_timeout_ms_);
  LOG_TEXT_SENSOR("  ", "Diagnose", this->diagnostics_);
  LOG_BINARY_SENSOR("  ", "Bus aktiv", this->bus_active_);
  LOG_SENSOR("  ", "Verworfene Frames", this->frames_rejected_s_);
  LOG_SENSOR("  ", "Padding-Abweichungen", this->padding_anomalies_s_);
  LOG_SENSOR("  ", "Stufe", this->stage_);
  LOG_SENSOR("  ", "Sollwert", this->setpoint_);
  LOG_SENSOR("  ", "Abluft roh", this->exhaust_raw_);
  LOG_BINARY_SENSOR("  ", "Filterwarnung", this->filter_warning_);
  for (auto &r : this->raw_) {
    ESP_LOGCONFIG(TAG, "  Rohwert Adresse 0x%02X", r.addr);
    LOG_SENSOR("    ", "Sensor", r.sensor);
  }
}

void Hrv21Bus::on_overflow_() {
  // Ereignisse gingen verloren: Puffer neu synchronisieren, laufenden Frame verwerfen
  uint32_t head = this->head_;
  this->dropped_ += head - this->tail_;
  this->tail_ = head;
  this->frame_active_ = false;
  this->buffer_overflows_++;
  if (this->buffer_overflows_ <= 3 || this->buffer_overflows_ % 100 == 0)
    ESP_LOGW(TAG, "Pufferueberlauf #%u, Flanken verworfen (gesamt %u)", (unsigned) this->buffer_overflows_,
             (unsigned) this->dropped_);
}

void Hrv21Bus::loop() {
  // Pufferueberlauf vor dem Lesen: neu synchronisieren
  uint32_t head = this->head_;
  if (head - this->tail_ > BUF_SIZE) {
    this->on_overflow_();
    return;
  }
  while (this->tail_ != head) {
    uint32_t idx = this->tail_;
    Edge e = this->buf_[idx & (BUF_SIZE - 1)];
    // Die ISR kann den Eintrag waehrend des Kopierens ueberschrieben haben (Zeiger holt auf)
    if (this->head_ - idx > BUF_SIZE) {
      this->on_overflow_();
      return;
    }
    this->tail_ = idx + 1;
    this->process_(e);
  }
  // Frame abschliessen, wenn keine weiteren Flanken kommen
  if (this->frame_active_ && (int32_t) (micros() - this->frame_t0_) > (int32_t) FRAME_END_US) {
    this->finish_frame_();
  }
  this->publish_diag_(millis());
  // Filterwarnung zuruecknehmen: 0xBC kam seit mehr als einem Polling-Zyklus nicht mehr
  uint32_t now = millis();
  if (this->filter_warning_ != nullptr && this->filter_state_ != 0 && this->frames_ > 0 &&
      now - this->last_frame_ms_ < 2000 && now - this->first_frame_ms_ > 6000 &&
      now - this->last_bc_ms_ > 6000) {
    this->filter_state_ = 0;
    this->filter_warning_->publish_state(false);
  }
}

void Hrv21Bus::publish_diag_(uint32_t now) {
  // Heartbeat: nur bei Aenderung publizieren
  if (this->bus_active_ != nullptr) {
    bool active = this->frames_ok_ > 0 && (now - this->last_frame_ms_) < this->bus_timeout_ms_;
    if (this->bus_active_state_ != (int8_t) active) {
      this->bus_active_state_ = active;
      this->bus_active_->publish_state(active);
    }
  }
  // Zaehler hoechstens alle 30 s und nur bei Aenderung
  if (now - this->last_diag_ms_ <= 30000)
    return;
  this->last_diag_ms_ = now;
  if (this->frames_rejected_s_ != nullptr && this->diag_pub_rej_ != this->frames_rejected_) {
    this->diag_pub_rej_ = this->frames_rejected_;
    this->frames_rejected_s_->publish_state(this->frames_rejected_);
  }
  if (this->padding_anomalies_s_ != nullptr && this->diag_pub_pad_ != this->padding_anomalies_) {
    this->diag_pub_pad_ = this->padding_anomalies_;
    this->padding_anomalies_s_->publish_state(this->padding_anomalies_);
  }
  char buf[128];
  snprintf(buf, sizeof(buf), "ok=%u rejected=%u invalid=%u unknown_addr=%u overflow=%u pad=%u stage?=%u bc?=%u",
           (unsigned) this->frames_ok_, (unsigned) this->frames_rejected_, (unsigned) this->frames_invalid_,
           (unsigned) this->unknown_addr_, (unsigned) this->buffer_overflows_, (unsigned) this->padding_anomalies_,
           (unsigned) this->unknown_stage_, (unsigned) this->bc_unexpected_);
  if (this->last_diag_str_ != buf) {
    this->last_diag_str_ = buf;
    ESP_LOGD(TAG, "Diagnose: %s", buf);
    if (this->diagnostics_ != nullptr)
      this->diagnostics_->publish_state(buf);
  }
}

void Hrv21Bus::process_(const Edge &e) {
  if (e.pin == 0) {
    if (this->frame_active_ && this->n_d0_ < MAX_D0_EDGES)
      this->d0_t_[this->n_d0_++] = e.t;
    if (!e.level) {
      this->d0_fall_t_ = e.t;
      this->d0_low_ = true;
    } else {
      if (this->d0_low_ && (e.t - this->d0_fall_t_) >= LOW_MIN_US) {
        this->start_frame_(e.t);
      }
      this->d0_low_ = false;
    }
  } else {
    this->d1_level_ = e.level != 0;
    if (this->frame_active_ && this->n_d1_ < MAX_D1_EDGES) {
      this->d1_t_[this->n_d1_] = e.t;
      this->d1_lvl_[this->n_d1_] = e.level;
      this->n_d1_++;
    } else if (this->frame_active_) {
      this->d1_overflow_ = true;
    }
  }
}

void Hrv21Bus::start_frame_(uint32_t t) {
  if (this->frame_active_)
    this->finish_frame_();
  this->frame_active_ = true;
  this->frame_t0_ = t;
  this->n_d1_ = 0;
  this->d1_overflow_ = false;
  this->d0_t_[0] = t;
  this->n_d0_ = 1;
  this->d1_start_ = this->d1_level_;
}

void Hrv21Bus::finish_frame_() {
  this->frame_active_ = false;
  if (this->n_d1_ < 2 || this->d1_overflow_ || this->n_d0_ >= MAX_D0_EDGES) {
    this->frames_invalid_++;  // D1 ruhig, zu viele Flanken (Stoerung) oder abgeschnitten
    return;
  }
  uint32_t bits = 0;
  for (uint8_t j = 0; j < NBITS; j++) {
    uint32_t ts = this->frame_t0_ + (uint32_t) (UNIT_US * (7.5f + 4.0f * j));
    bool lv = this->d1_start_;
    for (uint8_t k = 0; k < this->n_d1_; k++) {
      if ((int32_t) (this->d1_t_[k] - ts) <= 0)
        lv = this->d1_lvl_[k] != 0;
      else
        break;
    }
    bits = (bits << 1) | (lv ? 1u : 0u);
  }
  uint8_t addr = (bits >> 11) & 0xFF;
  uint8_t pad = bits & 0x3;
  uint16_t data9 = (bits >> 2) & 0x1FF;
  if (this->validate_d0_ && !this->d0_matches_(addr)) {
    this->frames_rejected_++;
    if (this->log_frames_)
      ESP_LOGW(TAG, "frame VERWORFEN (D0-Adressbit passt nicht) addr=0x%02X data=0x%03X pad=%u", addr, data9, pad);
    return;
  }
  if (pad != 0x3)
    this->padding_anomalies_++;
  this->handle_frame_(addr, data9);
}

// Das niedrigste Adressbit steckt auch in zwei D0-High-Pulsbreiten (Messung, siehe docs/protocol.md):
// Run 20: 4 U bei gerader / 3 U bei ungerader Adresse; Run 36: 2 U gerade / 3 U ungerade.
bool Hrv21Bus::d0_matches_(uint8_t addr) {
  if (this->n_d0_ <= D0_RUN_B + 1)
    return false;  // Frame unvollstaendig
  auto width_u = [&](uint8_t run) -> int {
    return (int) ((this->d0_t_[run + 1] - this->d0_t_[run]) / UNIT_US + 0.5f);
  };
  bool odd = (addr & 1) != 0;
  return width_u(D0_RUN_A) == (odd ? 3 : 4) && width_u(D0_RUN_B) == (odd ? 3 : 2);
}

void Hrv21Bus::handle_frame_(uint8_t addr, uint16_t data) {  // data = 9 Datenbits
  uint32_t now = millis();
  if (this->frames_ == 0)
    this->first_frame_ms_ = now;
  this->frames_++;
  this->frames_ok_++;
  this->last_frame_ms_ = now;
  if (!is_known_addr_(addr)) {
    this->unknown_addr_++;
    if (this->first_seen_(this->seen_addr_, &this->n_seen_addr_, addr))
      ESP_LOGW(TAG, "unbekannte Adresse 0x%02X (data9=0x%03X); weitere gleiche Meldungen unterdrueckt", addr, data);
  }

  if (this->log_frames_) {
    char b[10];
    for (int i = 0; i < 9; i++)
      b[i] = (data & (1u << (8 - i))) ? '1' : '0';
    b[9] = 0;
    ESP_LOGI(TAG, "frame addr=0x%02X data9=%s", addr, b);
  }

  // Rohwerte beliebiger Adressen: nur bei Aenderung veroeffentlichen
  for (auto &r : this->raw_) {
    if (r.addr == addr && r.last != (float) data) {
      r.last = (float) data;
      r.sensor->publish_state((float) data);
    }
  }

  switch (addr) {
    case 0xB7: {  // Sollwert: erste 8 Datenbits = 305 - 5*T
      int byte = data >> 1;  // erste 8 der 9 Datenbits
      int diff = 305 - byte;
      if (diff % 5 == 0) {
        int t = diff / 5;
        if (t >= 10 && t <= 30 && this->setpoint_ != nullptr && this->last_setpoint_ != (float) t) {
          this->last_setpoint_ = t;
          this->setpoint_->publish_state(t);
        }
      }
      break;
    }
    case 0xBD:
    case 0xB9: {
      const uint16_t *tab = (addr == 0xBD) ? STAGE_BD : STAGE_B9;
      bool found = false;
      for (int i = 0; i < 4; i++) {
        if (tab[i] == data) {
          found = true;
          if (this->stage_ != nullptr && this->last_stage_ != (float) (i + 1)) {
            this->last_stage_ = i + 1;
            this->stage_->publish_state(i + 1);
          }
          break;
        }
      }
      if (!found) {  // nur zaehlen und je neuem Wert einmal loggen (max. 8 verschiedene)
        this->unknown_stage_++;
        if (this->first_seen_(this->seen_stage_, &this->n_seen_stage_, ((uint32_t) addr << 16) | data))
          ESP_LOGW(TAG, "0x%02X: unbekannter Stufenwert data9=0x%03X (nicht in Tabelle)", addr, data);
      }
      break;
    }
    case 0xBA: {  // Kandidat Ablufttemperatur: erste 9 Datenbits, Skala offen
      float raw = (float) data;  // alle 9 Datenbits
      if (this->exhaust_raw_ != nullptr && this->last_exhaust_ != raw) {
        this->last_exhaust_ = raw;
        this->exhaust_raw_->publish_state(raw);
      }
      break;
    }
    case 0xBC:  // HYPOTHESE Filterwarnung: Adresse nur bei aktiver Warnung im Zyklus (1 Mitschnitt)
      if (data != BC_EXPECTED9) {  // andere Datenbits als beobachtet: nicht als Warnung werten
        this->bc_unexpected_++;
        if (this->first_seen_(this->seen_bc_, &this->n_seen_bc_, data))
          ESP_LOGW(TAG, "0xBC mit unerwarteten Datenbits data9=0x%03X (erwartet 0x%03X)", data, BC_EXPECTED9);
        break;
      }
      this->last_bc_ms_ = now;
      if (this->filter_warning_ != nullptr && this->filter_state_ != 1) {
        this->filter_state_ = 1;
        this->filter_warning_->publish_state(true);
      }
      break;
    default:
      break;
  }
}

}  // namespace hrv21_bus
}  // namespace esphome
