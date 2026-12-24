"""ESPHome-Komponente fuer den Bedienteil-Bus der Buderus Logavent HRV21 (nur lesen)."""
import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import pins
from esphome.components import binary_sensor, sensor, text_sensor
from esphome.const import (
    CONF_ID,
    DEVICE_CLASS_CONNECTIVITY,
    DEVICE_CLASS_PROBLEM,
    ENTITY_CATEGORY_DIAGNOSTIC,
    STATE_CLASS_MEASUREMENT,
    STATE_CLASS_TOTAL_INCREASING,
)

CODEOWNERS = []
AUTO_LOAD = ["sensor", "binary_sensor", "text_sensor"]

hrv21_bus_ns = cg.esphome_ns.namespace("hrv21_bus")
Hrv21Bus = hrv21_bus_ns.class_("Hrv21Bus", cg.Component)

CONF_D0_PIN = "d0_pin"
CONF_D1_PIN = "d1_pin"
CONF_LOG_FRAMES = "log_frames"
CONF_STAGE = "stage"
CONF_SETPOINT = "setpoint"
CONF_EXHAUST_RAW = "exhaust_raw"
CONF_FILTER_WARNING = "filter_warning"
CONF_AUTO_MODE = "auto_mode"
CONF_VALIDATE_D0 = "validate_d0"
CONF_RAW = "raw"
CONF_EXHAUST_RPM = "exhaust_rpm"
CONF_SUPPLY_RPM = "supply_rpm"
CONF_AIRFLOW_RAW = "airflow_raw"
CONF_SUPPLY_TEMP = "supply_temp"  # alter Name fuer outdoor_temp (0xA6), bleibt fuer bestehende YAMLs
CONF_OUTDOOR_TEMP = "outdoor_temp"
CONF_SUPPLY_AIR_TEMP = "supply_air_temp"
CONF_SUPPLY_RPM_REFERENCE = "supply_rpm_reference"
CONF_EXHAUST_RPM_REFERENCE = "exhaust_rpm_reference"
CONF_EXHAUST_TEMP = "exhaust_temp"
CONF_ADDRESS = "address"
CONF_DIAGNOSTICS = "diagnostics"
CONF_BUS_ACTIVE = "bus_active"
CONF_BUS_TIMEOUT = "bus_timeout"
CONF_FRAMES_REJECTED = "frames_rejected"
CONF_PADDING_ANOMALIES = "padding_anomalies"

