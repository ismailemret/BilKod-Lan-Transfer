"""Tests for W3-K1 UDP discovery and timeout handling."""
import socket
import threading
import unittest

from discovery.discovery import (
    DiscoveryStatus,
    create_discovery_responder,
    discover_devices,
    discover_devices_with_status,
    respond_once,
)


class DiscoveryTests(unittest.TestCase):
    def test_listener_discovers_device(self):
        responder = create_discovery_responder(
            host="127.0.0.1",
            port=0,
            tcp_port=5050,
            device_id="test-device",
            hostname="Test-Host",
        )
        responder.settimeout(1.0)
        port = responder.getsockname()[1]
        thread = threading.Thread(target=respond_once, args=(responder,), daemon=True)
        thread.start()

        result = discover_devices_with_status(
            timeout=1.0,
            broadcast_address="127.0.0.1",
            port=port,
        )
        thread.join(timeout=1.0)
        responder.close()

        self.assertEqual(result.status, DiscoveryStatus.COMPLETED)
        self.assertEqual(len(result.devices), 1)
        self.assertEqual(result.devices[0].device_id, "test-device")
        self.assertEqual(result.devices[0].port, 5050)

    def test_no_devices_returns_no_devices_status(self):
        result = discover_devices_with_status(
            timeout=0.1,
            broadcast_address="127.0.0.1",
            port=65534,
        )
        self.assertEqual(result.status, DiscoveryStatus.NO_DEVICES)
        self.assertEqual(result.devices, [])
        self.assertTrue(result.error_message)

    def test_discover_devices_never_raises_on_timeout(self):
        devices = discover_devices(
            timeout=0.1,
            broadcast_address="127.0.0.1",
            port=65533,
        )
        self.assertEqual(devices, [])

    def test_invalid_timeout_returns_failed_status(self):
        result = discover_devices_with_status(timeout=0)
        self.assertEqual(result.status, DiscoveryStatus.FAILED)


if __name__ == "__main__":
    unittest.main()
