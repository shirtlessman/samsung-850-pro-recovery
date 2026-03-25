# Samsung 850 PRO SSD Recovery Research

Open research into recovering a dead Samsung 850 PRO 256GB SSD with corrupted firmware — without PC-3000 or any proprietary tools.

## The Problem

Samsung 850 PRO SSDs can brick when the NAND flash translation layer (FTL) corrupts — often caused by prolonged unpowered storage draining NAND charge. The SSD controller (Samsung MEX, S4LN045X01) fails to boot, the SATA link never establishes, and the drive appears completely dead.

Professional data recovery shops use ACELab PC-3000 SSD (~$3,000+ hardware + annual license) with proprietary `.ldr` loader files to recover these drives. This project documents an open approach using only commodity hardware.

## What We Found

### UART Debug Interface Is Alive

The MEX controller's ROM bootloader exposes a UART debug interface on PCB test pads. We confirmed it works:

- **Baud**: 115200 8N1, 3.3V logic
- **Protocol**: Binary commands `rr` (read register), `rw` (write register), `~` (firmware update)
- **Proof**: Successfully read memory address `0x00000000` → returned `0xEA000013` (ARM branch instruction = reset vector)

This means direct CPU memory access is possible with a $2 USB-UART adapter.

### What Didn't Work (So You Don't Have To Try)

| Approach | Result |
|----------|--------|
| Raw `dd` write to Service Area | Controller ignores — bypasses ECC/metadata |
| `hdparm --fwdownload` in ROM mode | Command accepted, data silently discarded |
| macOS IOKit SCSI passthrough | `kIOReturnExclusiveAccess` — can't get device handle |
| macOS SCSI ioctl (`DKIOCSCSIREQUEST`) | Not supported on USB mass storage |
| `pyusb` direct USB bulk transfer | Pipe error — ROM mode rejects ATA PASS-THROUGH |
| Samsung VSC via USB-SATA | Non-data commands OK, data transfer blocked by USB bridge |
| QEMU USB passthrough (macOS) | macOS won't release USB device |
| Docker USB passthrough (macOS) | Desktop VM can't see host USB |
| Terminal-style UART commands (`HE`, `RT`, `DV`, Ctrl+Z) | Not supported — uses binary `rr`/`rw`/`~` only |
| RAM disk shellcode injection | DRAM at 0x80000000, CPU executes from ATCM at 0x00000000 |

### Current Blocker

The UART interface only responds during the first few seconds after SSD power-on (boot window). On our test setup, the CP2102 UART adapter and USB-SATA adapter share the same USB bus — plugging in the SSD causes a power surge that kills the UART adapter.

**Any of these would unblock the project:**
1. Powered USB hub (isolates power domains) — ~$10
2. Internal SATA connection (bypasses USB entirely)
3. Separate 5V supply for SSD (spliced USB cable from phone charger)
4. JTAG via FT2232H adapter (~$15) — direct SRAM access

## Hardware

| Component | Details |
|-----------|---------|
| **SSD** | Samsung 850 PRO 256GB (MZ7KE256HAG1) |
| **Controller** | Samsung MEX S4LN045X01-8030 |
| **CPU** | 3× ARM Cortex-R4 (ARMv7-R), ~400MHz |
| **RAM** | 512MB LPDDR2 SDRAM |
| **ROM** | 128KB internal SPI flash |
| **UART adapter** | CP2102 USB-to-UART ($2) |
| **USB-SATA adapter** | Generic (VID 05e3:0718) |

## Controller Architecture

The Samsung MEX (S4LN045X01) has three ARM Cortex-R4 cores:

- **mex1 (HCORE)**: SATA host interface — the only core active in ROM safe mode
- **mex2/mex3 (FCORE)**: Flash controllers, 4 NAND channels each — powered off in safe mode

### Memory Map

| Region | Address | Size | Description |
|--------|---------|------|-------------|
| R1 | `0x00000000` | 128KB | ATCM (active code) |
| R2 | `0x00800000` | 8MB | BTCM (contains instructions) |
| R3 | `0x10000000` | 128KB | DMA, IPC |
| R4 | `0x10400000` | 128KB | DEBUG ROM (CoreSight) |
| R6 | `0x20000000` | 6MB | PHYs (UART at `0x20503000`) |
| R7 | `0x03000000` | 48MB | BTCM of MEX1 |
| R10 | `0x80000000` | 512MB | DRAM (LP-DDR2) |

### UART Registers

| Register | Address | Function |
|----------|---------|----------|
| Serial Byte IN | `0x20503018` | Read from UART |
| Serial Byte OUT | `0x20503014` | Write to UART (16-bit write, 8-bit transmitted) |

50 CPU cycle delay between each byte (~125ns at 400MHz).

## PCB Test Pad Layout

```
[SSD PCB edge — component side]

  ┌─────────────────────────────────┐
  │  ○ ○ ○ ○ ○ │ ○ ○              │
  │  └─JTAG──┘   └Safe─┘              │
  │                                     │
  │              ○ ○                    │
  │              └UART┘                 │
  └─────────────────────────────────┘

7-pad row on PCB edge:
  - 5 pads = JTAG (TMS, TDI, TDO, TCK, TRST)
  - 2 isolated end pads = Safe mode short

2 separate pads nearby:
  - UART TxD and RxD
```

### JTAG

- IDCODE: `0x4BA00477` (ARM Cortex-R4)
- Logic level: 1.8V
- Confirmed via bit-shift pattern test (0x55→0x92, 0xAA→0xE6)

## How to Enter ROM Safe Mode

1. Locate the row of 7 test pads on the SSD PCB edge
2. Short the 2 isolated end pads (tweezers or wire)
3. Power on the SSD while maintaining the short
4. Release after 3–5 seconds
5. Drive identifies as `SAMSUNG SATA SSD`, firmware `ROMMEX17`, capacity 436MB

