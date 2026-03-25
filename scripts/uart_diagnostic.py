#!/usr/bin/env python3
"""
Multi-command UART diagnostic for Samsung MEX controller.

Probes multiple memory regions to map the controller's state.
Must be run immediately after SSD power-on to catch the UART window.

Requires: pyserial (pip install pyserial)

Usage:
  python3 uart_diagnostic.py [port]
"""

import serial
import sys
import time

DEFAULT_PORT = "/dev/ttyUSB0"
BAUD = 115200

# Interesting memory addresses on Samsung MEX (S4LN045X01)
PROBE_ADDRESSES = {
    "00000000": "ATCM base (reset vector)",
    "00000004": "ATCM +4 (undefined instruction vector)",
    "00000008": "ATCM +8 (SWI vector)",
    "0000000C": "ATCM +12 (prefetch abort vector)",
    "00000010": "ATCM +16 (data abort vector)",
    "00000018": "ATCM +24 (IRQ vector)",
    "0000001C": "ATCM +28 (FIQ vector)",
    "00800000": "BTCM base",
    "0081B810": "BTCM bad-cycle IP (firmware hang point)",
    "10400000": "CoreSight debug ROM",
    "20503000": "UART base",
    "20503014": "UART TX register",
    "20503018": "UART RX register",
    "80000000": "DRAM base",
}


def send_read(ser: serial.Serial, address: str, timeout: float = 16) -> str:
    """Send rr command, return response as string."""
    cmd = f"rr {address}\r\n".encode()
    ser.reset_input_buffer()
    ser.write(cmd)
    time.sleep(timeout)
    resp = ser.read(ser.in_waiting or 512)
    return resp.decode("ascii", errors="replace") if resp else ""


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PORT

    print(f"Samsung MEX UART Diagnostic")
    print(f"Port: {port} @ {BAUD} 8N1")
    print(f"Probing {len(PROBE_ADDRESSES)} addresses")
    print("=" * 60)
    print()
    print("IMPORTANT: Run this immediately after SSD power-on!")
    print("The UART window closes after a few seconds.")
    print()

    try:
        ser = serial.Serial(port, BAUD, timeout=2)
    except serial.SerialException as e:
        print(f"Failed to open {port}: {e}")
        return 1

    results = {}
    for addr, desc in PROBE_ADDRESSES.items():
        print(f"  rr {addr}  ({desc})... ", end="", flush=True)
        resp = send_read(ser, addr, timeout=16)
        results[addr] = resp

        if "Data:" in resp:
            # Extract data value
            idx = resp.index("Data:")
            data = resp[idx + 5 : idx + 13].strip()
            print(f"= 0x{data}")
        elif resp:
            print(f"[unexpected: {resp[:60]}]")
        else:
            print("[no response]")

    ser.close()

    # Summary
    print()
    print("=" * 60)
    print("Results summary:")
    responded = sum(1 for r in results.values() if r)
    print(f"  {responded}/{len(results)} addresses responded")

    if responded == 0:
        print()
        print("No responses. Possible causes:")
        print("  - UART window already closed (SSD powered on too long ago)")
        print("  - Wrong wiring (check TxD/RxD crossover)")
        print("  - Wrong baud rate")
        print("  - CP2102 disrupted by USB power surge")

    return 0


if __name__ == "__main__":
    sys.exit(main())
