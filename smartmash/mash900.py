"""
MASH-900 Bluetooth Device Controller

This module provides functionality to discover, connect to, and communicate
with the MASH-900 brewing device via Bluetooth Low Energy (BLE).
"""

import asyncio
import logging
from typing import Optional, Callable, Dict
from bleak import BleakScanner, BleakClient

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# MASH-900 BLE Service and Characteristic UUIDs
SERVICE_UUID = "0000ffe0-0000-1000-8000-00805f9b34fb"
CHARACTERISTIC_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"


class NoDeviceFoundException(Exception):
    """Raised when MASH-900 device is not found during scan."""

    pass


class ConnectionFailedException(Exception):
    """Raised when connection to MASH-900 device fails."""

    pass


class Mash900Device:
    """
    Controller for MASH-900 brewing device.

    Handles device discovery, connection, data reception, and command sending.
    """

    def __init__(self, data_callback: Optional[Callable[[Dict], None]] = None):
        """
        Initialize MASH-900 device controller.

        Args:
            data_callback: Optional callback function to handle received data.
                          Receives a dictionary with device state information.
        """
        self.client: Optional[BleakClient] = None
        self.device_address: Optional[str] = None
        self.data_callback = data_callback
        self._is_connected = False

        # Device state
        self.target_temp: float = 0.0
        self.current_temp: float = 0.0
        self.power_level: float = 0.0
        self.current_state: int = 20
        self.tax_temp: str = ""
        self.pump_state: bool = False

    async def scan_for_device(self, timeout: float = 15.0) -> str:
        """
        Scan for MASH-900 device.

        Args:
            timeout: Scan timeout in seconds (default: 15.0)

        Returns:
            str: Device address/UUID

        Raises:
            NoDeviceFoundException: If MASH-900 device is not found
        """
        logger.info("Scanning for MASH-900 device...")

        devices = await BleakScanner.discover(timeout=timeout)

        for device in devices:
            logger.debug(f"Found device: {device.name} ({device.address})")
            if device.name == "MASH-900":
                logger.info(f"MASH-900 found at {device.address}")
                self.device_address = device.address
                return device.address

        raise NoDeviceFoundException("MASH-900 device not found")

    async def _parse_received_data(self, data: bytearray) -> None:
        """
        Parse data received from MASH-900 device.

        Based on the Flutter implementation, parses the protocol:
        - Line 1 (#): target_temp + current_temp + power_level + current_state
        - Line 2 ($): (not used)
        - Line 3 (%): tax_temp + pump_state

        Args:
            data: Raw byte data received from device
        """
        line = 0
        pos = 1
        target_temp = ""
        current_temp = ""
        power_level = ""
        current_state = ""
        tax_temp = ""
        pump_state = ""

        for byte in data:
            if line != 0:
                if line == 1:
                    if byte == 43:  # '+' separator
                        pos += 1
                    elif byte == 126:  # '~' end marker
                        break
                    else:
                        char = chr(byte)
                        if pos == 1:
                            target_temp += char
                        elif pos == 2:
                            current_temp += char
                        elif pos == 3:
                            power_level += char
                        elif pos == 4:
                            current_state += char
                elif line == 2:
                    pass  # Line 2 not used
                elif line == 3:
                    if byte == 43:  # '+' separator
                        pos += 1
                    elif byte == 126:  # '~' end marker
                        break
                    else:
                        char = chr(byte)
                        if pos == 1:
                            tax_temp += char
                        elif pos == 4:
                            pump_state += char
            else:
                if byte == 35:  # '#'
                    line = 1
                elif byte == 36:  # '$'
                    line = 2
                elif byte == 37:  # '%'
                    line = 3

        # Update state based on parsed data
        if line == 1 and target_temp:
            try:
                state_text_map = {
                    20: "Idle",
                    42: "Mash Ramp Set",
                    43: "Mash Heatup",
                    44: "Mash Temp Reached",
                    45: "Mash Started",
                    63: "Boil Heatup",
                    64: "Boil Temp Reached",
                    65: "Boil Started",
                    # CMDs
                    21: "Mash Init - Set Temp and Ramp",
                    22: "Start Mash Heating",
                    23: "Mash Temp Maintain",
                    31: "Boil Init - Set Power* and Ramp",
                    32: "Start Boil Heating",
                    33: "Boil Temp Maintain",
                }

                self.target_temp = float(target_temp)
                self.current_temp = float(current_temp)
                self.power_level = float(power_level)
                self.current_state = int(current_state)
                self.current_state_text = f"{self.current_state} - {state_text_map.get(self.current_state, 'Unknown')}"

                logger.info(f"Target Temp: {self.target_temp}°C")
                logger.info(f"Current Temp: {self.current_temp}°C")
                logger.info(f"Power Level: {self.power_level}%")
                logger.info(f"Current State: {self.current_state}")

                # Auto-send state commands
                if self.current_state == 42:
                    # Mash Ramp Set,
                    # Send 22 It should make state = 43 and 44 when set temperature is reached
                    await self.send_command("s22*")
                elif self.current_state == 44:
                    # Mash Temp Reached
                    # Send 23 keep temperature steady (state 45)
                    await self.send_command("s23*")
                elif self.current_state == 31:
                    # Boil Ramp Set
                    # Send 32 It should make state = 32 and 64 when set temperature is reached
                    await self.send_command("s32*")
                elif self.current_state == 64:
                    # Boiling
                    # Send 33 keep boiling (state 65)
                    await self.send_command("s33*")

            except ValueError as e:
                logger.warning(f"Error parsing numeric values: {e}")

        elif line == 3 and tax_temp:
            try:
                self.tax_temp = tax_temp
                self.pump_state = int(pump_state) != 0

                logger.info(f"Tax Temp: {self.tax_temp}")
                logger.info(f"Pump State: {'ON' if self.pump_state else 'OFF'}")

            except ValueError as e:
                logger.warning(f"Error parsing tax temp values: {e}")

        # Call user-provided callback if available
        if self.data_callback:
            self.data_callback(
                {
                    "target_temp": self.target_temp,
                    "current_temp": self.current_temp,
                    "power_level": self.power_level,
                    "current_state": self.current_state,
                    "current_state_text": self.current_state_text,
                    "tax_temp": self.tax_temp,
                    "pump_state": self.pump_state,
                }
            )

    def _notification_handler(self, sender: int, data: bytearray) -> None:
        """
        Handle BLE notification from device.

        Args:
            sender: Characteristic handle
            data: Received data
        """
        logger.debug(f"Received data: {data}")
        asyncio.create_task(self._parse_received_data(data))

    async def connect(self, device_address: Optional[str] = None) -> None:
        """
        Connect to MASH-900 device.

        Args:
            device_address: Device address/UUID. If None, will scan for device.

        Raises:
            ConnectionFailedException: If connection fails
        """
        if device_address is None:
            if self.device_address is None:
                await self.scan_for_device()
            device_address = self.device_address

        logger.info(f"Connecting to {device_address}...")

        try:
            self.client = BleakClient(device_address)
            await self.client.connect()
            self._is_connected = True
            logger.info("Connected successfully!")

            # Enable notifications on characteristic
            await asyncio.sleep(5)  # Wait for device to be ready
            await self.client.start_notify(
                CHARACTERISTIC_UUID, self._notification_handler
            )
            logger.info("Notifications enabled")

        except Exception as e:
            logger.error(f"Connection failed: {e}")
            raise ConnectionFailedException(f"Failed to connect: {e}")

    async def disconnect(self) -> None:
        """Disconnect from device."""
        if self.client and self._is_connected:
            logger.info("Disconnecting...")
            await self.client.stop_notify(CHARACTERISTIC_UUID)
            await self.client.disconnect()
            self._is_connected = False
            logger.info("Disconnected")

    async def send_command(self, command: str) -> None:
        """
        Send command to MASH-900 device.

        Args:
            command: Command string to send (e.g., 's12*', 'p1*')

        Raises:
            ConnectionError: If not connected to device
        """
        if not self.client or not self._is_connected:
            raise ConnectionError("Not connected to device")

        logger.info(f"Sending command: {command}")
        command_bytes = command.encode("utf-8")
        await self.client.write_gatt_char(
            CHARACTERISTIC_UUID, command_bytes, response=False
        )

    async def stop_device(self) -> None:
        """Stop the device (send stop command)."""
        await self.send_command("s12*")

    async def set_temperature(self, temp: int, is_boil: bool = False) -> None:
        """
        Set target temperature and start device.

        Args:
            temp: Target temperature (degrees)
            is_boil: True for boil mode, False for mash mode
        """
        if temp == 100:
            temp = 99
            init_cmd = "31"
        elif is_boil:
            init_cmd = "31"
        else:
            init_cmd = "21"

        command = f"s{init_cmd}x999y{temp}b99*"
        await self.send_command(command)

    async def set_pump(self, state: bool) -> None:
        """
        Control pump state.

        Args:
            state: True to turn on, False to turn off
        """
        command = "p1*" if state else "p0*"
        await self.send_command(command)

    async def calibrate_sensor(self, calibration: int) -> None:
        """
        Calibrate temperature sensor.

        Args:
            calibration: Calibration value (1-99)
        """
        calibration = max(1, min(99, calibration))
        await self.send_command(f"t{calibration}*")

    @property
    def is_connected(self) -> bool:
        """Check if connected to device."""
        return self._is_connected


async def main():
    """Example usage of Mash900Device."""

    def data_callback(data):
        """Callback to handle received data."""
        print(f"\n=== Device Data ===")
        print(f"Target Temp: {data['target_temp']}°C")
        print(f"Current Temp: {data['current_temp']}°C")
        print(f"Power Level: {data['power_level']}%")
        print(f"State: {data['current_state']}")
        print(f"Pump: {'ON' if data['pump_state'] else 'OFF'}")
        print("=" * 20)

    device = Mash900Device(data_callback=data_callback)

    try:
        # Scan and connect
        await device.connect()

        # Keep listening for data
        print("\nListening for device data... (Press Ctrl+C to stop)")
        while True:
            await asyncio.sleep(1)

    except KeyboardInterrupt:
        print("\nStopping...")
    except Exception as e:
        logger.error(f"Error: {e}")
    finally:
        await device.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
