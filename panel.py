"""
Terminal panel interface for MASH-900 device control using Textual.
"""

from textual.app import App, ComposeResult
from textual.widgets import Header, Footer, Static, Input, RichLog
from textual.containers import Container, Vertical, Horizontal
from textual.binding import Binding
from textual.reactive import reactive

import logging

from smartmash.mash900 import Mash900Device


class TextualLogHandler(logging.Handler):
    """Custom log handler to redirect logs to Textual RichLog widget."""

    def __init__(self, log_widget):
        super().__init__()
        self.log_widget = log_widget
        self.setFormatter(
            logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
        )

    def emit(self, record):
        try:
            msg = self.format(record)
            level = record.levelname

            # Color code based on log level
            if level == "DEBUG":
                color = "dim"
            elif level == "INFO":
                color = "cyan"
            elif level == "WARNING":
                color = "yellow"
            elif level == "ERROR":
                color = "red"
            elif level == "CRITICAL":
                color = "bold red"
            else:
                color = "white"

            self.log_widget.write(f"[{color}]{msg}[/{color}]")
        except Exception:
            self.handleError(record)


class DeviceStatus(Static):
    """Widget to display device connection status."""

    connection_status = reactive("Disconnected")

    def render(self) -> str:
        """Render the status widget."""
        color = "green" if self.connection_status == "Connected" else "red"
        return f"[bold {color}]● {self.connection_status}[/bold {color}]"


class DeviceData(Static):
    """Widget to display real-time device data."""

    current_temp = reactive(0.0)
    target_temp = reactive(0.0)
    power_level = reactive(0.0)
    current_state = reactive(False)
    pump_state = reactive(False)

    def render(self) -> str:
        """Render device data."""
        pump_text = "[green]ON[/green]" if self.pump_state else "[red]OFF[/red]"

        return f"""[bold cyan]═══ Device Readings ═══[/bold cyan]
[bold]Current Temp:[/bold]  [yellow]{self.current_temp:5.1f}°C[/yellow]
[bold]Target Temp:[/bold]   [cyan]{self.target_temp:5.1f}°C[/cyan]
[bold]Power Level:[/bold]   [magenta]{self.power_level:5.0f}%[/magenta]
[bold]State:[/bold]         {self.current_state}
[bold]Pump:[/bold]          {pump_text}
[bold cyan]═══════════════════════[/bold cyan]"""


