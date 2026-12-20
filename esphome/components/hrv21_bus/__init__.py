"""ESPHome-Komponente fuer den Bedienteil-Bus der Buderus Logavent HRV21 (nur lesen)."""
import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import pins
from esphome.components import binary_sensor, sensor
from esphome.const import CONF_ID, STATE_CLASS_MEASUREMENT

CODEOWNERS = []
AUTO_LOAD = ["sensor", "binary_sensor"]

hrv21_bus_ns = cg.esphome_ns.namespace("hrv21_bus")
Hrv21Bus = hrv21_bus_ns.class_("Hrv21Bus", cg.Component)

CONF_D0_PIN = "d0_pin"
CONF_D1_PIN = "d1_pin"
CONF_LOG_FRAMES = "log_frames"
CONF_STAGE = "stage"
CONF_SETPOINT = "setpoint"
CONF_EXHAUST_RAW = "exhaust_raw"
CONF_FILTER_WARNING = "filter_warning"

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(Hrv21Bus),
        cv.Required(CONF_D0_PIN): pins.internal_gpio_input_pin_schema,
        cv.Required(CONF_D1_PIN): pins.internal_gpio_input_pin_schema,
        cv.Optional(CONF_LOG_FRAMES, default=False): cv.boolean,
        cv.Optional(CONF_STAGE): sensor.sensor_schema(
            accuracy_decimals=0, icon="mdi:fan", state_class=STATE_CLASS_MEASUREMENT
        ),
        cv.Optional(CONF_SETPOINT): sensor.sensor_schema(
            unit_of_measurement="°C",
            accuracy_decimals=0,
            icon="mdi:thermometer",
            state_class=STATE_CLASS_MEASUREMENT,
        ),
        cv.Optional(CONF_EXHAUST_RAW): sensor.sensor_schema(
            accuracy_decimals=0, icon="mdi:thermometer-lines"
        ),
        cv.Optional(CONF_FILTER_WARNING): binary_sensor.binary_sensor_schema(
            icon="mdi:air-filter"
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

    if CONF_STAGE in config:
        cg.add(var.set_stage_sensor(await sensor.new_sensor(config[CONF_STAGE])))
    if CONF_SETPOINT in config:
        cg.add(var.set_setpoint_sensor(await sensor.new_sensor(config[CONF_SETPOINT])))
    if CONF_EXHAUST_RAW in config:
        cg.add(var.set_exhaust_raw_sensor(await sensor.new_sensor(config[CONF_EXHAUST_RAW])))
    if CONF_FILTER_WARNING in config:
        cg.add(
            var.set_filter_warning_sensor(
                await binary_sensor.new_binary_sensor(config[CONF_FILTER_WARNING])
            )
        )