The 436MB is the Service Area — internal firmware/metadata storage, not user data.

## UART Protocol

The ROM bootloader's UART handler is IRQ-driven at address `0x78dc`. Character parsing checks for `r` (0x72) then `r`/`w`, or `~` (0x7e).

### Commands

```
rr XXXXXXXX          — Read 32 bits from memory address (8 hex chars)
rw XXXXXXXX YYYYYYYY — Write 32 bits to memory address
~                    — Initiate firmware update (send 1MB, then ~ again)
```

### Example Session

```
TX: rr 00000000\r\n
RX: [UART REGISTER R/W START] [Read] Addr: Data:ea000013 Done.
```

Response time is ~15 seconds. The UART window closes a few seconds after power-on.

### Wiring

```
CP2102 TxD  →  SSD RxD pad
CP2102 RxD  →  SSD TxD pad
CP2102 GND  →  SSD GND (shared through USB if on same machine)
CP2102 3.3V →  NOT CONNECTED (SSD powered via USB-SATA separately)
CP2102 5V   →  NOT CONNECTED
```

**Orientation check**: In correct orientation, sending `0x55` produces silence. Wrong orientation gives garbled echo.

## PC-3000 Recovery Workflow (What the Pros Do)

For reference, this is the PC-3000 approach (requires $3,000+ proprietary hardware):

1. Connect SSD in safe mode via SATA
2. Upload `850.ldr` via Samsung Vendor Specific Commands (VSC) over SATA → writes to controller SRAM
3. Loader enables UART terminal console with full command set
4. Firmware update via ATA DOWNLOAD MICROCODE
5. Low-level format to rebuild FTL

The `.ldr` files are proprietary ACELab files, not publicly available.

## Firmware

Samsung firmware updates are available as ISOs from Samsung's website. The ISOs contain a Linux bootable image with `fumagician` (Samsung's update tool) and AES-encrypted firmware.

Decryption is possible with [samsung-firmware-magic](https://github.com/chrisvest/samsung-firmware-magic) using known AES keys. The firmware for 850 PRO (EXM04B6Q) decrypts to 6 modules of 1MB each:

| Module | Type | Description |
|--------|------|-------------|
| `_10170217` | MEX4 v0.03 | SAMSUNG_SSD_BIN format |
| `_20170203` | MEX3 v0.01 | SAMSUNG_SSD_BIN format |
| `_30170203` | MEX4 v0.02 | SAMSUNG_SSD_BIN format |
| `_40170902` | META_SIGNATURE (Q) | Signature/metadata |
| `_50170208` | META_SIGNATURE (A) | Signature/metadata |
| `_60170208` | META_SIGNATURE (Q) | Signature/metadata |

**Note**: We do not distribute Samsung firmware binaries. Obtain them from Samsung's official firmware update ISOs.

## Recovery Methods (No PC-3000)

### 1. UART Memory Access (Confirmed Working)
Read/write controller memory via UART during boot window. Potential to patch ROM bootloader, extend UART window, and flash firmware.

### 2. JTAG (Untested)
Direct SRAM access via ARM CoreSight debug interface. Requires FT2232H adapter (~$15) and 1.8V level shifter. Would bypass all UART timing constraints.

### 3. Power Soak
Leave SSD powered for several hours. Some Samsung SSDs self-repair corrupted FTL during extended power-on.

### 4. Secure Erase (Destroys All Data)
```bash
hdparm --user-master u --security-set-pass NULL /dev/sdX
hdparm --user-master u --security-erase NULL /dev/sdX
```
Has restored some dead Samsung SSDs. Wipes everything.

### 5. Hot-Swap
Boot Samsung firmware update ISO, start flash with a working 850 PRO, hot-swap to dead drive mid-flash. Risky but has worked for some people.

## Scripts

See the [`scripts/`](scripts/) directory:

- **`uart_read_memory.py`** — Read SSD controller memory via UART
- **`uart_diagnostic.py`** — Multi-command UART protocol diagnostic
- **`usb_power_cycle.py`** — Software-controlled SSD power cycle via USB sysfs (Linux)
- **`ata_passthrough.c`** — macOS IOKit ATA passthrough (didn't work, preserved for reference)
- **`usb_ata.py`** — Direct USB bulk ATA passthrough (didn't work, preserved for reference)

## Related Resources

- [samsung-firmware-magic](https://github.com/chrisvest/samsung-firmware-magic) — Samsung firmware decryption
- [SSDdiag](https://github.com/thesourcerer8/SSDdiag) — JTAG diagnostics for Samsung 840 EVO MEX controller
- [Zibri/Samsung-SSD-Firmware-Decrypt](https://github.com/Zibri/Samsung-SSD-Firmware-Decrypt) — Alternative decryptor
- [SySS-Research/nand-dump-tools](https://github.com/SySS-Research/nand-dump-tools) — BCH ECC for raw NAND dumps
- Pen Test Partners — Samsung SSD serial console research
- "The Missing Manual" — 840 EVO repair documentation
- wrongbaud.github.io — JTAG/SSD hardware research
- forum.hddguru.com — HDD/SSD recovery community
- forum.ixbt.com — Russian data recovery community

## Contributing

If you have access to a Samsung 850 PRO (working or dead) and want to help:
- UART captures during boot with different timing
- JTAG connection attempts with FT2232H
- Memory dumps from different address ranges
- Testing the `~` firmware update command with proper timing

## Disclaimer

This research is for educational purposes and hardware repair of devices you own. We do not distribute proprietary firmware, encryption keys, or tools. Samsung firmware can be obtained from Samsung's official channels. All work was performed on personally-owned hardware.

## License

MIT — See [LICENSE](LICENSE)
