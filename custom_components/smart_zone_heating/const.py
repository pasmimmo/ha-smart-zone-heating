"""Constants for Smart Zone Heating integration."""
from __future__ import annotations

from enum import StrEnum

DOMAIN = "smart_zone_heating"
INTEGRATION_VERSION = "2.2.1"

CONF_SYSTEM_NAME = "system_name"
CONF_HEATER_ENTITY = "heater_entity"
CONF_MASTER_ENABLED = "master_enabled"
CONF_EXCLUSIVE_CONTROL = "exclusive_control"
CONF_COLD_TOLERANCE = "cold_tolerance"
CONF_HOT_TOLERANCE = "hot_tolerance"
CONF_LOOKAHEAD_ENABLED = "lookahead_enabled"
CONF_MANUAL_OVERRIDE_MINUTES = "manual_override_minutes"
CONF_ZONE_COUNT = "zone_count"
CONF_ZONES = "zones"

CONF_ZONE_ID = "zone_id"
CONF_ZONE_NAME = "zone_name"
CONF_VALVE_ENTITY = "valve_entity"
CONF_TEMP_SENSOR = "temp_sensor"
CONF_TARGET_TEMP = "target_temp"

CONF_PRESETS = "presets"
CONF_PRESET_ID = "preset_id"
CONF_PRESET_NAME = "name"
CONF_PRESET_TEMP = "temp"
CONF_PRESET_COUNT = "preset_count"
CONF_TEMP_AWAY = "temp_away"

# Per-zone schedule & window settings
CONF_ZONE_SCHEDULE_ENABLED = "zone_schedule_enabled"
CONF_WEEKLY_SCHEDULE = "weekly_schedule"
CONF_WINDOW_ENABLED = "window_enabled"
CONF_WINDOW_SENSORS = "window_sensors"
CONF_WINDOW_DELAY_MINUTES = "window_delay_minutes"

# Weekly schedule matrix configuration
CONF_SCHEDULE_ENABLED = "schedule_enabled"

# Cooldown / Heat dissipation settings
CONF_COOLDOWN_ENABLED = "cooldown_enabled"
CONF_COOLDOWN_MINUTES = "cooldown_minutes"
CONF_COOLDOWN_ZONE_ID = "cooldown_zone_id"
CONF_USE_POWER_SENSOR = "use_power_sensor"

# Generator lifecycle estimation (Watt) & Manual ignition settings
CONF_POWER_SENSOR = "power_sensor"
CONF_POWER_THRESHOLD_WATT = "power_threshold_watt"
CONF_POWER_GRACE_SECONDS = "power_grace_seconds"
CONF_MANUAL_SAFETY_ENABLED = "manual_safety_enabled"
CONF_USE_SEPARATE_MANUAL_ZONE = "use_separate_manual_zone"
CONF_MANUAL_SAFETY_ZONE_ID = "manual_safety_zone_id"

# Notification settings
CONF_NOTIFY_SERVICE = "notify_service"
CONF_NOTIFY_LEVEL = "notify_level"
CONF_NOTIFY_REPEAT_ENABLED = "notify_repeat_enabled"
CONF_NOTIFY_ERROR_REPEAT_MINUTES = "notify_error_repeat_minutes"
CONF_NOTIFY_WARNING_REPEAT_MINUTES = "notify_warning_repeat_minutes"

NOTIFY_LEVEL_OFF = "off"
NOTIFY_LEVEL_ERROR = "error"
NOTIFY_LEVEL_WARNING = "warning"
NOTIFY_LEVEL_INFO = "info"
NOTIFY_LEVEL_DEBUG = "debug"
NOTIFY_LEVELS = [
    NOTIFY_LEVEL_OFF,
    NOTIFY_LEVEL_ERROR,
    NOTIFY_LEVEL_WARNING,
    NOTIFY_LEVEL_INFO,
    NOTIFY_LEVEL_DEBUG,
]

# Global dynamic preset identifiers & weekly schedule constants
MIN_PRESETS = 1
MAX_PRESETS = 10
DEFAULT_PRESET_COUNT = 3

PRESET_AWAY = "away"
WEEKLY_PRESET_OFF = "off"
WEEKDAYS: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEKLY_SLOTS_PER_DAY = 48

DEFAULT_PRESET_SPECS: tuple[tuple[str, str, float], ...] = (
    ("preset_1", "Comfort", 20.5),
    ("preset_2", "Eco", 19.0),
    ("preset_3", "Notte", 18.0),
)

PRESET_COLOR_PALETTE: tuple[tuple[str, str], ...] = (
    ("#c2520e", "#ffffff"),
    ("#1c754d", "#ffffff"),
    ("#2f436e", "#ffffff"),
    ("#8b2f5d", "#ffffff"),
    ("#00788c", "#ffffff"),
    ("#6d4c9f", "#ffffff"),
    ("#a86500", "#ffffff"),
    ("#0b6bcb", "#ffffff"),
    ("#2c7a4b", "#ffffff"),
    ("#9c3d28", "#ffffff"),
)

DEFAULT_COLD_TOLERANCE = 0.3
DEFAULT_HOT_TOLERANCE = 0.3
DEFAULT_LOOKAHEAD_ENABLED = True
LOOKAHEAD_WINDOW_MINUTES = 60
DEFAULT_MANUAL_OVERRIDE_MINUTES = 180
TEMP_SENSOR_UNAVAILABLE_GRACE_SECONDS = 5
DEFAULT_TEMP_AWAY = 16.0
DEFAULT_WINDOW_DELAY_MINUTES = 30
DEFAULT_COOLDOWN_MINUTES = 60
DEFAULT_POWER_THRESHOLD_WATT = 10.0
DEFAULT_POWER_GRACE_SECONDS = 15
DEFAULT_NOTIFY_LEVEL = NOTIFY_LEVEL_WARNING
DEFAULT_NOTIFY_REPEAT_ENABLED = True
DEFAULT_NOTIFY_ERROR_REPEAT_MINUTES = 10
DEFAULT_NOTIFY_WARNING_REPEAT_MINUTES = 30

STATE_IDLE = "Inattivo"
STATE_DISABLED = "Impianto disabilitato"


class GeneratorPhase(StrEnum):
    """Estimated lifecycle phase of the heat generator."""

    OFF = "off"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING_COOLDOWN = "stopping_cooldown"
    MANUAL_OVERRIDE = "manual_override"


GENERATOR_PHASE_LABELS: dict[GeneratorPhase, str] = {
    GeneratorPhase.OFF: "Spento",
    GeneratorPhase.STARTING: "In avvio",
    GeneratorPhase.RUNNING: "In funzione",
    GeneratorPhase.STOPPING_COOLDOWN: "Smaltimento calore",
    GeneratorPhase.MANUAL_OVERRIDE: "Acceso manualmente",
}