TEMP_SCHEMA = sensor.sensor_schema(
    unit_of_measurement="°C", accuracy_decimals=0, device_class="temperature", state_class=STATE_CLASS_MEASUREMENT
)

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(Hrv21Bus),
        cv.Required(CONF_D0_PIN): pins.internal_gpio_input_pin_schema,
        cv.Required(CONF_D1_PIN): pins.internal_gpio_input_pin_schema,
        cv.Optional(CONF_LOG_FRAMES, default=False): cv.boolean,
        cv.Optional(CONF_VALIDATE_D0, default=True): cv.boolean,
        cv.Optional(CONF_BUS_TIMEOUT, default="10s"): cv.positive_time_period_milliseconds,
        # Ein einziger Diagnose-Textsensor mit allen Zaehlern (statt vieler Entitaeten)
        cv.Optional(CONF_DIAGNOSTICS): text_sensor.text_sensor_schema(
            icon="mdi:stethoscope", entity_category=ENTITY_CATEGORY_DIAGNOSTIC
        ),
        # Heartbeat: an, solange Frames gueltig dekodiert werden
        cv.Optional(CONF_BUS_ACTIVE): binary_sensor.binary_sensor_schema(
            device_class=DEVICE_CLASS_CONNECTIVITY, entity_category=ENTITY_CATEGORY_DIAGNOSTIC
        ),
        cv.Optional(CONF_FRAMES_REJECTED): sensor.sensor_schema(
            accuracy_decimals=0,
            icon="mdi:alert-circle-outline",
            state_class=STATE_CLASS_TOTAL_INCREASING,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        cv.Optional(CONF_PADDING_ANOMALIES): sensor.sensor_schema(
            accuracy_decimals=0,
            icon="mdi:alert-outline",
            state_class=STATE_CLASS_TOTAL_INCREASING,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        # Rohwerte (9 Bit) beliebiger Adressen als Sensoren, zum Zuordnen ueber Verlaeufe in HA.
        # Veroeffentlicht wird nur bei Aenderung und nach zwei gleichen Werten. Kein throttle: das haelt Fehlwerte fest.
        cv.Optional(CONF_RAW): cv.ensure_list(
            sensor.sensor_schema(accuracy_decimals=0, state_class=STATE_CLASS_MEASUREMENT).extend(
                {cv.Required(CONF_ADDRESS): cv.hex_uint8_t}
            )
        ),
        # Zahlenformat: val(Adresse) = 255 - (9 Datenbits & 0xFF); Drehzahl = val(hi) * 256 + val(lo)
        cv.Optional(CONF_EXHAUST_RPM): sensor.sensor_schema(
            unit_of_measurement="rpm", accuracy_decimals=0, icon="mdi:fan", state_class=STATE_CLASS_MEASUREMENT
        ),
        cv.Optional(CONF_SUPPLY_RPM): sensor.sensor_schema(
            unit_of_measurement="rpm", accuracy_decimals=0, icon="mdi:fan", state_class=STATE_CLASS_MEASUREMENT
        ),
        cv.Optional(CONF_AIRFLOW_RAW): sensor.sensor_schema(accuracy_decimals=0, icon="mdi:air-filter"),
        # Bezugsdrehzahlen aus dem Filterabgleich P14, je Stufe; A9:AB = Zuluft, AD:AF = Abluft (hohe Konfidenz)
        cv.Optional(CONF_SUPPLY_RPM_REFERENCE): sensor.sensor_schema(
            unit_of_measurement="rpm", accuracy_decimals=0, icon="mdi:fan-alert", state_class=STATE_CLASS_MEASUREMENT
        ),
        cv.Optional(CONF_EXHAUST_RPM_REFERENCE): sensor.sensor_schema(
            unit_of_measurement="rpm", accuracy_decimals=0, icon="mdi:fan-alert", state_class=STATE_CLASS_MEASUREMENT
        ),
        cv.Exclusive(CONF_OUTDOOR_TEMP, "outdoor_temp"): TEMP_SCHEMA,  # 0xA6
        cv.Exclusive(CONF_SUPPLY_TEMP, "outdoor_temp"): TEMP_SCHEMA,   # alter Name, gleiche Adresse 0xA6
        cv.Optional(CONF_SUPPLY_AIR_TEMP): TEMP_SCHEMA,                # 0xAA, Kandidat Zuluft
        cv.Optional(CONF_EXHAUST_TEMP): TEMP_SCHEMA,
        cv.Optional(CONF_STAGE): sensor.sensor_schema(
            accuracy_decimals=0, icon="mdi:fan", state_class=STATE_CLASS_MEASUREMENT
        ),
        cv.Optional(CONF_SETPOINT): sensor.sensor_schema(
            unit_of_measurement="°C",
            accuracy_decimals=1,
            icon="mdi:thermometer",
            state_class=STATE_CLASS_MEASUREMENT,
        ),
        cv.Optional(CONF_EXHAUST_RAW): sensor.sensor_schema(
            accuracy_decimals=0, icon="mdi:thermometer-lines"
        ),
        cv.Optional(CONF_AUTO_MODE): binary_sensor.binary_sensor_schema(icon="mdi:fan-auto"),
        # Meldung "Abluftfilter wechseln" = 0xBC im Zyklus (hohe Konfidenz)
        cv.Optional(CONF_FILTER_WARNING): binary_sensor.binary_sensor_schema(
            icon="mdi:air-filter", device_class=DEVICE_CLASS_PROBLEM
        ),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)

    d0 = await cg.gpio_pin_expression(config[CONF_D0_PIN])
    d1 = await cg.gpio_pin_expression(config[CONF_D1_PIN])
    cg.add(var.set_d0_pin(d0))
    cg.add(var.set_d1_pin(d1))
    cg.add(var.set_log_frames(config[CONF_LOG_FRAMES]))
    cg.add(var.set_validate_d0(config[CONF_VALIDATE_D0]))
    cg.add(var.set_bus_timeout_ms(config[CONF_BUS_TIMEOUT]))
    if CONF_DIAGNOSTICS in config:
        cg.add(var.set_diagnostics_sensor(await text_sensor.new_text_sensor(config[CONF_DIAGNOSTICS])))
    if CONF_BUS_ACTIVE in config:
        cg.add(var.set_bus_active_sensor(await binary_sensor.new_binary_sensor(config[CONF_BUS_ACTIVE])))
    if CONF_FRAMES_REJECTED in config:
        cg.add(var.set_frames_rejected_sensor(await sensor.new_sensor(config[CONF_FRAMES_REJECTED])))
    if CONF_PADDING_ANOMALIES in config:
        cg.add(var.set_padding_anomalies_sensor(await sensor.new_sensor(config[CONF_PADDING_ANOMALIES])))

    for conf in config.get(CONF_RAW, []):
        cg.add(var.add_raw_sensor(conf[CONF_ADDRESS], await sensor.new_sensor(conf)))
    for key, setter in ((CONF_EXHAUST_RPM, var.set_exhaust_rpm_sensor), (CONF_SUPPLY_RPM, var.set_supply_rpm_sensor),
                        (CONF_AIRFLOW_RAW, var.set_airflow_raw_sensor), (CONF_SUPPLY_TEMP, var.set_outdoor_temp_sensor),
                        (CONF_OUTDOOR_TEMP, var.set_outdoor_temp_sensor), (CONF_SUPPLY_AIR_TEMP, var.set_supply_air_temp_sensor),
                        (CONF_EXHAUST_TEMP, var.set_exhaust_temp_sensor),
                        (CONF_SUPPLY_RPM_REFERENCE, var.set_supply_rpm_reference_sensor),
                        (CONF_EXHAUST_RPM_REFERENCE, var.set_exhaust_rpm_reference_sensor)):
        if key in config:
            cg.add(setter(await sensor.new_sensor(config[key])))
    if CONF_STAGE in config:
        cg.add(var.set_stage_sensor(await sensor.new_sensor(config[CONF_STAGE])))
    if CONF_SETPOINT in config:
        cg.add(var.set_setpoint_sensor(await sensor.new_sensor(config[CONF_SETPOINT])))
    if CONF_EXHAUST_RAW in config:
        cg.add(var.set_exhaust_raw_sensor(await sensor.new_sensor(config[CONF_EXHAUST_RAW])))
    if CONF_AUTO_MODE in config:
        cg.add(var.set_auto_mode_sensor(await binary_sensor.new_binary_sensor(config[CONF_AUTO_MODE])))
    if CONF_FILTER_WARNING in config:
        cg.add(
            var.set_filter_warning_sensor(
                await binary_sensor.new_binary_sensor(config[CONF_FILTER_WARNING])
            )
        )
