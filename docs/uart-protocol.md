# UART Debug Protocol — Samsung MEX ROM Bootloader

Complete protocol reference for the UART debug interface on Samsung MEX-based SSDs.

## Physical Layer

| Parameter | Value |
|-----------|-------|
| Baud rate | 115200 |
| Data bits | 8 |
| Parity | None |
| Stop bits | 1 |
| Voltage | 3.3V |
| Flow control | None |

## Wiring

```
CP2102 TxD  ────→  SSD RxD pad
CP2102 RxD  ←────  SSD TxD pad
CP2102 GND  ────→  SSD GND (shared via USB if same machine)
```

Do NOT connect CP2102 3.3V or 5V to the SSD. The SSD is powered separately via USB-SATA or SATA.

### Orientation Check

Send `0x55` to the SSD:
- **Correct wiring**: Silence (no echo)
- **Wrong wiring** (TX/RX swapped): Garbled echo back

## Commands

### Read Register — `rr`

Read a 32-bit value from any memory-mapped address.

```
TX: rr XXXXXXXX\r\n
RX: [UART REGISTER R/W START] [Read] Addr: Data:YYYYYYYY Done.
```

- `XXXXXXXX` = 8-character hex address (e.g., `00000000`)
- Space between `rr` and the address
- Terminated with `\r\n`
- Response includes 32-bit data value in hex

**Example:**
```
TX: rr 00000000\r\n
RX: [UART REGISTER R/W START] [Read] Addr: Data:ea000013 Done.
```

`0xEA000013` = ARM branch instruction (reset vector: `B 0x54`)

### Write Register — `rw`

Write a 32-bit value to any memory-mapped address.

```
TX: rw XXXXXXXX YYYYYYYY\r\n
RX: [UART REGISTER R/W START] [Write] Addr:
```

- `XXXXXXXX` = target address
- `YYYYYYYY` = 32-bit value to write
- Space separators

### Firmware Update — `~`

Initiate firmware update mode.

```
TX: ~
```

Expected behavior: controller enters firmware receive mode, accepts 1MB of binary data, then expects another `~` to finalize. Not fully tested — the UART window closes before we can complete the transfer.

## Timing

- **Response latency**: ~15 seconds for a full read response
- **Boot window**: UART only responds during the first few seconds after SSD power-on
- **Inter-byte delay**: Controller requires 50 CPU cycles between bytes (~125ns at 400MHz)

## Implementation

### ROM Bootloader Handler

The UART interrupt handler is at address `0x78DC` in the ROM bootloader. It processes characters as follows:

```
Receive byte:
  if byte == 'r' (0x72):
    read next byte:
      if 'r' → parse address → read memory → send response
      if 'w' → parse address + value → write memory → send response
  if byte == '~' (0x7E):
    enter firmware update mode
  else:
    ignore
```

### Python Example

```python
import serial
import time

ser = serial.Serial('/dev/ttyUSB0', 115200, timeout=2)
ser.write(b'rr 00000000\r\n')
time.sleep(15)
response = ser.read(ser.in_waiting or 1024)
print(response)
ser.close()
```

## Interesting Addresses to Probe

| Address | What You'll Find |
|---------|-----------------|
| `0x00000000` | ARM reset vector (should be `0xEA000013`) |
| `0x00000018` | IRQ vector |
| `0x0000001C` | FIQ vector |
| `0x00800000` | BTCM base — look for instruction patterns |
| `0x0081B810` | Firmware hang point (if drive failed here) |
| `0x20503000` | UART peripheral base register |
| `0x20503014` | UART TX — reading shows last transmitted byte |
| `0x20503018` | UART RX — reading shows last received byte |
| `0x80000000` | DRAM base — may be uninitialized in ROM mode |

## Known Issues

1. **Boot window**: The ROM bootloader only processes UART commands for a few seconds after power-on. After that, the handler stops responding (likely enters idle loop or watchdog resets).

2. **USB power surge**: If the CP2102 and USB-SATA adapter share a USB bus, plugging in the SSD causes a power surge that resets the CP2102. Solutions: powered USB hub, internal SATA, or separate power supply.

3. **Response speed**: 15-second response time means you can only issue ~1 command per boot cycle with the current window.
