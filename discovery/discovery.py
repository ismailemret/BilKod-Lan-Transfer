"""Local-network UDP device discovery."""
import json
import socket
import uuid
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from contracts.models import DeviceInfo
from utils.logger import get_logger


DISCOVERY_PORT = 5050
DISCOVERY_REQUEST = "DISCOVER_BILKOD"
DISCOVERY_RESPONSE = "BILKOD_DEVICE"
logger = get_logger(__name__)
_DISCOVERY_CONFIGS: dict[socket.socket, dict] = {}


class DiscoveryStatus(Enum):
    COMPLETED = "COMPLETED"
    NO_DEVICES = "NO_DEVICES"
    FAILED = "FAILED"


@dataclass(frozen=True)
class DiscoveryResult:
    status: DiscoveryStatus
    devices: list[DeviceInfo]
    error_message: Optional[str] = None


def _device_from_payload(payload: dict, source_ip: str) -> Optional[DeviceInfo]:
    if payload.get("type") != DISCOVERY_RESPONSE:
        return None

    try:
        port = int(payload.get("port", DISCOVERY_PORT))
        if port < 1 or port > 65535:
            return None
        ip_address = str(payload.get("ip_address") or source_ip)
        hostname = str(payload.get("hostname") or "Unknown")
        device_id = str(payload.get("device_id") or f"{ip_address}:{port}")
    except (TypeError, ValueError):
        return None

    return DeviceInfo(
        device_id=device_id,
        hostname=hostname,
        ip_address=ip_address,
        port=port,
        is_self=False,
    )


def discover_devices_with_status(
    timeout: float = 2.0,
    broadcast_address: str = "255.255.255.255",
    port: int = DISCOVERY_PORT,
) -> DiscoveryResult:
    """Discover UDP peers and return a status instead of raising socket errors."""
    if timeout <= 0:
        return DiscoveryResult(
            DiscoveryStatus.FAILED,
            [],
            "Discovery timeout 0'dan buyuk olmalidir",
        )

    request = json.dumps({
        "type": DISCOVERY_REQUEST,
        "protocol": "bilkod",
    }).encode("utf-8")
    devices: dict[str, DeviceInfo] = {}

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as discovery_socket:
            discovery_socket.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            discovery_socket.settimeout(timeout)
            discovery_socket.sendto(request, (broadcast_address, port))

            while True:
                try:
                    response, address = discovery_socket.recvfrom(4096)
                except socket.timeout:
                    break
                except ConnectionResetError:
                    break

                try:
                    payload = json.loads(response.decode("utf-8"))
                    if not isinstance(payload, dict):
                        continue
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue

                device = _device_from_payload(payload, address[0])
                if device is not None:
                    devices[device.device_id] = device

    except socket.timeout:
        return DiscoveryResult(
            DiscoveryStatus.NO_DEVICES,
            [],
            "Agda cevap veren cihaz bulunamadi",
        )
    except OSError as exc:
        logger.exception("Yerel agda cihaz kesfi yapilirken socket hatasi olustu")
        return DiscoveryResult(
            DiscoveryStatus.FAILED,
            [],
            f"Ag erisilemedi: {exc}",
        )

    if not devices:
        return DiscoveryResult(
            DiscoveryStatus.NO_DEVICES,
            [],
            "Agda cevap veren cihaz bulunamadi",
        )

    logger.info("%d cihaz kesfedildi", len(devices))
    return DiscoveryResult(DiscoveryStatus.COMPLETED, list(devices.values()))


def discover_devices(
    timeout: float = 2.0,
    broadcast_address: str = "255.255.255.255",
    port: int = DISCOVERY_PORT,
) -> list[DeviceInfo]:
    """Return discovered devices or an empty list when discovery has no result."""
    result = discover_devices_with_status(timeout, broadcast_address, port)
    if result.status == DiscoveryStatus.FAILED:
        logger.error("Cihaz kesfi basarisiz: %s", result.error_message)
    elif result.status == DiscoveryStatus.NO_DEVICES:
        logger.warning("Cihaz kesfi sonucu bos: %s", result.error_message)
    return result.devices


def create_discovery_responder(
    host: str = "0.0.0.0",
    port: int = DISCOVERY_PORT,
    tcp_port: int = 5050,
    device_id: Optional[str] = None,
    hostname: Optional[str] = None,
) -> socket.socket:
    """Create a UDP listener that answers BilKod discovery broadcasts."""
    responder = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    responder.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    responder.bind((host, port))
    _DISCOVERY_CONFIGS[responder] = {
        "tcp_port": tcp_port,
        "device_id": device_id or str(uuid.getnode()),
        "hostname": hostname or socket.gethostname(),
    }
    logger.info("Discovery responder %s:%d adresinde calisiyor", host, port)
    return responder


def respond_once(responder: socket.socket) -> Optional[tuple[socket.socket, tuple]]:
    """Answer one discovery request and return the request address."""
    try:
        data, address = responder.recvfrom(4096)
        request = json.loads(data.decode("utf-8"))
        if not isinstance(request, dict) or request.get("type") != DISCOVERY_REQUEST:
            return None

        config = _DISCOVERY_CONFIGS.get(responder)
        if config is None:
            logger.warning("Discovery responder yapilandirmasi bulunamadi")
            return None
        response = json.dumps({
            "type": DISCOVERY_RESPONSE,
            "device_id": config["device_id"],
            "hostname": config["hostname"],
            "ip_address": socket.gethostbyname(socket.gethostname()),
            "port": config["tcp_port"],
        }).encode("utf-8")
        responder.sendto(response, address)
        logger.info("Discovery istegi yanitlandi: %s", address)
        return responder, address
    except (UnicodeDecodeError, json.JSONDecodeError):
        logger.warning("Gecersiz discovery istegi alindi")
        return None