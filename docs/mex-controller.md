# Samsung MEX Controller (S4LN045X01) Reference

Technical reference for the Samsung MEX SSD controller used in 850 PRO, 840 EVO, PM851, and related drives.

## CPU

- **SoC**: Samsung S4LN045X01-8030
- **Cores**: 3× ARM Cortex-R4 (ARMv7-R architecture)
- **Clock**: ~400MHz
- **Endianness**: Little-endian

### Core Roles

| Core | Name | Role | Safe Mode |
|------|------|------|-----------|
| mex1 | HCORE | SATA host interface | Active |
| mex2 | FCORE | Flash controller (4 NAND channels) | Off |
| mex3 | FCORE | Flash controller (4 NAND channels) | Off |

In ROM safe mode, only mex1 is active. mex2/mex3 (flash controllers) are powered off.

## Memory Map

| Region | Start | Size | Description |
|--------|-------|------|-------------|
| R1 | `0x00000000` | 128KB | ATCM — tightly coupled memory, holds active code |
| R2 | `0x00800000` | 8MB | BTCM — contains additional instructions |
| R3 | `0x10000000` | 128KB | DMA, IPC controllers |
| R4 | `0x10400000` | 128KB | CoreSight debug ROM |
| R6 | `0x20000000` | 6MB | Peripheral PHYs |
| R7 | `0x03000000` | 48MB | BTCM of MEX1 |
| R10 | `0x80000000` | 512MB | DRAM (LPDDR2 SDRAM) |

### Key Addresses

| Address | Description |
|---------|-------------|
| `0x00000000` | Reset vector — contains `0xEA000013` (ARM branch) |
| `0x0081B810` | Firmware hang point (bad-cycle instruction pointer) |
| `0x20503000` | UART peripheral base |
| `0x20503014` | UART TX register (write 16 bits, sends 8) |
| `0x20503018` | UART RX register |
| `0x78DC` | ROM bootloader UART IRQ handler |

## UART

- **Baud**: 115200 8N1
- **Voltage**: 3.3V logic levels
- **Timing**: 50 CPU cycles between bytes (~125ns at 400MHz)
- **Window**: Only active for first few seconds after power-on

### Protocol

The UART handler at `0x78DC` parses incoming characters:
1. Checks for `r` (0x72)
2. If next char is `r` → read command
3. If next char is `w` → write command
4. Checks for `~` (0x7E) → firmware update mode

### Commands

```
rr XXXXXXXX\r\n          — Read 32-bit value from address
rw XXXXXXXX YYYYYYYY\r\n — Write 32-bit value to address
~                        — Enter firmware update mode
```

### Response Format

```
[UART REGISTER R/W START] [Read] Addr: Data:XXXXXXXX Done.
[UART REGISTER R/W START] [Write] Addr:
```

## JTAG

- **IDCODE**: `0x4BA00477` (ARM Cortex-R4 standard)
- **Logic level**: 1.8V
- **Pins**: 5 pads in the 7-pad row (TMS, TDI, TDO, TCK, TRST)
- **Debug**: CoreSight debug interface at `0x10400000`

### Verification

Bit-shift patterns confirm JTAG is functional:
- Send `0x55` → receive `0x92`
- Send `0xAA` → receive `0xE6`

## PMIC (A0M4KB)

| Output | Voltage | Purpose |
|--------|---------|---------|
| Step-down 1 | 3.3V | I/O |
| Step-down 2 | 2.5V | — |
| Step-down 3 | 1.8V | NAND / JTAG |
| Step-down 4 | 1.5V | DRAM |
| Step-down 5 | 0.9V | Core |
| Boost | +12V | — |
| E-fuse | 5V | Both sides should read 5V |

## Firmware Structure

Samsung firmware updates (e.g., EXM04B6Q) contain 6 modules:

| Module | Type | Format |
|--------|------|--------|
| `_10xxxxxx` | Main FW | MEX4 v0.03, SAMSUNG_SSD_BIN |
| `_20xxxxxx` | Secondary | MEX3 v0.01, SAMSUNG_SSD_BIN |
| `_30xxxxxx` | Tertiary | MEX4 v0.02, SAMSUNG_SSD_BIN |
| `_40xxxxxx` | Metadata | FW_IMAGE_META_SIGNATURE (type Q) |
| `_50xxxxxx` | Metadata | FW_IMAGE_META_SIGNATURE (type A) |
| `_60xxxxxx` | Metadata | FW_IMAGE_META_SIGNATURE (type Q) |

Firmware is AES-CTR encrypted in Samsung's distribution ISOs. Decryptable with known keys using open-source tools.

## ROM Safe Mode

Entering safe mode loads a minimal ROM bootloader from internal SPI flash (128KB):

- Identifies as `SAMSUNG SATA SSD`, firmware `ROMMEX17`
- Exposes 436MB Service Area (851,544 sectors)
- Serial number: `00000000000000`
- SATA link active, DOWNLOAD MICROCODE reported as supported (but data is discarded)
- UART debug interface active during boot
- Only mex1 (HCORE) running

### How to Enter

1. Short the 2 isolated end pads on the 7-pad PCB row
2. Power on the SSD
3. Hold short for 3–5 seconds
4. Release

## Related Drives

The MEX controller is used in several Samsung drives:

| Drive | Controller | UART Available | Notes |
|-------|-----------|---------------|-------|
| Samsung 840 EVO | MEX (S4LN045X01) | Yes | Most documented |
| Samsung 850 PRO | MEX (S4LN045X01) | Yes | This project |
| Samsung PM851 | MEX (S4LN045X01) | Yes | OEM variant |
| Samsung 850 EVO | MGX (S4LN062X01) | Sometimes removed | Less documented |
| Samsung PM861 | MGX (S4LN062X01) | Varies | OEM variant |

## Sources

- "The Missing Manual" — Samsung 840 EVO repair documentation
- Pen Test Partners — SSD serial console research
- wrongbaud.github.io — JTAG and SSD hardware research
- SSDdiag project — JTAG diagnostics for MEX controller
- forum.hddguru.com — HDD/SSD recovery community
- forum.ixbt.com — Russian data recovery forums
