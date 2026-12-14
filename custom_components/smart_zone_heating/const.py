"""Constants for Smart Zone Heating integration."""
from __future__ import annotations

from enum import StrEnum

DOMAIN = "smart_zone_heating"
INTEGRATION_VERSION = "2.0.0"

CONF_SYSTEM_NAME = "system_name"
CONF_HEATER_ENTITY = "heater_entity"
CONF_MASTER_ENABLED = "master_enabled"
CONF_EXCLUSIVE_CONTROL = "exclusive_control"
CONF_COLD_TOLERANCE = "cold_tolerance"
CONF_HOT_TOLERANCE = "hot_tolerance"
CONF_LOOKAHEAD_ENABLED = "lookahead_enabled"
CONF_ZONE_COUNT = "zone_count"
CONF_ZONES = "zones"

CONF_ZONE_ID = "zone_id"
CONF_ZONE_NAME = "zone_name"
CONF_VALVE_ENTITY = "valve_entity"
CONF_TEMP_SENSOR = "temp_sensor"
CONF_TARGET_TEMP = "target_temp"

CONF_TEMP_SLOT_1 = "temp_slot_1"
CONF_TEMP_SLOT_2 = "temp_slot_2"
CONF_TEMP_SLOT_3 = "temp_slot_3"
CONF_TEMP_SLOT_4 = "temp_slot_4"
CONF_TEMP_AWAY = "temp_away"

# Legacy migration keys
CONF_HYSTERESIS = "hysteresis"
CONF_SMART_MANAGEMENT_ENABLED = "smart_management_enabled"
CONF_TEMP_DAY = "temp_day"
CONF_TEMP_MORNING = "temp_morning"
CONF_TEMP_AFTERNOON = "temp_afternoon"
CONF_TEMP_EVENING = "temp_evening"
CONF_TEMP_NIGHT = "temp_night"

# Per-zone schedule & window settings
CONF_ZONE_SCHEDULE_ENABLED = "zone_schedule_enabled"
CONF_WEEKLY_SCHEDULE = "weekly_schedule"
CONF_WINDOW_ENABLED = "window_enabled"
CONF_WINDOW_SENSORS = "window_sensors"
CONF_WINDOW_DELAY_MINUTES = "window_delay_minutes"

# Schedule settings (4 customizable named slots)
CONF_SCHEDULE_ENABLED = "schedule_enabled"
CONF_SLOT_1_ENABLED = "slot_1_enabled"
CONF_SLOT_2_ENABLED = "slot_2_enabled"
CONF_SLOT_3_ENABLED = "slot_3_enabled"
CONF_SLOT_4_ENABLED = "slot_4_enabled"
CONF_SLOT_1_NAME = "slot_1_name"
CONF_SLOT_2_NAME = "slot_2_name"
CONF_SLOT_3_NAME = "slot_3_name"
CONF_SLOT_4_NAME = "slot_4_name"
CONF_SLOT_1_START_TIME = "slot_1_start_time"
CONF_SLOT_2_START_TIME = "slot_2_start_time"
CONF_SLOT_3_START_TIME = "slot_3_start_time"
CONF_SLOT_4_START_TIME = "slot_4_start_time"

# Legacy schedule migration keys
CONF_SLOT_MORNING_ENABLED = "slot_morning_enabled"
CONF_SLOT_AFTERNOON_ENABLED = "slot_afternoon_enabled"
CONF_SLOT_EVENING_ENABLED = "slot_evening_enabled"
CONF_SLOT_NIGHT_ENABLED = "slot_night_enabled"
CONF_DAY_START_TIME = "day_start_time"
CONF_MORNING_START_TIME = "morning_start_time"
CONF_AFTERNOON_START_TIME = "afternoon_start_time"
CONF_EVENING_START_TIME = "evening_start_time"
CONF_NIGHT_START_TIME = "night_start_time"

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

# Preset / slot identifiers
SLOT_1 = "slot_1"
SLOT_2 = "slot_2"
SLOT_3 = "slot_3"
SLOT_4 = "slot_4"
PRESET_AWAY = "away"
PRESET_DAY = "day"  # Legacy migration alias
WEEKLY_PRESET_OFF = "off"

