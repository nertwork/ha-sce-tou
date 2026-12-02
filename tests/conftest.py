"""Pytest configuration and Home Assistant lightweight fallback stubs for local testing."""

from __future__ import annotations

import sys
import types
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo


def _install_ha_stubs_if_missing() -> None:
    try:
        import homeassistant  # noqa: F401
        return
    except ImportError:
        pass

    ha_mod = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha_mod

    # homeassistant.const
    const_mod = types.ModuleType("homeassistant.const")

    class Platform:
        SENSOR = "sensor"
        BINARY_SENSOR = "binary_sensor"

    class EntityCategory:
        CONFIG = "config"
        DIAGNOSTIC = "diagnostic"

    const_mod.Platform = Platform
    const_mod.EntityCategory = EntityCategory
    sys.modules["homeassistant.const"] = const_mod

    # homeassistant.core
    core_mod = types.ModuleType("homeassistant.core")

    @dataclass
    class State:
        entity_id: str
        state: str
        attributes: dict[str, Any] = field(default_factory=dict)

    class StateMachine:
        def __init__(self) -> None:
            self._states: dict[str, State] = {}

        def get(self, entity_id: str) -> State | None:
            return self._states.get(entity_id)

        def async_set(
            self, entity_id: str, new_state: str, attributes: dict[str, Any] | None = None
        ) -> None:
            self._states[entity_id] = State(
                entity_id=entity_id, state=str(new_state), attributes=attributes or {}
            )

    class ConfigEntriesManager:
        def __init__(self) -> None:
            self.forwarded: list[tuple[Any, list[Any]]] = []
            self.unloaded: list[tuple[Any, list[Any]]] = []
            self.reloaded: list[str] = []

        async def async_forward_entry_setups(self, entry: Any, platforms: list[Any]) -> None:
            self.forwarded.append((entry, list(platforms)))

        async def async_unload_platforms(self, entry: Any, platforms: list[Any]) -> bool:
            self.unloaded.append((entry, list(platforms)))
            return True

        async def async_reload(self, entry_id: str) -> None:
            self.reloaded.append(entry_id)

    class HomeAssistant:
        def __init__(self) -> None:
            self.data: dict[str, Any] = {}
            self.states = StateMachine()
            self.config_entries = ConfigEntriesManager()

    def callback(func: Any) -> Any:
        return func

    core_mod.HomeAssistant = HomeAssistant
    core_mod.State = State
    core_mod.callback = callback
    sys.modules["homeassistant.core"] = core_mod

    # homeassistant.config_entries
    ce_mod = types.ModuleType("homeassistant.config_entries")

    @dataclass
    class ConfigEntry:
        entry_id: str = "test_entry_1"
        domain: str = "sce_tou"
        title: str = "SCE TOU-D-5-8PM (Region 9)"
        data: dict[str, Any] = field(default_factory=dict)
        options: dict[str, Any] = field(default_factory=dict)
        unique_id: str | None = None
        runtime_data: Any = None
        _unload_callbacks: list[Any] = field(default_factory=list)
        _update_listeners: list[Any] = field(default_factory=list)

        def async_on_unload(self, func: Any) -> None:
            self._unload_callbacks.append(func)

        def add_update_listener(self, listener: Any) -> Any:
            self._update_listeners.append(listener)
            return lambda: None

    class _BaseFlow:
        def __init__(self) -> None:
            self._unique_id: str | None = None
            self._configured_unique_ids: set[str] = set()

        async def async_set_unique_id(self, unique_id: str | None) -> None:
            self._unique_id = unique_id

        def _abort_if_unique_id_configured(self) -> None:
            if self._unique_id and self._unique_id in self._configured_unique_ids:
                raise AbortFlow("already_configured")

        def async_show_form(
            self,
            *,
            step_id: str,
            data_schema: Any = None,
            errors: dict[str, str] | None = None,
        ) -> dict[str, Any]:
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
            }

        def async_create_entry(
            self, *, title: str, data: dict[str, Any]
        ) -> dict[str, Any]:
            return {
                "type": "create_entry",
                "title": title,
                "data": data,
            }

    class ConfigFlow(_BaseFlow):
        def __init_subclass__(cls, domain: str | None = None, **kwargs: Any) -> None:
            super().__init_subclass__(**kwargs)
            cls.domain = domain

    class OptionsFlow(_BaseFlow):
        config_entry: ConfigEntry

    class AbortFlow(Exception):
        def __init__(self, reason: str) -> None:
            super().__init__(reason)
            self.reason = reason

    ce_mod.ConfigEntry = ConfigEntry
    ce_mod.ConfigFlow = ConfigFlow
    ce_mod.OptionsFlow = OptionsFlow
    ce_mod.AbortFlow = AbortFlow
    sys.modules["homeassistant.config_entries"] = ce_mod

    # homeassistant.data_entry_flow
    def_mod = types.ModuleType("homeassistant.data_entry_flow")
    def_mod.FlowResult = dict
    sys.modules["homeassistant.data_entry_flow"] = def_mod

    # homeassistant.util.dt
    util_mod = types.ModuleType("homeassistant.util")
    dt_mod = types.ModuleType("homeassistant.util.dt")
    _DEFAULT_TZ = ZoneInfo("America/Los_Angeles")
    _NOW_OVERRIDE: list[datetime | None] = [None]

    def utcnow() -> datetime:
        if _NOW_OVERRIDE[0] is not None:
            return _NOW_OVERRIDE[0].astimezone(timezone.utc)
        return datetime.now(timezone.utc)

    def as_local(dt_val: datetime) -> datetime:
        return dt_val.astimezone(_DEFAULT_TZ)

    dt_mod.utcnow = utcnow
    dt_mod.as_local = as_local
    dt_mod._NOW_OVERRIDE = _NOW_OVERRIDE  # test hook
    util_mod.dt = dt_mod
    sys.modules["homeassistant.util"] = util_mod
    sys.modules["homeassistant.util.dt"] = dt_mod

    # homeassistant.helpers
    helpers_mod = types.ModuleType("homeassistant.helpers")
    sys.modules["homeassistant.helpers"] = helpers_mod

    # homeassistant.helpers.selector
    sel_mod = types.ModuleType("homeassistant.helpers.selector")

    class SelectSelectorMode:
        DROPDOWN = "dropdown"

    class NumberSelectorMode:
        BOX = "box"

    @dataclass
    class SelectSelectorConfig:
        options: list[Any]
        mode: str = "dropdown"

    class SelectSelector:
        def __init__(self, config: SelectSelectorConfig) -> None:
            self.config = config

        def __call__(self, value: Any) -> Any:
            return value

    @dataclass
    class NumberSelectorConfig:
        min: int | float = 0
        max: int | float = 100
        step: int | float = 1
        mode: str = "box"

    class NumberSelector:
        def __init__(self, config: NumberSelectorConfig) -> None:
            self.config = config

        def __call__(self, value: Any) -> Any:
            return value

    @dataclass
    class EntitySelectorConfig:
        domain: str | None = None

    class EntitySelector:
        def __init__(self, config: EntitySelectorConfig) -> None:
            self.config = config

        def __call__(self, value: Any) -> Any:
            return value

    sel_mod.SelectSelectorMode = SelectSelectorMode
    sel_mod.NumberSelectorMode = NumberSelectorMode
    sel_mod.SelectSelectorConfig = SelectSelectorConfig
    sel_mod.SelectSelector = SelectSelector
    sel_mod.NumberSelectorConfig = NumberSelectorConfig
    sel_mod.NumberSelector = NumberSelector
    sel_mod.EntitySelectorConfig = EntitySelectorConfig
    sel_mod.EntitySelector = EntitySelector
    sys.modules["homeassistant.helpers.selector"] = sel_mod

    # homeassistant.helpers.aiohttp_client
    aio_mod = types.ModuleType("homeassistant.helpers.aiohttp_client")
    _SESSION_OVERRIDE: list[Any] = [None]

    def async_get_clientsession(hass: Any) -> Any:
        return _SESSION_OVERRIDE[0]

    aio_mod.async_get_clientsession = async_get_clientsession
    aio_mod._SESSION_OVERRIDE = _SESSION_OVERRIDE
    sys.modules["homeassistant.helpers.aiohttp_client"] = aio_mod

    # homeassistant.helpers.device_registry
    dr_mod = types.ModuleType("homeassistant.helpers.device_registry")

    class DeviceEntryType:
        SERVICE = "service"

    @dataclass
    class DeviceInfo:
        entry_type: str | None = None
        identifiers: set[tuple[str, str]] = field(default_factory=set)
        name: str | None = None
        manufacturer: str | None = None
        model: str | None = None
        sw_version: str | None = None

    dr_mod.DeviceEntryType = DeviceEntryType
    dr_mod.DeviceInfo = DeviceInfo
    sys.modules["homeassistant.helpers.device_registry"] = dr_mod

    # homeassistant.helpers.entity_platform
    ep_mod = types.ModuleType("homeassistant.helpers.entity_platform")
    ep_mod.AddEntitiesCallback = Any
    sys.modules["homeassistant.helpers.entity_platform"] = ep_mod

    # homeassistant.helpers.update_coordinator
    uc_mod = types.ModuleType("homeassistant.helpers.update_coordinator")

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator:
        def __class_getitem__(cls, item: Any) -> Any:
            return cls

        def __init__(
            self,
            hass: HomeAssistant,
            logger: Any,
            *,
            name: str,
            update_interval: timedelta | None = None,
        ) -> None:
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.data: Any = None

        async def _async_update_data(self) -> Any:
            raise NotImplementedError

        async def async_config_entry_first_refresh(self) -> None:
            self.data = await self._async_update_data()

        async def async_refresh(self) -> None:
            self.data = await self._async_update_data()

    class CoordinatorEntity:
        def __class_getitem__(cls, item: Any) -> Any:
            return cls

        def __init__(self, coordinator: DataUpdateCoordinator) -> None:
            self.coordinator = coordinator

    uc_mod.DataUpdateCoordinator = DataUpdateCoordinator
    uc_mod.CoordinatorEntity = CoordinatorEntity
    uc_mod.UpdateFailed = UpdateFailed
    sys.modules["homeassistant.helpers.update_coordinator"] = uc_mod

    # homeassistant.components.sensor / binary_sensor
    comp_mod = types.ModuleType("homeassistant.components")
    sys.modules["homeassistant.components"] = comp_mod

    sensor_mod = types.ModuleType("homeassistant.components.sensor")

    class SensorDeviceClass:
        TIMESTAMP = "timestamp"
        MONETARY = "monetary"

    class SensorStateClass:
        MEASUREMENT = "measurement"
        TOTAL = "total"

    @dataclass(frozen=True, kw_only=True)
    class SensorEntityDescription:
        key: str
        translation_key: str | None = None
        name: str | None = None
        native_unit_of_measurement: str | None = None
        device_class: str | None = None
        state_class: str | None = None
        suggested_display_precision: int | None = None
        icon: str | None = None

    class SensorEntity:
        @property
        def unique_id(self) -> str | None:
            return getattr(self, "_attr_unique_id", None)

        @property
        def device_info(self) -> Any:
            return getattr(self, "_attr_device_info", None)

    sensor_mod.SensorDeviceClass = SensorDeviceClass
    sensor_mod.SensorStateClass = SensorStateClass
    sensor_mod.SensorEntityDescription = SensorEntityDescription
    sensor_mod.SensorEntity = SensorEntity
    sys.modules["homeassistant.components.sensor"] = sensor_mod

    bs_mod = types.ModuleType("homeassistant.components.binary_sensor")

    class BinarySensorDeviceClass:
        PROBLEM = "problem"

    @dataclass(frozen=True, kw_only=True)
    class BinarySensorEntityDescription:
        key: str
        translation_key: str | None = None
        name: str | None = None
        device_class: str | None = None
        entity_category: str | None = None
        icon: str | None = None

    class BinarySensorEntity:
        @property
        def unique_id(self) -> str | None:
            return getattr(self, "_attr_unique_id", None)

        @property
        def device_info(self) -> Any:
            return getattr(self, "_attr_device_info", None)

    bs_mod.BinarySensorDeviceClass = BinarySensorDeviceClass
    bs_mod.BinarySensorEntityDescription = BinarySensorEntityDescription
    bs_mod.BinarySensorEntity = BinarySensorEntity
    sys.modules["homeassistant.components.binary_sensor"] = bs_mod


_install_ha_stubs_if_missing()
