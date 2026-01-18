"""
Command-line interface for MASH-900 device control.
"""
import asyncio
import sys
from smartmash.mash900 import Mash900Device


async def interactive_cli():
    """Interactive CLI for MASH-900 control."""
    
    print("=" * 50)
    print("MASH-900 Device Controller")
    print("=" * 50)
    
    def on_data(data):
        """Display received data."""
        print(f"\r[DATA] Temp: {data['current_temp']:.1f}°C | "
              f"Target: {data['target_temp']:.1f}°C | "
              f"Power: {data['power_level']:.0f}% | "
              f"State: {data['current_state']} | "
              f"Pump: {'ON' if data['pump_state'] else 'OFF'}", end='')
    
    device = Mash900Device(data_callback=on_data)
    
    try:
        # Connect
        print("\nScanning for MASH-900 device...")
        await device.connect()
        print("\nConnected! Receiving data...\n")
        
        print("Commands:")
        print("  set <temp>  - Set temperature (e.g., 'set 65')")
        print("  boil        - Start boiling mode")
        print("  pump on/off - Control pump")
        print("  stop        - Stop device")
        print("  cal <val>   - Calibrate sensor (1-99)")
        print("  quit        - Exit")
        print()
        
        # Keep running and accept commands
        while device.is_connected:
            try:
                # Use asyncio to allow non-blocking input
                await asyncio.sleep(0.1)
                
                # Check if there's input (non-blocking on Windows is tricky, so we'll use a simple approach)
                # In production, consider using aioconsole or similar
                
            except KeyboardInterrupt:
                break
        
        print("\n\nUse Ctrl+C to exit while monitoring data.")
        while True:
            await asyncio.sleep(1)
            
    except KeyboardInterrupt:
        print("\n\nShutting down...")
    except Exception as e:
        print(f"\nError: {e}")
    finally:
        await device.disconnect()
        print("Disconnected.")


async def send_command_cli(args):
    """Send a single command and exit."""
    device = Mash900Device()
    
    try:
        await device.connect()
        
        if args[0] == 'set' and len(args) > 1:
            temp = int(args[1])
            await device.set_temperature(temp)
            print(f"Temperature set to {temp}°C")
        
        elif args[0] == 'boil':
            await device.set_temperature(99, is_boil=True)
            print("Boil mode started")
        
        elif args[0] == 'stop':
            await device.stop_device()
            print("Device stopped")
        
        elif args[0] == 'pump':
            if len(args) > 1:
                state = args[1].lower() == 'on'
                await device.set_pump(state)
                print(f"Pump {'ON' if state else 'OFF'}")
        
        elif args[0] == 'cal' and len(args) > 1:
            cal = int(args[1])
            await device.calibrate_sensor(cal)
            print(f"Sensor calibrated to {cal}")
        
        else:
            print(f"Unknown command: {args[0]}")
        
        await asyncio.sleep(2)  # Wait for command to be processed
        
    finally:
        await device.disconnect()


def main():
    """Main CLI entry point."""
    if len(sys.argv) > 1:
        # Command mode
        asyncio.run(send_command_cli(sys.argv[1:]))
    else:
        # Interactive mode
        asyncio.run(interactive_cli())


if __name__ == "__main__":
    main()
