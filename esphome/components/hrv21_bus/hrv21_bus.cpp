#include "hrv21_bus.h"
#include <algorithm>
#include <cmath>

namespace esphome {
namespace hrv21_bus {

static const char *const TAG = "hrv21_bus";

// 0xB9: Tabelle (9 Datenbits). 0xBD wird ueber val(BD) - 136 ausgewertet (siehe docs/protocol.md).
static const uint16_t STAGE_B9[4] = {0b111110001, 0b111101101, 0b111100101, 0b111011101};

// Die 25 Adressen des vollen Polling-Zyklus plus 0xBC, die nur zeitweise vorkommt (siehe docs/protocol.md)
static const uint8_t KNOWN_ADDR[26] = {0xA0, 0xA2, 0xA4, 0xA6, 0xA7, 0xA8, 0xA9, 0xAA, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF,
                                       0xB0, 0xB1, 0xB2, 0xB4, 0xB6, 0xB7, 0xB8, 0xB9, 0xBA, 0xBB, 0xBC, 0xBD, 0xBE};
// 0xBC: kommt und geht in Bloecken, fast immer mit diesen Datenbits. Meldung "Abluftfilter wechseln" (hohe Konfidenz).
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
  LOG_SENSOR("  ", "0xBA roh (Bedeutung offen)", this->exhaust_raw_);
  LOG_SENSOR("  ", "Aussenluft-Temperatur (0xA6)", this->outdoor_temp_);
  LOG_SENSOR("  ", "Zuluft-Temperatur (0xAA, Kandidat)", this->supply_air_temp_);
  LOG_SENSOR("  ", "Abluft-Temperatur (Kandidat)", this->exhaust_temp_);
  for (auto &p : this->pairs_) {
    ESP_LOGCONFIG(TAG, "  Paar 0x%02X*256+0x%02X", p.hi_addr, p.lo_addr);
    LOG_SENSOR("    ", "Sensor", p.sensor);
  }
  LOG_BINARY_SENSOR("  ", "Filtermeldung (0xBC im Zyklus)", this->filter_warning_);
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
  this->check_stale_(millis());
  // Zustand 0xBC zuruecknehmen: 0xBC kam seit mehr als einem Polling-Zyklus nicht mehr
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
  // Laengste Pause zwischen zwei 0xB6-Frames (Abluft-Drehzahl), laufende Pause eingeschlossen
  uint32_t b6_gap = this->b6_max_gap_ms_;
  if (this->b6_seen_)
    b6_gap = std::max(b6_gap, now - this->last_b6_ms_);
  char buf[240];  // HA erlaubt hoechstens 255 Zeichen je Zustand
  snprintf(buf, sizeof(buf), "ok=%u rejected=%u bit8=%u no_reply=%u invalid=%u unknown_addr=%u overflow=%u pad=%u stage?=%u bc?=%u "
           "short=%u full=%u b6gap=%us",
           (unsigned) this->frames_ok_, (unsigned) this->frames_rejected_, (unsigned) this->bit8_errors_,
           (unsigned) this->no_reply_, (unsigned) this->frames_invalid_,
           (unsigned) this->unknown_addr_, (unsigned) this->buffer_overflows_, (unsigned) this->padding_anomalies_,
           (unsigned) this->unknown_stage_, (unsigned) this->bc_unexpected_, (unsigned) this->cycles_short_,
           (unsigned) this->cycles_full_, (unsigned) (b6_gap / 1000));
  if (this->last_diag_str_ != buf) {
    this->last_diag_str_ = buf;
    ESP_LOGD(TAG, "Diagnose: %s", buf);
    if (this->diagnostics_ != nullptr)
      this->diagnostics_->publish_state(buf);
  }
}

void Hrv21Bus::process_(const Edge &e) {
  if (e.pin == 0) {
    // Nach 42 Runs beginnt der naechste Frame, auch wenn die Pause nur 3 U lang war
    if (e.level && this->frame_active_ && this->n_d0_ == D0_RUNS && (e.t - this->frame_t0_) >= FRAME_MIN_US) {
      this->start_frame_(e.t);
      this->d0_low_ = false;
      return;
    }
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
  if (this->d1_overflow_ || this->n_d0_ >= MAX_D0_EDGES) {
    this->frames_invalid_++;  // zu viele Flanken (Stoerung)
    return;
  }
  if (this->n_d1_ < 2) {
    this->no_reply_++;  // D1 ruhig: Rahmen auf D0, aber keine Daten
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

void Hrv21Bus::update_pair_(Pair &p, uint8_t addr, uint16_t data, uint32_t now) {
  uint8_t v = val_(data);
  if (addr == p.hi_addr) {
    p.hi = v;
    p.t_hi = this->frame_t0_;
    p.fresh_hi = true;
  } else {
    p.lo = v;
    p.t_lo = this->frame_t0_;
    p.fresh_lo = true;
  }
  if (!(p.fresh_hi && p.fresh_lo))
    return;
  // nur Hi/Lo aus demselben Polling-Zyklus (die zwei Frames liegen direkt hintereinander, < 0,5 s)
  int32_t dt = (int32_t) (p.t_hi - p.t_lo);
  if (dt < 0)
    dt = -dt;
  if (dt > 500000) {  // gehoeren nicht zusammen: aeltere Haelfte verwerfen
    if (addr == p.hi_addr)
      p.fresh_lo = false;
    else
      p.fresh_hi = false;
    return;
  }
  p.fresh_hi = p.fresh_lo = false;
  if ((int32_t) p.hi * 256 + p.lo > p.max)
    return;  // unplausibel: Lesefehler im Hi-Byte
  p.hist[p.pos] = (int32_t) p.hi * 256 + p.lo;
  p.pos = (p.pos + 1) % 3;
  if (p.n < 3)
    p.n++;
  if (p.n < 3)
    return;  // Median ueber 3 Werte: erst nach drei gueltigen Paaren
  int32_t a = p.hist[0], b = p.hist[1], c = p.hist[2];
  int32_t med = std::max(std::min(a, b), std::min(std::max(a, b), c));  // Median von 3
  p.last_update_ms = now;
  bool was_stale = p.stale;
  p.stale = false;
  if (p.sensor == nullptr)
    return;
  if (p.rate_ms == 0) {
    if (p.last_value != (float) med) {
      p.last_value = med;
      p.sensor->publish_state((float) med);
    }
  } else if (was_stale || !p.published || now - p.last_pub_ms >= p.rate_ms) {
    p.published = true;
    p.last_pub_ms = now;
    p.last_value = med;
    p.sensor->publish_state((float) med);
  }
}

// Nach 10 min ohne gueltiges Paar (z. B. 0xB6 fehlt im kurzen Polling-Zyklus): Wert zuruecknehmen
void Hrv21Bus::check_stale_(uint32_t now) {
  for (auto &p : this->pairs_) {
    if (p.sensor != nullptr && !p.stale && p.n >= 3 && now - p.last_update_ms > 600000) {
      p.stale = true;
      p.published = false;
      p.last_value = -1.0f;
      p.sensor->publish_state(NAN);
    }
  }
}

// Entprellung: true, wenn diese Adresse zweimal hintereinander denselben Wert geliefert hat
bool Hrv21Bus::confirmed_(uint8_t addr, uint16_t data) {
  bool same = this->last_data_[addr] == data;
  this->last_data_[addr] = data;  // gueltige Werte haben Bit 8 = 1, der Startwert 0 passt also nie
  return same;
}

// Ein Zyklus endet mit 0xA0. Voll = 0xB6 war dabei, kurz = 0xB6 fehlte.
void Hrv21Bus::count_cycle_(uint8_t addr, uint32_t now) {
  if (addr == 0xB6) {
    if (this->b6_seen_)
      this->b6_max_gap_ms_ = std::max(this->b6_max_gap_ms_, now - this->last_b6_ms_);
    this->b6_seen_ = true;
    this->b6_in_cycle_ = true;
    this->last_b6_ms_ = now;
  } else if (addr == 0xA0) {
    if (this->b6_in_cycle_)
      this->cycles_full_++;
    else
      this->cycles_short_++;
    this->b6_in_cycle_ = false;
  }
}

// Unbekannte Stufenwerte zaehlen und je neuem Wert einmal loggen (max. 8 verschiedene)
void Hrv21Bus::note_unknown_stage_(uint8_t addr, uint16_t data) {
  this->unknown_stage_++;
  if (this->first_seen_(this->seen_stage_, &this->n_seen_stage_, ((uint32_t) addr << 16) | data))
    ESP_LOGW(TAG, "0x%02X: unbekannter Stufenwert data9=0x%03X", addr, data);
}

void Hrv21Bus::handle_frame_(uint8_t addr, uint16_t data) {  // data = 9 Datenbits
  if (!(data & 0x100)) {  // Datenbit 8 ist sonst immer 1: Bits verrutscht (z. B. 0xA8: 247 statt 495)
    this->bit8_errors_++;
    if (this->log_frames_)
      ESP_LOGW(TAG, "frame VERWORFEN (Datenbit 8 = 0) addr=0x%02X data=0x%03X", addr, data);
    return;
  }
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

  this->count_cycle_(addr, now);
  bool confirmed = this->confirmed_(addr, data);

  // Rohwerte beliebiger Adressen: nur bestaetigt und bei Aenderung veroeffentlichen
  for (auto &r : this->raw_) {
    if (confirmed && r.addr == addr && r.last != (float) data) {
      r.last = (float) data;
      r.sensor->publish_state((float) data);
    }
  }

  for (auto &p : this->pairs_)
    if (addr == p.hi_addr || addr == p.lo_addr)
      this->update_pair_(p, addr, data, now);

  switch (addr) {
    case 0xB7: {  // Sollwert: 10 + val/10 (val = 255 - niedrige 8 der 9 Datenbits), 10..30 Grad in 0,1-Schritten
      int v = val_(data);
      if (confirmed && v <= 200 && this->setpoint_ != nullptr) {
        float t = 10.0f + v / 10.0f;
        if (this->last_setpoint_ != t) {
          this->last_setpoint_ = t;
          this->setpoint_->publish_state(t);
        }
      }
      break;
    }
    case 0xA6:    // Aussenluft vor dem Waermetauscher (Display Z2 "Frischluft"), ganze Grad
    case 0xAA:    // Kandidat Zulufttemperatur (gemessen, traeger Fuehler), ganze Grad
    case 0xAC: {  // Kandidat Ablufttemperatur (ganze Grad)
      sensor::Sensor *s = (addr == 0xA6) ? this->outdoor_temp_ : (addr == 0xAA) ? this->supply_air_temp_ : this->exhaust_temp_;
      float &last = (addr == 0xA6) ? this->last_outdoor_temp_ : (addr == 0xAA) ? this->last_supply_air_temp_ : this->last_exhaust_temp_;
      float t = (float) val_(data);
      if (confirmed && s != nullptr && t <= 60.0f && last != t) {  // grobe Plausibilitaet gegen Lesefehler
        last = t;
        s->publish_state(t);
      }
      break;
    }
    case 0xBD: {  // Bits: 1 0 A 0 1 s s s; s = Stufe 1..4, A = Automatik, alles 0 = Anlage aus
      uint8_t v = val_(data);
      int stage = v & 0x07;
      bool off = v == 0;
      if (off || ((v & 0xD8) == 0x88 && stage >= 1 && stage <= 4)) {
        if (!confirmed)
          break;
        if (this->stage_ != nullptr && this->last_stage_ != (float) stage) {
          this->last_stage_ = stage;
          this->stage_->publish_state(stage);
        }
        int8_t mode = (v & 0x20) ? 1 : 0;
        if (!off && this->auto_mode_ != nullptr && this->auto_state_ != mode) {  // bei "aus" letzten Stand behalten
          this->auto_state_ = mode;
          this->auto_mode_->publish_state(mode == 1);
        }
      } else {
        this->note_unknown_stage_(addr, data);
      }
      break;
    }
    case 0xB9: {  // Redundant zu 0xBD, bleibt bei "aus" auf der letzten Stufe: nur unbekannte Werte melden
      bool found = false;
      for (uint16_t known : STAGE_B9)
        found = found || known == data;
      if (!found)
        this->note_unknown_stage_(addr, data);
      break;
    }
    case 0xBA: {  // Bedeutung OFFEN (nicht Abluft), nur Rohwert
      float raw = (float) data;  // alle 9 Datenbits
      if (confirmed && this->exhaust_raw_ != nullptr && this->last_exhaust_ != raw) {
        this->last_exhaust_ = raw;
        this->exhaust_raw_->publish_state(raw);
      }
      break;
    }
    case 0xBC:  // Meldung "Abluftfilter wechseln" (hohe Konfidenz, Gegenprobe Filterwechsel 2026-12-24)
      if (data != BC_EXPECTED9) {  // andere Datenbits als beobachtet: nicht werten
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
