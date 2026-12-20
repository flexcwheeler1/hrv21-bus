#include "hrv21_bus.h"

namespace esphome {
namespace hrv21_bus {

static const char *const TAG = "hrv21_bus";

// Lueftungsstufe aus Adresse 0xBD und 0xB9 (11 Datenbits), siehe docs/protocol.md
static const uint16_t STAGE_BD[4] = {0b10111011011, 0b10111010111, 0b10111010011, 0b10111001111};
static const uint16_t STAGE_B9[4] = {0b11111000111, 0b11110110111, 0b11110010111, 0b11101110111};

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
  LOG_SENSOR("  ", "Stufe", this->stage_);
  LOG_SENSOR("  ", "Sollwert", this->setpoint_);
  LOG_SENSOR("  ", "Abluft roh", this->exhaust_raw_);
  LOG_BINARY_SENSOR("  ", "Filterwarnung", this->filter_warning_);
}

void Hrv21Bus::loop() {
  // Pufferueberlauf: neu synchronisieren
  uint32_t head = this->head_;
  if (head - this->tail_ > BUF_SIZE) {
    this->dropped_ += head - this->tail_;
    this->tail_ = head;
    this->frame_active_ = false;
    ESP_LOGW(TAG, "Pufferueberlauf, Flanken verworfen (gesamt %u)", (unsigned) this->dropped_);
    return;
  }
  while (this->tail_ != head) {
    Edge e = this->buf_[this->tail_ & (BUF_SIZE - 1)];
    this->tail_++;
    this->process_(e);
  }
  // Frame abschliessen, wenn keine weiteren Flanken kommen
  if (this->frame_active_ && (int32_t) (micros() - this->frame_t0_) > (int32_t) FRAME_END_US) {
    this->finish_frame_();
  }
  // Filterwarnung zuruecknehmen: 0xBC kam seit mehr als einem Polling-Zyklus nicht mehr
  uint32_t now = millis();
  if (this->filter_warning_ != nullptr && this->filter_state_ != 0 && this->frames_ > 0 &&
      now - this->last_frame_ms_ < 2000 && now - this->first_frame_ms_ > 6000 &&
      now - this->last_bc_ms_ > 6000) {
    this->filter_state_ = 0;
    this->filter_warning_->publish_state(false);
  }
}

void Hrv21Bus::process_(const Edge &e) {
  if (e.pin == 0) {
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
    }
  }
}

void Hrv21Bus::start_frame_(uint32_t t) {
  if (this->frame_active_)
    this->finish_frame_();
  this->frame_active_ = true;
  this->frame_t0_ = t;
  this->n_d1_ = 0;
  this->d1_start_ = this->d1_level_;
}

void Hrv21Bus::finish_frame_() {
  this->frame_active_ = false;
  if (this->n_d1_ < 2)
    return;  // D1 ruhig: kein Frame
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
  this->handle_frame_((bits >> 11) & 0xFF, bits & 0x7FF);
}

void Hrv21Bus::handle_frame_(uint8_t addr, uint16_t data) {
  uint32_t now = millis();
  if (this->frames_ == 0)
    this->first_frame_ms_ = now;
  this->frames_++;
  this->last_frame_ms_ = now;

  if (this->log_frames_) {
    char b[12];
    for (int i = 0; i < 11; i++)
      b[i] = (data & (1u << (10 - i))) ? '1' : '0';
    b[11] = 0;
    ESP_LOGI(TAG, "frame addr=0x%02X data=%s", addr, b);
  }

  switch (addr) {
    case 0xB7: {  // Sollwert: erste 8 Datenbits = 305 - 5*T
      int byte = data >> 3;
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
      for (int i = 0; i < 4; i++) {
        if (tab[i] == data) {
          if (this->stage_ != nullptr && this->last_stage_ != (float) (i + 1)) {
            this->last_stage_ = i + 1;
            this->stage_->publish_state(i + 1);
          }
          break;
        }
      }
      break;
    }
    case 0xBA: {  // Kandidat Ablufttemperatur: erste 9 Datenbits, Skala offen
      float raw = (float) (data >> 2);
      if (this->exhaust_raw_ != nullptr && this->last_exhaust_ != raw) {
        this->last_exhaust_ = raw;
        this->exhaust_raw_->publish_state(raw);
      }
      break;
    }
    case 0xBC:  // Kandidat Filterwarnung: Adresse nur bei aktiver Warnung im Zyklus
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
