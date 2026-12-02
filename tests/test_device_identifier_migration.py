"""Fork patch: devices of local bus addresses keep their registry entry (2.2.4-de).

Up to 2.2.3-de a bus device was registered as (eltako, <local address>). Upstream 2.2.1
identifies it by the external address (local address + base id). EltakoEntity renames the
identifier of the existing device instead of letting Home Assistant create a second one, so
device id, area, user defined name and automations referencing the device survive.
"""

import unittest
from unittest import mock

from eltakobus import AddressExpression, F6_02_01
from homeassistant.const import Platform
from homeassistant.helpers import device_registry as dr

from custom_components.eltako.const import DATA_ELTAKO, LOGGER
from custom_components.eltako.core.entity import EltakoEntity
from tests.mocks import GatewayMock

BASE_ID = AddressExpression.parse('FF-AB-43-00')
LOCAL = ('eltako', '00-00-00-01')
EXTERNAL = ('eltako', 'FF-AB-43-01')


class TestDeviceIdentifierMigration(unittest.TestCase):

    def setUp(self):
        self.gateway = GatewayMock(dev_id=1, base_id=BASE_ID)
        self.entry_id = self.gateway.config_entry_id
        self.registry = dr.async_get(self.gateway.hass)

    def create_entity(self, address='00-00-00-01', gateway=None, platform=Platform.LIGHT):
        return EltakoEntity(platform, gateway or self.gateway,
                            AddressExpression.parse(address), "Device", F6_02_01)

    def test_the_local_identifier_is_renamed_and_the_device_is_kept(self):
        old = self.registry.add_device(self.entry_id, {LOCAL}, area_id="kitchen",
                                       name_by_user="Ceiling light")

        info = self.create_entity().device_info

        self.assertEqual(info["identifiers"], {EXTERNAL})
        self.assertEqual(old.identifiers, {EXTERNAL})
        self.assertIs(self.registry.async_get_device_by_identifier(EXTERNAL, self.entry_id), old)
        self.assertIsNone(self.registry.async_get_device_by_identifier(LOCAL, self.entry_id))
        # what automations, areas and user names hang on is untouched
        self.assertEqual(old.id, "device_1")
        self.assertEqual(old.area_id, "kitchen")
        self.assertEqual(old.name_by_user, "Ceiling light")
        self.assertEqual(self.registry.updates, [("device_1", {})])

    def test_other_identifiers_of_the_device_are_kept(self):
        old = self.registry.add_device(self.entry_id, {LOCAL, ('other', 'x')})

        self.create_entity().device_info

        self.assertEqual(old.identifiers, {EXTERNAL, ('other', 'x')})

    def test_the_migration_is_idempotent(self):
        old = self.registry.add_device(self.entry_id, {LOCAL})
        entity = self.create_entity()

        entity.device_info
        entity.device_info
        # a second entity of the same device (e.g. another platform) and the next start
        self.create_entity(platform=Platform.SENSOR).device_info
        self.create_entity().device_info

        self.assertEqual(old.identifiers, {EXTERNAL})
        self.assertEqual(len(self.registry.updates), 1)

    def test_an_existing_target_device_is_not_overwritten(self):
        """E.g. after a start of an unpatched 2.2.1 which already created the new device."""
        old = self.registry.add_device(self.entry_id, {LOCAL}, area_id="kitchen")
        new = self.registry.add_device(self.entry_id, {EXTERNAL})

        with self.assertLogs(LOGGER, level='WARNING') as logs:
            info = self.create_entity().device_info

        self.assertEqual(info["identifiers"], {EXTERNAL})
        self.assertEqual(old.identifiers, {LOCAL})
        self.assertEqual(old.area_id, "kitchen")
        self.assertEqual(new.identifiers, {EXTERNAL})
        self.assertEqual(self.registry.updates, [])
        self.assertIn("exists already", "\n".join(logs.output))

    def test_a_gateway_without_base_id_migrates_nothing(self):
        gateway = GatewayMock(dev_id=1, base_id=AddressExpression.parse('00-00-00-00'))
        registry = dr.async_get(gateway.hass)
        old = registry.add_device(gateway.config_entry_id, {LOCAL})

        info = self.create_entity(gateway=gateway).device_info

        self.assertEqual(info["identifiers"], {LOCAL})
        self.assertEqual(old.identifiers, {LOCAL})
        self.assertEqual(registry.updates, [])

    def test_an_external_address_is_not_touched(self):
        radio = ('eltako', '05-1E-83-15')
        old = self.registry.add_device(self.entry_id, {radio})

        info = self.create_entity('05-1E-83-15').device_info

        self.assertEqual(info["identifiers"], {radio})
        self.assertEqual(old.identifiers, {radio})
        self.assertEqual(self.registry.updates, [])

    def test_only_the_device_of_the_own_gateway_is_migrated(self):
        """Two buses with the same local address: each entry migrates its own device only."""
        other = GatewayMock(dev_id=2, base_id=AddressExpression.parse('FF-CD-20-00'))
        other.hass = self.gateway.hass
        other.config_entry_id = "entry-2"
        own = self.registry.add_device(self.entry_id, {LOCAL})
        foreign = self.registry.add_device("entry-2", {LOCAL})

        self.create_entity().device_info

        self.assertEqual(own.identifiers, {EXTERNAL})
        self.assertEqual(foreign.identifiers, {LOCAL})

        self.create_entity(gateway=other).device_info

        self.assertEqual(foreign.identifiers, {('eltako', 'FF-CD-20-01')})
        self.assertEqual(own.identifiers, {EXTERNAL})

    def test_a_bus_transport_migrates_with_the_inherited_base_id(self):
        """FGW14/TCP transports of a FAM14 bus use the base id of the bus gateway."""
        transport = GatewayMock(dev_id=2, base_id=AddressExpression.parse('00-00-00-00'),
                                bus_gateway_id=1)
        transport.hass = self.gateway.hass
        transport.config_entry_id = "entry-2"
        self.gateway.hass.data.setdefault(DATA_ELTAKO, {})["gateway_1"] = self.gateway
        old = self.registry.add_device("entry-2", {LOCAL})

        self.create_entity(gateway=transport).device_info

        self.assertEqual(old.identifiers, {EXTERNAL})

    def test_the_gateway_device_is_not_touched(self):
        """The gateway device is identified by its serial path - that did not change."""
        gateway_device = self.registry.add_device(self.entry_id, {('eltako', 'SERIAL_PATH')})
        self.registry.add_device(self.entry_id, {LOCAL})

        info = self.create_entity().device_info

        self.assertEqual(gateway_device.identifiers, {('eltako', 'SERIAL_PATH')})
        self.assertEqual(info["via_device_id"], gateway_device.id)
        self.assertEqual([device_id for device_id, _ in self.registry.updates], ["device_2"])

    def test_a_failing_registry_update_does_not_break_the_entity(self):
        old = self.registry.add_device(self.entry_id, {LOCAL})
        self.registry.async_update_device = mock.Mock(side_effect=ValueError("collision"))

        with self.assertLogs(LOGGER, level='WARNING') as logs:
            info = self.create_entity().device_info

        self.assertEqual(info["identifiers"], {EXTERNAL})
        self.assertEqual(old.identifiers, {LOCAL})
        self.assertIn("Cannot migrate device identifier", "\n".join(logs.output))


class TestConfiguredAreaOfABusDevice(unittest.TestCase):
    """The configured area is assigned to the device registered under the external address."""

    def test_the_configured_area_reaches_the_device_of_a_local_address(self):
        gateway = GatewayMock(dev_id=1, base_id=BASE_ID)
        registry = dr.async_get(gateway.hass)
        device = registry.add_device(gateway.config_entry_id, {EXTERNAL})
        entity = EltakoEntity(Platform.LIGHT, gateway, AddressExpression.parse('00-00-00-01'),
                              "Device", F6_02_01, dev_area="Kitchen")
        area_registry = mock.Mock()
        area_registry.async_get_area_by_name.return_value = mock.Mock(id="kitchen")

        with mock.patch("custom_components.eltako.core.entity.ar.async_get", return_value=area_registry):
            entity._assign_device_to_area("Kitchen")

        self.assertEqual(device.area_id, "kitchen")
