# SmartMash Python CLI

Python command-line interface for controlling the MASH-900 brewing device via Bluetooth Low Energy (BLE).

## Installation

1. Install dependencies:
```bash
pip install bleak
```

Or using the pyproject.toml:
```bash
pip install -e .
```

## Usage

### Basic Example

Run the example script to scan, connect, and monitor the MASH-900 device:

```bash
python -m smartmash.mash900
```

### In Your Code

```python
import asyncio
from smartmash.mash900 import Mash900Device

async def main():
    # Create device instance with optional callback
    def on_data(data):
        print(f"Temperature: {data['current_temp']}°C")
    
    device = Mash900Device(data_callback=on_data)
    
    try:
        # Connect to device (automatically scans if needed)
        await device.connect()
        
        # Set temperature to 65°C (mash mode)
        await device.set_temperature(65, is_boil=False)
        
        # Turn on pump
        await device.set_pump(True)
        
        # Keep running to receive data
        await asyncio.sleep(60)
        
        # Stop device
        await device.stop_device()
        
    finally:
        await device.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
```

## Available Methods

- `scan_for_device(timeout=15.0)` - Scan for MASH-900 device
- `connect(device_address=None)` - Connect to device
- `disconnect()` - Disconnect from device
- `send_command(command)` - Send raw command
- `stop_device()` - Stop heating/process
- `set_temperature(temp, is_boil=False)` - Set target temperature
- `set_pump(state)` - Turn pump on/off
- `calibrate_sensor(calibration)` - Calibrate temperature sensor (1-99)

## Device Data

The device continuously sends data including:
- `target_temp` - Target temperature (°C)
- `current_temp` - Current temperature (°C)
- `power_level` - Heating power level (%)
- `current_state` - Device state code
- `pump_state` - Pump on/off status
- `tax_temp` - Tax temperature reading

## Requirements

- Python 3.10+
- bleak >= 0.21.0
- Bluetooth adapter on your computer
- MASH-900 device powered on and nearby
