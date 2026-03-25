# Recovery Log

Chronological record of everything attempted during the Samsung 850 PRO recovery.

## Day 1 — Initial Assessment and Firmware Acquisition

### Mac — USB-SATA

1. Connected SSD via WD Passport USB enclosure → failed (`createDevice: failed 0xe00002bc`). WD bridge chip rejects non-WD drives.
2. Switched to generic USB-SATA adapter (VID 14cd:1212) → same failure without safe mode.
3. **Entered ROM safe mode** by shorting 2 end pads on 7-pad row while powering on.
4. SSD identified as `SAMSUNG SATA SSD`, firmware `ROMMEX17`, 436MB (Service Area).
5. Imaged full Service Area: `sa_image.bin` (435,988,480 bytes).
   - 2.5% non-zero data, entropy 0.21 bits/byte — sparse, not encrypted.
   - No Samsung firmware signatures (SECU, MIT, FW, CERT) found.

### Firmware Decryption

1. Downloaded Samsung 850 PRO firmware ISOs (EXM04B6Q) from Samsung.
2. Extracted `initrd` from ISO → found `fumagician` and `EXM04B6Q.enc`.
3. Decrypted using [samsung-firmware-magic](https://github.com/chrisvest/samsung-firmware-magic).
4. Result: 6 firmware modules, 1MB each.

### Mac Recovery Attempts (All Failed)

| # | Method | Error |
|---|--------|-------|
| 1 | Raw `dd` to SA sector 0 | Controller ignores — bypasses ECC |
| 2 | macOS SCSI ioctl | `Inappropriate ioctl for device` |
| 3 | macOS IOKit SCSITask | `kIOReturnExclusiveAccess` (0xe00002c7) |
| 4 | pyusb direct USB bulk | Pipe error — ROM rejects ATA PT |
| 5 | QEMU USB passthrough | macOS won't release USB device |
| 6 | Docker | VM can't see host USB |

### HP Laptop — Linux Mint via SSH

1. Booted Linux Mint 22.3 from USB, installed WiFi driver + tools.
2. Direct SATA (no safe mode): `SATA link down` — PHY detects device but link fails.
3. USB-SATA safe mode: SSD detected, `hdparm -I` confirms DOWNLOAD_MICROCODE supported.
4. **Flashed all firmware modules via `hdparm --fwdownload`**:
   - Modules 1–3: Command accepted (Good status)
   - Module 4: Rejected (I/O error)
   - After power cycle: SSD still dead — ROM mode discards firmware on reboot.

**Conclusion**: ROM mode ACKs DOWNLOAD MICROCODE but silently discards the data. Must use UART.

## Day 2 — UART Communication

### CP2102 Setup

1. CP2102 USB-UART adapter connected to SSD UART test pads.
2. Tested on Mac first — loopback works but SSD communication fails across machines.
3. Moved to HP laptop — both CP2102 and USB-SATA on same machine.

### UART Breakthrough

1. **Correct protocol discovered**: Binary `rr`/`rw`/`~` commands, NOT terminal-style.
2. **Baud rate**: 115200 8N1 (not 38400 as some sources suggested).
3. **First successful read**: `rr 00000000` → `0xEA000013` (ARM reset vector).
4. Wiring confirmed: CP2102 TxD→SSD RxD, silence when sending 0x55.
5. Response time ~15 seconds, window closes after a few seconds post-power-on.

### USB Power Surge Problem

1. Plugging in USB-SATA adapter causes power surge that kills CP2102.
2. Both devices share USB Bus 001 — no hardware isolation.
3. Software approaches tested:
   - USB port authorization via sysfs: Can disable SSD without affecting CP2102, but re-enable doesn't trigger proper boot sequence.
   - USB driver unbind/rebind: Same issue.
   - `uhubctl`: Not supported on HP's USB controller.
4. Mac CP2102 → HP SSD UART: Signal doesn't reach across machines.

### What We Know Works

- UART protocol: `rr XXXXXXXX\r\n` reads memory, `rw XXXXXXXX YYYYYYYY\r\n` writes.
- Memory access confirmed at 0x00000000 (ATCM), likely accessible across full memory map.
- UART window is real — must catch it during boot.

### Blocked On

Hardware isolation for SSD power. Need one of:
1. Powered USB hub (~$10)
2. Internal SATA connection
3. Separate 5V supply
4. JTAG adapter (~$15)
