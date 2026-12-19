"""
Arduino Nano GPIO desktop controller
Requirements:
    Python 3.9+
    pip install pyserial

Controls D2-D13 and A0-A5 as digital outputs.
D0/RX and D1/TX are reserved for USB serial.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import serial
from serial.tools import list_ports

BAUD_RATE = 115200
PINS = list(range(2, 14)) + list(range(14, 20))
PIN_LABELS = {pin: (f"A{pin - 14}" if pin >= 14 else f"D{pin}") for pin in PINS}


class NanoGPIOApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Arduino Nano GPIO Controller")
        self.root.geometry("700x590")
        self.root.minsize(620, 520)

        self.ser = None
        self.states = {pin: 0 for pin in PINS}
        self.pin_buttons = {}
        self.status_text = tk.StringVar(value="Disconnected")
        self.port_text = tk.StringVar()

        self._build_ui()
        self.refresh_ports()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=14)
        main.pack(fill="both", expand=True)

        ttk.Label(
            main, text="ARDUINO NANO GPIO CONTROL",
            font=("Segoe UI", 16, "bold")
        ).pack(anchor="w", pady=(0, 12))

        connection = ttk.LabelFrame(main, text="USB Serial Connection", padding=10)
        connection.pack(fill="x", pady=(0, 12))

        ttk.Label(connection, text="COM Port:").grid(row=0, column=0, padx=5, pady=5)
        self.port_combo = ttk.Combobox(
            connection, textvariable=self.port_text, width=18, state="readonly"
        )
        self.port_combo.grid(row=0, column=1, padx=5, pady=5)

        ttk.Button(connection, text="Refresh", command=self.refresh_ports).grid(
            row=0, column=2, padx=5, pady=5
        )
        self.connect_button = ttk.Button(
            connection, text="Connect", command=self.connect
        )
        self.connect_button.grid(row=0, column=3, padx=5, pady=5)

        self.disconnect_button = ttk.Button(
            connection, text="Disconnect", command=self.disconnect, state="disabled"
        )
        self.disconnect_button.grid(row=0, column=4, padx=5, pady=5)

        ttk.Label(connection, text="Baud: 115200").grid(
            row=1, column=0, columnspan=2, sticky="w", padx=5
        )
        ttk.Label(connection, textvariable=self.status_text).grid(
            row=1, column=2, columnspan=3, sticky="w", padx=5
        )

        controls = ttk.LabelFrame(main, text="Global Controls", padding=10)
        controls.pack(fill="x", pady=(0, 12))

        ttk.Button(controls, text="ALL OUTPUTS HIGH",
                   command=lambda: self.set_all(1)).pack(side="left", padx=5)
        ttk.Button(controls, text="ALL OUTPUTS LOW",
                   command=lambda: self.set_all(0)).pack(side="left", padx=5)
        ttk.Button(controls, text="Read Status",
                   command=self.read_status).pack(side="left", padx=5)

        pins_frame = ttk.LabelFrame(
            main, text="Digital Output Pins — click a pin to toggle HIGH / LOW",
            padding=10
        )
        pins_frame.pack(fill="both", expand=True)

        for index, pin in enumerate(PINS):
            row, col = divmod(index, 4)
            button = tk.Button(
                pins_frame,
                text=f"{PIN_LABELS[pin]}\nLOW",
                width=13,
                height=3,
                state="disabled",
                command=lambda p=pin: self.toggle_pin(p),
                relief="raised",
                font=("Segoe UI", 10, "bold")
            )
            button.grid(row=row, column=col, padx=7, pady=7, sticky="nsew")
            self.pin_buttons[pin] = button

        for col in range(4):
            pins_frame.columnconfigure(col, weight=1)
        for row in range(5):
            pins_frame.rowconfigure(row, weight=1)

        footer = (
            "Controlled: D2–D13 and A0–A5 (20 pins). "
            "D0/RX and D1/TX are reserved for USB serial."
        )
        ttk.Label(main, text=footer, wraplength=650).pack(
            anchor="w", pady=(10, 0)
        )

    def refresh_ports(self):
        ports = [p.device for p in list_ports.comports()]
        self.port_combo["values"] = ports
        if ports and self.port_text.get() not in ports:
            self.port_text.set(ports[0])
        elif not ports:
            self.port_text.set("")

    def connect(self):
        port = self.port_text.get().strip()
        if not port:
            messagebox.showwarning("Select COM port", "Choose the Arduino Nano COM port.")
            return
        try:
            self.ser = serial.Serial(port, BAUD_RATE, timeout=1, write_timeout=1)
            # Opening the serial port normally resets the Nano. Allow it to reboot.
            self.root.after(1800, self.finish_connect)
            self.status_text.set(f"Connecting to {port}...")
            self.connect_button.config(state="disabled")
        except serial.SerialException as exc:
            self.ser = None
            messagebox.showerror("Connection error", str(exc))
            self.status_text.set("Connection failed")

    def finish_connect(self):
        if not self.ser or not self.ser.is_open:
            return
        try:
            self.ser.reset_input_buffer()
            self.ser.reset_output_buffer()
            self.connect_button.config(state="disabled")
            self.disconnect_button.config(state="normal")
            self.status_text.set(f"Connected: {self.ser.port}")
            for button in self.pin_buttons.values():
                button.config(state="normal")
            self.read_status()
        except serial.SerialException as exc:
            messagebox.showerror("Serial error", str(exc))
            self.disconnect()

    def disconnect(self):
        if self.ser:
            try:
                self.ser.close()
            except serial.SerialException:
                pass
        self.ser = None
        self.connect_button.config(state="normal")
        self.disconnect_button.config(state="disabled")
        self.status_text.set("Disconnected")
        for button in self.pin_buttons.values():
            button.config(state="disabled")

    def send_command(self, command, expected_prefix=None, terminator=None):
        if not self.ser or not self.ser.is_open:
            messagebox.showwarning("Not connected", "Connect to the Arduino Nano first.")
            return None
        try:
            self.ser.write((command + "\n").encode("ascii"))
            self.ser.flush()

            if terminator == "STATUS_END":
                result = []
                while True:
                    line = self.ser.readline().decode("ascii", errors="replace").strip()
                    if not line:
                        raise TimeoutError("No complete STATUS response received.")
                    if line == "STATUS_END":
                        return result
                    result.append(line)

            line = self.ser.readline().decode("ascii", errors="replace").strip()
            if not line:
                raise TimeoutError("Arduino did not respond. Check the COM port and baud rate.")
            if expected_prefix and not line.startswith(expected_prefix):
                raise RuntimeError(f"Unexpected Arduino response: {line}")
            if line.startswith("ERR"):
                raise RuntimeError(line)
            return line

        except (serial.SerialException, TimeoutError, RuntimeError) as exc:
            messagebox.showerror("Communication error", str(exc))
            self.status_text.set("Communication error")
            return None

    def update_pin_button(self, pin):
        value = self.states[pin]
        label = PIN_LABELS[pin]
        self.pin_buttons[pin].config(
            text=f"{label}\n{'HIGH' if value else 'LOW'}",
            bg="#b7e4c7" if value else "#e5e7eb",
            activebackground="#95d5b2" if value else "#d1d5db"
        )

    def toggle_pin(self, pin):
        new_value = 0 if self.states[pin] else 1
        response = self.send_command(
            f"SET {pin} {new_value}", expected_prefix="OK SET"
        )
        if response:
            self.states[pin] = new_value
            self.update_pin_button(pin)

    def set_all(self, value):
        response = self.send_command(f"ALL {value}", expected_prefix="OK ALL")
        if response:
            for pin in PINS:
                self.states[pin] = value
                self.update_pin_button(pin)

    def read_status(self):
        lines = self.send_command("STATUS", terminator="STATUS_END")
        if lines is None:
            return
        received = {}
        try:
            for line in lines:
                parts = line.split()
                if len(parts) == 3 and parts[0] == "PIN":
                    received[int(parts[1])] = int(parts[2])
            for pin in PINS:
                if pin in received:
                    self.states[pin] = received[pin]
                    self.update_pin_button(pin)
            self.status_text.set("Connected — GPIO status updated")
        except (ValueError, IndexError):
            messagebox.showerror("Response error", "Could not parse Arduino status.")

    def on_close(self):
        self.disconnect()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = NanoGPIOApp(root)
    root.mainloop()