SCHEDULE_SLOTS: tuple[str, ...] = (SLOT_1, SLOT_2, SLOT_3, SLOT_4)
WEEKDAYS: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEKLY_SLOTS_PER_DAY = 48
VALID_WEEKLY_VALUES: tuple[str, ...] = (*SCHEDULE_SLOTS, PRESET_AWAY, WEEKLY_PRESET_OFF)

LEGACY_SLOT_MAP: dict[str, str] = {
    "day": SLOT_1,
    "morning": SLOT_1,
    "afternoon": SLOT_2,
    "evening": SLOT_3,
    "night": SLOT_4,
}

SLOT_ENABLE_KEYS: dict[str, str] = {
    SLOT_1: CONF_SLOT_1_ENABLED,
    SLOT_2: CONF_SLOT_2_ENABLED,
    SLOT_3: CONF_SLOT_3_ENABLED,
    SLOT_4: CONF_SLOT_4_ENABLED,
}

SLOT_LEGACY_ENABLE_KEYS: dict[str, str] = {
    SLOT_1: CONF_SLOT_MORNING_ENABLED,
    SLOT_2: CONF_SLOT_AFTERNOON_ENABLED,
    SLOT_3: CONF_SLOT_EVENING_ENABLED,
    SLOT_4: CONF_SLOT_NIGHT_ENABLED,
}

SLOT_NAME_KEYS: dict[str, str] = {
    SLOT_1: CONF_SLOT_1_NAME,
    SLOT_2: CONF_SLOT_2_NAME,
    SLOT_3: CONF_SLOT_3_NAME,
    SLOT_4: CONF_SLOT_4_NAME,
}

SLOT_TIME_KEYS: dict[str, str] = {
    SLOT_1: CONF_SLOT_1_START_TIME,
    SLOT_2: CONF_SLOT_2_START_TIME,
    SLOT_3: CONF_SLOT_3_START_TIME,
    SLOT_4: CONF_SLOT_4_START_TIME,
}

SLOT_LEGACY_TIME_KEYS: dict[str, tuple[str, ...]] = {
    SLOT_1: (CONF_MORNING_START_TIME, CONF_DAY_START_TIME),
    SLOT_2: (CONF_AFTERNOON_START_TIME,),
    SLOT_3: (CONF_EVENING_START_TIME,),
    SLOT_4: (CONF_NIGHT_START_TIME,),
}

SLOT_TEMP_KEYS: dict[str, str] = {
    SLOT_1: CONF_TEMP_SLOT_1,
    SLOT_2: CONF_TEMP_SLOT_2,
    SLOT_3: CONF_TEMP_SLOT_3,
    SLOT_4: CONF_TEMP_SLOT_4,
}

SLOT_LEGACY_TEMP_KEYS: dict[str, tuple[str, ...]] = {
    SLOT_1: (CONF_TEMP_MORNING, CONF_TEMP_DAY),
    SLOT_2: (CONF_TEMP_AFTERNOON, CONF_TEMP_DAY),
    SLOT_3: (CONF_TEMP_EVENING, CONF_TEMP_DAY),
    SLOT_4: (CONF_TEMP_NIGHT,),
}

DEFAULT_SLOT_NAMES: dict[str, str] = {
    SLOT_1: "Fascia 1",
    SLOT_2: "Fascia 2",
    SLOT_3: "Fascia 3",
    SLOT_4: "Fascia 4",
}

DEFAULT_SLOT_TIMES: dict[str, str] = {
    SLOT_1: "07:00:00",
    SLOT_2: "13:00:00",
    SLOT_3: "18:00:00",
    SLOT_4: "22:00:00",
}

DEFAULT_SLOT_TEMPS: dict[str, float] = {
    SLOT_1: 20.5,
    SLOT_2: 20.5,
    SLOT_3: 21.0,
    SLOT_4: 18.0,
}

DEFAULT_HYSTERESIS = 0.3  # Legacy migration default
DEFAULT_COLD_TOLERANCE = 0.3
DEFAULT_HOT_TOLERANCE = 0.3
DEFAULT_LOOKAHEAD_ENABLED = True
LOOKAHEAD_WINDOW_MINUTES = 60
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
