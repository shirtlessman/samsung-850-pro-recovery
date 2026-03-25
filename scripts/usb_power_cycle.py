#!/usr/bin/env python3
"""
Software-controlled SSD power cycle via Linux USB sysfs.

Uses USB port authorization to power-cycle the SSD without physically
unplugging it, while keeping the CP2102 UART adapter alive.

This solves the power surge problem: when both devices share a USB bus,
physically plugging in the SSD causes a surge that kills the CP2102.
Software-controlled authorization avoids the surge.

Requirements:
  - Linux (tested on Linux Mint 22.3)
  - USB-SATA adapter and CP2102 on the same USB bus
  - Root access (sudo)
  - pyserial: pip install pyserial

Usage:
  sudo python3 usb_power_cycle.py [sata_device_path] [uart_port]

Example:
  sudo python3 usb_power_cycle.py /sys/bus/usb/devices/1-1 /dev/ttyUSB0

How it works:
  1. Starts UART listener on CP2102
  2. Disables USB-SATA adapter via authorization sysfs
  3. Waits for SSD to fully power down
  4. Re-enables USB-SATA adapter (SSD boots)
  5. Immediately starts sending rr commands to catch UART boot window
  6. Captures all responses
"""

import os
import sys
import time
import serial
import threading

DEFAULT_USB_DEVICE = "/sys/bus/usb/devices/1-1"
DEFAULT_UART_PORT = "/dev/ttyUSB0"
BAUD = 115200
PROBE_CMD = b"rr 00000000\r\n"
PROBE_INTERVAL = 0.5  # seconds between commands
PROBE_DURATION = 30   # total seconds to probe after power-on


def usb_set_authorized(device_path: str, authorized: bool):
    """Enable or disable a USB device via sysfs authorization."""
    auth_path = os.path.join(device_path, "authorized")
    value = "1" if authorized else "0"

    with open(auth_path, "w") as f:
        f.write(value)

    state = "enabled" if authorized else "disabled"
    print(f"  USB device {state}: {device_path}")


def uart_listener(port: str, output_file: str, stop_event: threading.Event):
    """Background thread that reads all UART data to a file."""
    try:
        with serial.Serial(port, BAUD, timeout=1) as ser, \
             open(output_file, "wb") as f:
            print(f"  UART listener started on {port}")
            while not stop_event.is_set():
                data = ser.read(ser.in_waiting or 1)
                if data:
                    f.write(data)
                    f.flush()
    except serial.SerialException as e:
        print(f"  UART listener error: {e}")


def main():
    usb_device = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_USB_DEVICE
    uart_port = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_UART_PORT

    auth_path = os.path.join(usb_device, "authorized")
    if not os.path.exists(auth_path):
        print(f"Error: {auth_path} not found")
        print()
        print("Find your USB-SATA adapter device path:")
        print("  lsusb -t")
        print("  ls /sys/bus/usb/devices/")
        return 1

    if os.geteuid() != 0:
        print("Error: must run as root (sudo)")
        return 1

    output_file = "/tmp/uart_boot_capture.bin"

    print("Samsung SSD Software Power Cycle")
    print("=" * 50)
    print(f"USB device:  {usb_device}")
    print(f"UART port:   {uart_port}")
    print(f"Output file: {output_file}")
    print()

    # Step 1: Start UART listener
    print("[1/4] Starting UART listener...")
    stop_event = threading.Event()
    listener = threading.Thread(
        target=uart_listener,
        args=(uart_port, output_file, stop_event),
        daemon=True,
    )
    listener.start()
    time.sleep(0.5)

    # Step 2: Disable USB-SATA (power down SSD)
    print("[2/4] Disabling USB-SATA adapter (SSD power off)...")
    usb_set_authorized(usb_device, False)
    time.sleep(3)
    print("  SSD should be powered off now")

    # Step 3: Re-enable USB-SATA (SSD boots)
    print("[3/4] Re-enabling USB-SATA adapter (SSD power on)...")
    usb_set_authorized(usb_device, True)

    # Step 4: Probe UART during boot window
    print(f"[4/4] Probing UART for {PROBE_DURATION}s...")
    try:
        with serial.Serial(uart_port, BAUD, timeout=1) as ser:
            start = time.time()
            count = 0
            while time.time() - start < PROBE_DURATION:
                ser.write(PROBE_CMD)
                count += 1
                resp = ser.read(ser.in_waiting or 256)
                if resp:
                    print(f"  [{time.time()-start:.1f}s] Response: {resp[:80]}")
                time.sleep(PROBE_INTERVAL)
            print(f"  Sent {count} probes")
    except serial.SerialException as e:
        print(f"  UART probe error: {e}")

    # Cleanup
    stop_event.set()
    listener.join(timeout=2)

    # Check results
    if os.path.exists(output_file):
        size = os.path.getsize(output_file)
        print(f"\nCapture file: {output_file} ({size} bytes)")
        if size > 0:
            with open(output_file, "rb") as f:
                data = f.read(200)
            print(f"First 200 bytes: {data.hex()}")
            print(f"ASCII: {data.decode('ascii', errors='replace')}")
        else:
            print("No UART data captured.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
