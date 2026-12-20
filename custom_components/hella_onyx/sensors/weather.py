"""The ONYX weather sensors."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    LIGHT_LUX,
    PERCENTAGE,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)

from .onyx_entity import OnyxEntity

# ONYX reports temperature in tenths of a degree Celsius
TEMPERATURE_DIVISOR = 10
# ONYX reports air pressure in Pascals; convert to hPa
AIR_PRESSURE_DIVISOR = 100
# ONYX reports wind speed in mm/s; convert to m/s
WIND_SPEED_DIVISOR = 1000


class OnyxSensorWeatherHumidity(OnyxEntity, SensorEntity):
    """ONYX Weather Humidity Sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def name(self) -> str:
        """Return the display name of the sensor."""
        return f"{self._name} Humidity"

    @property
    def unique_id(self) -> str:
        """Return the unique id of the sensor."""
        return f"{self._uuid}/Humidity"

    @property
    def icon(self) -> str:
        """Icon to use in the frontend, if any."""
        return "mdi:water-percent"

    @property
    def device_class(self) -> str | None:
        """Return the class of this device, from component device class."""
        return SensorDeviceClass.HUMIDITY

    @property
    def suggested_display_precision(self) -> int:
        """Return the native number of decimal digits for display."""
        return 0

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the native unit of this measurement."""
        return PERCENTAGE

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self._numeric_value("humidity")


class OnyxSensorWeatherTemperature(OnyxEntity, SensorEntity):
    """ONYX Weather Temperature Sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def name(self) -> str:
        """Return the display name of the sensor."""
        return f"{self._name} Temperature"

    @property
    def unique_id(self) -> str:
        """Return the unique id of the sensor."""
        return f"{self._uuid}/Temperature"

    @property
    def icon(self) -> str:
        """Icon to use in the frontend, if any."""
        return "mdi:thermometer"

    @property
    def device_class(self) -> str | None:
        """Return the class of this device, from component device class."""
        return SensorDeviceClass.TEMPERATURE

    @property
    def suggested_display_precision(self) -> int:
        """Return the native number of decimal digits for display."""
        return 1

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the native unit of this measurement."""
        return UnitOfTemperature.CELSIUS

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self._numeric_value("temperature", TEMPERATURE_DIVISOR)


class OnyxSensorWeatherAirPressure(OnyxEntity, SensorEntity):
    """ONYX Weather Air Pressure Sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def name(self) -> str:
        """Return the display name of the sensor."""
        return f"{self._name} Air Pressure"

    @property
    def unique_id(self) -> str:
        """Return the unique id of the sensor."""
        return f"{self._uuid}/AirPressure"

    @property
    def icon(self) -> str:
        """Icon to use in the frontend, if any."""
        return "mdi:gauge"

    @property
    def device_class(self) -> str | None:
        """Return the class of this device, from component device class."""
        return SensorDeviceClass.ATMOSPHERIC_PRESSURE

    @property
    def suggested_display_precision(self) -> int:
        """Return the native number of decimal digits for display."""
        return 1

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the native unit of this measurement."""
        return UnitOfPressure.HPA

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self._numeric_value("air_pressure", AIR_PRESSURE_DIVISOR)


class OnyxSensorWeatherWindPeak(OnyxEntity, SensorEntity):
    """ONYX Weather Wind Peak Sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def name(self) -> str:
        """Return the display name of the sensor."""
        return f"{self._name} Wind Peak"

    @property
    def unique_id(self) -> str:
        """Return the unique id of the sensor."""
        return f"{self._uuid}/WindPeak"

    @property
    def icon(self) -> str:
        """Icon to use in the frontend, if any."""
        return "mdi:weather-windy"

    @property
    def device_class(self) -> str | None:
        """Return the class of this device, from component device class."""
        return SensorDeviceClass.WIND_SPEED

    @property
    def suggested_display_precision(self) -> int:
        """Return the native number of decimal digits for display."""
        return 1

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the native unit of this measurement."""
        return UnitOfSpeed.METERS_PER_SECOND

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self._numeric_value("wind_peak", WIND_SPEED_DIVISOR)


class OnyxSensorWeatherSunBrightness(OnyxEntity, SensorEntity):
    """ONYX Sun Brightness Sensor (current value, reported by sun tags)."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def name(self) -> str:
        """Return the display name of the sensor."""
        return f"{self._name} Sun Brightness"

    @property
    def unique_id(self) -> str:
        """Return the unique id of the sensor."""
        return f"{self._uuid}/SunBrightness"

    @property
    def icon(self) -> str:
        """Icon to use in the frontend, if any."""
        return "mdi:white-balance-sunny"

    @property
    def device_class(self) -> str | None:
        """Return the class of this device, from component device class."""
        return SensorDeviceClass.ILLUMINANCE

    @property
    def suggested_display_precision(self) -> int:
        """Return the native number of decimal digits for display."""
        return 0

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the native unit of this measurement."""
        return LIGHT_LUX

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self._numeric_value("sun_brightness")


class OnyxSensorWeatherSunBrightnessPeak(OnyxEntity, SensorEntity):
    """ONYX Weather Sun Brightness Peak Sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def name(self) -> str:
        """Return the display name of the sensor."""
        return f"{self._name} Sun Brightness Peak"

    @property
    def unique_id(self) -> str:
        """Return the unique id of the sensor."""
        return f"{self._uuid}/SunBrightnessPeak"

    @property
    def icon(self) -> str:
        """Icon to use in the frontend, if any."""
        return "mdi:weather-sunset-up"

    @property
    def device_class(self) -> str | None:
        """Return the class of this device, from component device class."""
        return SensorDeviceClass.ILLUMINANCE

    @property
    def suggested_display_precision(self) -> int:
        """Return the native number of decimal digits for display."""
        return 0

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the native unit of this measurement."""
        return LIGHT_LUX

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self._numeric_value("sun_brightness_peak")


class OnyxSensorWeatherSunBrightnessSink(OnyxEntity, SensorEntity):
    """ONYX Weather Sun Brightness Sink Sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def name(self) -> str:
        """Return the display name of the sensor."""
        return f"{self._name} Sun Brightness Sink"

    @property
    def unique_id(self) -> str:
        """Return the unique id of the sensor."""
        return f"{self._uuid}/SunBrightnessSink"

    @property
    def icon(self) -> str:
        """Icon to use in the frontend, if any."""
        return "mdi:weather-sunset-down"

    @property
    def device_class(self) -> str | None:
        """Return the class of this device, from component device class."""
        return SensorDeviceClass.ILLUMINANCE

    @property
    def suggested_display_precision(self) -> int:
        """Return the native number of decimal digits for display."""
        return 0

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the native unit of this measurement."""
        return LIGHT_LUX

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self._numeric_value("sun_brightness_sink")


class OnyxSensorWeatherWindSpeed(OnyxEntity, SensorEntity):
    """ONYX Weather Wind Speed Sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def name(self) -> str:
        """Return the display name of the sensor."""
        return f"{self._name} Wind Speed"

    @property
    def unique_id(self) -> str:
        """Return the unique id of the sensor."""
        return f"{self._uuid}/WindSpeed"

    @property
    def icon(self) -> str:
        """Icon to use in the frontend, if any."""
        return "mdi:weather-windy"

    @property
    def device_class(self) -> str | None:
        """Return the class of this device, from component device class."""
        return SensorDeviceClass.WIND_SPEED

    @property
    def suggested_display_precision(self) -> int:
        """Return the native number of decimal digits for display."""
        return 1

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the native unit of this measurement."""
        return UnitOfSpeed.METERS_PER_SECOND

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self._numeric_value("wind_speed", WIND_SPEED_DIVISOR)
