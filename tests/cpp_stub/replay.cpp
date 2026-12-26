// Spielt Frames (F t_us adresse data9) oder Flanken (E t_us pin pegel) in die echte Komponente ein.
#include <cstdio>
#include <string>
#include <vector>
#include "esphome/core/component.h"
#define protected public
#include "hrv21_bus.h"
#undef protected

uint64_t esphome::fake_us = 0;
using namespace esphome;

int main() {
  static hrv21_bus::Hrv21Bus bus;
  static sensor::Sensor stage{"stage"}, soll{"setpoint"}, zu{"supply_temp"}, ab{"exhaust_temp"}, zr{"supply_rpm"},
      ar{"exhaust_rpm"}, air{"airflow_raw"}, a8{"raw_A8"}, zl{"supply_air_temp"}, zref{"supply_rpm_ref"},
      aref{"exhaust_rpm_ref"};
  static text_sensor::TextSensor diag{"diag"};
  static binary_sensor::BinarySensor autom{"auto"}, filt{"filter"};
  bus.set_filter_warning_sensor(&filt);
  bus.set_supply_air_temp_sensor(&zl);
  bus.set_supply_rpm_reference_sensor(&zref);
  bus.set_exhaust_rpm_reference_sensor(&aref);
  bus.set_auto_mode_sensor(&autom);
  bus.set_stage_sensor(&stage);
  bus.set_setpoint_sensor(&soll);
  bus.set_supply_temp_sensor(&zu);
  bus.set_exhaust_temp_sensor(&ab);
  bus.set_supply_rpm_sensor(&zr);
  bus.set_exhaust_rpm_sensor(&ar);
  bus.set_airflow_raw_sensor(&air);
  bus.add_raw_sensor(0xA8, &a8);
  bus.set_diagnostics_sensor(&diag);
  char kind;
  unsigned long long t;
  unsigned a, b;
  while (scanf(" %c %llu %u %u", &kind, &t, &a, &b) == 4) {
    fake_us = t;
    if (kind == 'F') {
      bus.frame_t0_ = micros();
      bus.handle_frame_(a, b);
    } else {
      bus.push_(a, b != 0);
    }
    bus.loop();
  }
  fake_us += 100000;
  bus.loop();
  bus.last_diag_ms_ = millis() - 30001;
  bus.publish_diag_(millis());
}
