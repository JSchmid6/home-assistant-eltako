"""Regression tests for the message delay handed to the ESP2 serial interface.

Without a `message_delay` in the gateway configuration the integration passed `None` to
RS485SerialInterfaceV2, overriding its default. Its reader thread then crashed on the first
outgoing telegram with time.sleep(None) and the bus went silent.
"""

from unittest import TestCase, mock

from custom_components.eltako.core import gateway as gateway_module
from custom_components.eltako.core.gateway import EnOceanGateway, GatewayDeviceType


class TestGatewaySerialMessageDelay(TestCase):

    def _init_esp2_bus(self, device_type, message_delay):
        gateway = object.__new__(EnOceanGateway)
        gateway._attr_dev_type = device_type
        gateway._attr_serial_path = "gateway-path"
        gateway.port = 5100
        gateway.baud_rate = 57600
        gateway._attr_dev_id = 1
        gateway._message_delay = message_delay
        gateway._auto_reconnect = True
        gateway._reconnect_timeout = 2.5

        with mock.patch.object(gateway, "_fire_received_message_count_event"), \
                mock.patch.object(gateway_module, "RS485SerialInterfaceV2") as communicator_constructor:
            gateway._init_bus()

        communicator_constructor.assert_called_once()
        return communicator_constructor.call_args.kwargs["delay_message"]

    def test_missing_message_delay_keeps_the_interface_default(self):
        for device_type in (GatewayDeviceType.GatewayEltakoFAM14, GatewayDeviceType.LAN_ESP2):
            with self.subTest(device_type=device_type):
                delay = self._init_esp2_bus(device_type, None)
                self.assertEqual(delay, EnOceanGateway.DEFAULT_MESSAGE_DELAY)
                self.assertEqual(delay, 0.01)

    def test_configured_message_delay_is_forwarded(self):
        self.assertEqual(self._init_esp2_bus(GatewayDeviceType.LAN_ESP2, 0.05), 0.05)

    def test_configured_zero_message_delay_is_not_replaced(self):
        self.assertEqual(self._init_esp2_bus(GatewayDeviceType.GatewayEltakoFAM14, 0), 0)
