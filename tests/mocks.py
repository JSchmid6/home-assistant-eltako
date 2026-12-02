import asyncio
from types import SimpleNamespace
from typing import Any

from custom_components.eltako.config.config_helpers import AddressExpression, DEFAULT_GENERAL_SETTINGS
from custom_components.eltako.core.gateway import EnOceanGateway
from custom_components.eltako.const import GatewayDeviceType
from homeassistant.helpers.device_registry import DATA_REGISTRY as DEVICE_REGISTRY


class DeviceEntryMock(SimpleNamespace):
    """The fields of a registry device the integration uses."""


class DeviceRegistryMock():
    """Config-entry scoped device registry like the one of Home Assistant 2026.

    EltakoEntity.device_info looks up the gateway device and migrates device identifiers, so
    every HassMock needs a device registry - without one dr.async_get() raises
    'Device registry not set up'.
    """

    def __init__(self):
        self.devices = {}
        self.updates = []

    def add_device(self, config_entry_id: str, identifiers: set, **kwargs) -> DeviceEntryMock:
        device = DeviceEntryMock(id=f"device_{len(self.devices) + 1}", config_entry_id=config_entry_id,
                                 identifiers=set(identifiers), area_id=kwargs.pop('area_id', None),
                                 name_by_user=kwargs.pop('name_by_user', None), **kwargs)
        self.devices[device.id] = device
        return device

    def async_get_device_by_identifier(self, identifier, config_entry_id):
        for device in self.devices.values():
            if device.config_entry_id == config_entry_id and identifier in device.identifiers:
                return device
        return None

    def async_update_device(self, device_id, **changes):
        self.updates.append((device_id, changes))
        device = self.devices[device_id]
        if 'new_identifiers' in changes:
            device.identifiers = set(changes.pop('new_identifiers'))
        for key, value in changes.items():
            setattr(device, key, value)
        return device


class BusMock():

    def __init__(self):
        self.fired_events = list()
        self.listeners = list()

    def async_listen(self, event_type: str, listener):
        self.listeners.append((event_type, listener))
        return lambda: None

    def async_listen_once(self, event_type: str, listener):
        self.listeners.append((event_type, listener))
        return lambda: None

    def fire(self,
                event_type: str,
                event_data: dict[str, Any] | None = None,
                origin = None,
                context = None,
                ) -> None:

        self.fired_events.append({
            'event_type': event_type,
            'event_data': event_data,
            'origin': origin,
            'context': context
        })

    # the real event bus has both - Home Assistant itself calls async_fire from callbacks
    async_fire = fire

class HassMock():

    def __init__(self) -> None:
        self.data = {DEVICE_REGISTRY: DeviceRegistryMock()}
        self.config = SimpleNamespace(config_dir='/tmp')
        self.bus = BusMock()
        try:
            self.loop = asyncio.get_event_loop()
        except RuntimeError:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)

    # def async_create_task(self, async_call):
    #     asyncio.run( async_call )

    async def async_add_executor_job(self, target, *args):
        """Run it inline: a test does not need a thread to prove that the call happens."""
        return target(*args)

class ConfigEntryMock():

    def __init__(self):
        self.entry_id = "entity_id"

class EltakoBusMock():

    def __init__(self):
        self._is_active = True

    def is_active(self):
        return self._is_active

class EventMock():
    def __init__(self, service:str, data:dict) -> None:
        self.service = service
        self.data = data
class GatewayMock(EnOceanGateway):

    def __init__(self, general_settings:dict=DEFAULT_GENERAL_SETTINGS, dev_id: int=123,
                 base_id:AddressExpression=AddressExpression.parse('FF-AA-80-00'),
                 bus_gateway_id: int | None = None):
        hass = HassMock()
        gw_type = GatewayDeviceType.GatewayEltakoFAM14

        super().__init__(general_settings, hass, dev_id, gw_type, 'SERIAL_PATH', 56700, 5100,
                         base_id, "MyFAM14", auto_reconnect=True, message_delay=0.01,
                         config_entry=ConfigEntryMock(), bus_gateway_id=bus_gateway_id)

        self._bus = EltakoBusMock()

        # test_gateway.py replaces EnOceanGateway._init_bus for the whole process, so the
        # attributes which are normally initialized there have to be provided here.
        self._received_message_count = 0

    def set_status_changed_handler(self):
        pass

    def _register_device(self) -> None:
        pass

    def _fire_connection_state_changed_event(self, status):
        pass

    def add_connection_state_changed_handler(self, handler):
        pass


class LatestStateMock():
    def __init__(self, state:str=None, attributes:dict[str:str]={}):
        self.state = state
        self.attributes = attributes
