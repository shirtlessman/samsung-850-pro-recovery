#!/usr/bin/env python3
"""
Read Samsung 850 PRO controller memory via UART debug interface.

Requires:
  - CP2102 USB-UART adapter connected to SSD UART test pads
  - SSD freshly powered on (UART window closes after a few seconds)
  - pyserial: pip install pyserial

Usage:
  python3 uart_read_memory.py [address] [port]

Examples:
  python3 uart_read_memory.py                    # Read reset vector at 0x00000000
  python3 uart_read_memory.py 20503000           # Read UART base register
  python3 uart_read_memory.py 00800000 /dev/ttyUSB0
"""

import serial
import sys
import time

DEFAULT_PORT = "/dev/ttyUSB0"
DEFAULT_ADDR = "00000000"
BAUD = 115200
TIMEOUT = 20  # seconds — responses can take ~15s


def read_memory(port: str, address: str) -> bytes:
    """Send rr command and return raw response."""
    addr = address.upper().zfill(8)
    cmd = f"rr {addr}\r\n".encode()

    print(f"Port:    {port}")
    print(f"Baud:    {BAUD}")
    print(f"Command: rr {addr}")
    print()

    with serial.Serial(port, BAUD, timeout=TIMEOUT) as ser:
        ser.reset_input_buffer()
        ser.write(cmd)
        print(f"Sent {len(cmd)} bytes, waiting for response...")

        # Wait for response — the SSD is slow
        time.sleep(TIMEOUT)
        response = ser.read(ser.in_waiting or 1024)

    return response


def write_memory(port: str, address: str, value: str) -> bytes:
    """Send rw command and return raw response."""
    addr = address.upper().zfill(8)
    val = value.upper().zfill(8)
    cmd = f"rw {addr} {val}\r\n".encode()

    print(f"Port:    {port}")
    print(f"Baud:    {BAUD}")
    print(f"Command: rw {addr} {val}")
    print()

    with serial.Serial(port, BAUD, timeout=TIMEOUT) as ser:
        ser.reset_input_buffer()
        ser.write(cmd)
        print(f"Sent {len(cmd)} bytes, waiting for response...")

        time.sleep(TIMEOUT)
        response = ser.read(ser.in_waiting or 1024)

    return response


def main():
    address = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ADDR
    port = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_PORT

    response = read_memory(port, address)

    if response:
        print(f"Response ({len(response)} bytes):")
        print(f"  Raw: {response}")
        print(f"  Hex: {response.hex()}")
        try:
            print(f"  ASCII: {response.decode('ascii', errors='replace')}")
        except Exception:
            pass
    else:
        print("No response received.")
        print()
        print("Troubleshooting:")
        print("  1. Is the SSD freshly powered on? UART window is only a few seconds.")
        print("  2. Check wiring: CP2102 TxD -> SSD RxD, CP2102 RxD -> SSD TxD")
        print("  3. Verify no echo when sending 0x55 (correct orientation = silence)")
        print("  4. Ensure CP2102 is not disrupted by USB power surge from SSD")


if __name__ == "__main__":
    main()