class Mash900Panel(App):
    """A k9s-like terminal panel for MASH-900 device control."""

    CSS = """
    Screen {
        background: $surface;
    }
    
    #main-container {
        height: 100%;
    }
    
    #left-panel {
        width: 40%;
        border: solid $primary;
        padding: 1;
    }
    
    #right-panel {
        width: 60%;
    }
    
    #top-right {
        height: 70%;
        border: solid $accent;
    }
    
    #bottom-right {
        height: 30%;
        border: solid $warning;
        margin-top: 1;
    }
    
    #device-status {
        height: auto;
        padding: 1;
        background: $panel;
    }
    
    #device-data {
        height: auto;
        padding: 1;
        margin-top: 1;
        background: $panel;
    }
    
    #log-output {
        height: 1fr;
        background: $panel;
        padding: 1;
    }
    
    #library-logs {
        height: 1fr;
        background: $panel;
        padding: 1;
    }
    
    #input-container {
        height: auto;
        padding: 1;
        background: $surface;
    }
    
    Input {
        width: 100%;
    }
    """

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit", show=True),
        Binding("ctrl+l", "clear", "Clear Log", show=True),
        Binding("ctrl+r", "reconnect", "Reconnect", show=True),
        Binding("ctrl+e", "toggle_pump", "Toggle Pump", show=True),
    ]

    def __init__(self):
        super().__init__()
        self.device = None
        self.connected = False
        self.log_handler = None

    def compose(self) -> ComposeResult:
        """Compose the panel UI."""
        yield Header()
        with Horizontal(id="main-container"):
            with Vertical(id="left-panel"):
                yield DeviceStatus(id="device-status")
                yield DeviceData(id="device-data")
            with Vertical(id="right-panel"):
                with Container(id="top-right"):
                    yield RichLog(id="log-output", highlight=True, markup=True)
                    with Container(id="input-container"):
                        yield Input(
                            placeholder="Enter command (set <temp>, boil, pump on/off, stop)...",
                            id="command-input",
                        )
                with Container(id="bottom-right"):
                    yield Static("[bold yellow]Library Logs[/bold yellow]")
                    yield RichLog(id="library-logs", max_lines=6, highlight=True, markup=True)
        yield Footer()

    def on_data_received(self, data: dict) -> None:
        """Callback for device data updates."""
        device_data = self.query_one("#device-data", DeviceData)
        device_data.current_temp = data["current_temp"]
        device_data.target_temp = data["target_temp"]
        device_data.power_level = data["power_level"]
        device_data.current_state = data["current_state_text"]
        device_data.pump_state = data["pump_state"]

    async def on_mount(self) -> None:
        """Initialize device connection on mount."""

        await self.connect_to_device()

        output = self.query_one("#log-output", RichLog)
        status_widget = self.query_one("#device-status", DeviceStatus)
        library_logs = self.query_one("#library-logs", RichLog)

        # Disable console logging - remove all console handlers
        root_logger = logging.getLogger()
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)

        # Setup logging to redirect to the library logs widget
        self.log_handler = TextualLogHandler(library_logs)
        self.log_handler.setLevel(logging.INFO)

        # Get the mash900 logger and add our handler
        mash_logger = logging.getLogger("smartmash.mash900")
        mash_logger.addHandler(self.log_handler)
        mash_logger.setLevel(logging.INFO)
        mash_logger.propagate = False  # Prevent propagation to root logger

        # Also capture bleak logs
        bleak_logger = logging.getLogger("bleak")
        bleak_logger.addHandler(self.log_handler)
        bleak_logger.setLevel(logging.INFO)
        bleak_logger.propagate = False  # Prevent propagation to root logger

        output.write("[bold cyan]═══════════════════════════════════[/bold cyan]")
        output.write("[bold cyan]  MASH-900 Control Panel Started  [/bold cyan]")
        output.write("[bold cyan]═══════════════════════════════════[/bold cyan]")
        output.write("")

    async def connect_to_device(self) -> None:
        """Connect to MASH-900 device."""
        output = self.query_one("#log-output", RichLog)
        status_widget = self.query_one("#device-status", DeviceStatus)

        try:
            output.write("[cyan]🔍 Scanning for MASH-900 device...[/cyan]")

            # Create device with callback
            self.device = Mash900Device(data_callback=self.on_data_received)

            # Connect
            await self.device.connect()

            self.connected = True
            status_widget.connection_status = "Connected"

            output.write(
                f"[bold green]✓ Connected to device at {self.device.device_address}[/bold green]"
            )
            output.write("")
            output.write("[bold]Available commands:[/bold]")
            output.write(
                "  [cyan]set <temp>[/cyan]     - Set temperature (e.g., 'set 65')"
            )
            output.write("  [cyan]boil[/cyan]           - Start boiling mode (99°C)")
            output.write("  [cyan]pump on/off[/cyan]    - Control pump")
            output.write("  [cyan]stop[/cyan]           - Stop device")
            output.write("  [cyan]cal <val>[/cyan]      - Calibrate sensor (1-99)")
            output.write("")

        except Exception as e:
            output.write(f"[bold red]✗ Connection failed: {str(e)}[/bold red]")
            output.write("[yellow]Make sure device is powered on and in range[/yellow]")
            status_widget.connection_status = "Disconnected"
            self.connected = False

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        """Handle command input submission."""
        output = self.query_one("#log-output", RichLog)
        input_widget = self.query_one("#command-input", Input)

        command = event.value.strip().lower()
        input_widget.value = ""

        if not command:
            return

        output.write(f"[bold]> {command}[/bold]")

        if not self.connected or not self.device:
            output.write("[yellow]⚠ Not connected to device[/yellow]")
            return

        try:
            parts = command.split()
            cmd = parts[0]

            if cmd == "set" and len(parts) > 1:
                temp = int(parts[1])
                await self.device.set_temperature(temp)
                output.write(f"[green]✓ Temperature set to {temp}°C[/green]")

            elif cmd == "boil":
                await self.device.set_temperature(99, is_boil=True)
                output.write("[green]✓ Boil mode started (99°C)[/green]")

            elif cmd == "stop":
                await self.device.stop_device()
                output.write("[green]✓ Device stopped[/green]")

            elif cmd == "pump" and len(parts) > 1:
                state = parts[1] == "on"
                await self.device.set_pump(state)
                output.write(f"[green]✓ Pump {'ON' if state else 'OFF'}[/green]")

            elif cmd == "cal" and len(parts) > 1:
                cal = int(parts[1])
                await self.device.calibrate_sensor(cal)
                output.write(f"[green]✓ Sensor calibrated to {cal}[/green]")

            else:
                output.write(f"[yellow]⚠ Unknown command: {command}[/yellow]")
                output.write(
                    "[dim]Use: set <temp>, boil, pump on/off, stop, cal <val>[/dim]"
                )

        except ValueError as e:
            output.write(f"[red]✗ Invalid value: {str(e)}[/red]")
        except Exception as e:
            output.write(f"[red]✗ Error: {str(e)}[/red]")

    def action_clear(self) -> None:
        """Clear the log output."""
        output = self.query_one("#log-output", RichLog)
        output.clear()

    async def action_reconnect(self) -> None:
        """Reconnect to device."""
        output = self.query_one("#log-output", RichLog)

        if self.device and self.connected:
            output.write("[cyan]Disconnecting...[/cyan]")
            await self.device.disconnect()

        output.write("")
        await self.connect_to_device()

    async def action_toggle_pump(self) -> None:
        """Toggle pump on/off."""
        output = self.query_one("#log-output", RichLog)

        if not self.connected or not self.device:
            output.write("[yellow]⚠ Not connected to device[/yellow]")
            return

        try:
            device_data = self.query_one("#device-data", DeviceData)
            # Toggle the current pump state
            new_state = not device_data.pump_state
            await self.device.set_pump(new_state)
            output.write(f"[green]✓ Pump {'ON' if new_state else 'OFF'}[/green]")
        except Exception as e:
            output.write(f"[red]✗ Error toggling pump: {str(e)}[/red]")

    async def action_quit(self) -> None:
        """Quit the application and cleanup."""
        output = self.query_one("#log-output", RichLog)
        status_widget = self.query_one("#device-status", DeviceStatus)

        if self.device and self.connected:
            output.write("[cyan]Disconnecting from device...[/cyan]")
            await self.device.disconnect()
            status_widget.connection_status = "Disconnected"

        # Remove log handler
        if self.log_handler:
            mash_logger = logging.getLogger("smartmash.mash900")
            mash_logger.removeHandler(self.log_handler)
            bleak_logger = logging.getLogger("bleak")
            bleak_logger.removeHandler(self.log_handler)

        await super().action_quit()


def main():
    """Run the MASH-900 control panel."""
    app = Mash900Panel()
    app.run()


if __name__ == "__main__":
    main()
