#!/usr/bin/env python3
"""
Direct USB Bulk-Only Transport ATA passthrough for Samsung SSD recovery.

Bypasses the OS SCSI driver and talks directly to the USB-SATA bridge
chip using libusb. Sends SCSI INQUIRY and ATA PASS-THROUGH(16) commands
via USB Mass Storage Bulk-Only Transport (BOT) protocol.

RESULT: Does not work — Samsung ROM mode rejects ATA PASS-THROUGH
commands via USB. The USB-SATA bridge chip (VID 05e3:0718) cannot
transfer data for vendor-specific commands. Preserved for reference.

Requires: pyusb (pip install pyusb), libusb backend
"""

import usb.core
import usb.util
import struct
import sys

CBW_SIGNATURE = 0x43425355  # 'USBC'
CSW_SIGNATURE = 0x53425355  # 'USBS'


class USBMassStorage:
    def __init__(self, vid=0x05e3, pid=0x0718):
        self.dev = usb.core.find(idVendor=vid, idProduct=pid)
        if self.dev is None:
            raise RuntimeError(f"USB device {vid:04x}:{pid:04x} not found")

        print(f"Found: {self.dev.manufacturer} {self.dev.product}")

        # Detach kernel driver
        for cfg in self.dev:
            for intf in cfg:
                if self.dev.is_kernel_driver_active(intf.bInterfaceNumber):
                    self.dev.detach_kernel_driver(intf.bInterfaceNumber)

        try:
            self.dev.set_configuration()
        except usb.core.USBError:
            pass

        cfg = self.dev.get_active_configuration()
        intf = cfg[(0, 0)]

        self.ep_out = usb.util.find_descriptor(
            intf,
            custom_match=lambda e:
                usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
        )
        self.ep_in = usb.util.find_descriptor(
            intf,
            custom_match=lambda e:
                usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN
        )

        self.tag = 1

    def scsi_command(self, cdb, data_out=None, data_in_len=0):
        """Send SCSI command via USB BOT."""
        direction = 0x00 if data_out else (0x80 if data_in_len else 0x00)
        data_len = len(data_out) if data_out else data_in_len

        # CBW
        cbw = struct.pack('<IIIBBB', CBW_SIGNATURE, self.tag, data_len,
                          direction, 0, len(cdb))
        cbw += cdb + b'\x00' * (16 - len(cdb))
        self.ep_out.write(cbw)

        if data_out:
            self.ep_out.write(data_out)

        data = None
        if data_in_len > 0:
            try:
                data = bytes(self.ep_in.read(data_in_len, timeout=30000))
            except usb.core.USBError as e:
                print(f"  Read error: {e}")

        # CSW
        csw = self.ep_in.read(13, timeout=30000)
        sig, tag, residue, status = struct.unpack('<IIIB', bytes(csw))
        self.tag += 1

        return status, data

    def inquiry(self):
        """SCSI INQUIRY."""
        status, data = self.scsi_command(bytes([0x12, 0, 0, 0, 96, 0]),
                                         data_in_len=96)
        if status == 0 and data:
            vendor = data[8:16].decode('ascii', errors='replace').strip()
            product = data[16:32].decode('ascii', errors='replace').strip()
            rev = data[32:36].decode('ascii', errors='replace').strip()
            print(f"INQUIRY: [{vendor}] [{product}] [{rev}]")
        return status, data

    def ata_identify(self):
        """ATA IDENTIFY DEVICE via SCSI ATA PASS-THROUGH(16)."""
        cdb = bytearray(16)
        cdb[0] = 0x85
        cdb[1] = (4 << 1)  # PIO Data-In
        cdb[2] = 0x0E      # t_length=2, byte_block=1, t_dir=1
        cdb[6] = 1         # sector_count
        cdb[14] = 0xEC     # ATA IDENTIFY

        status, data = self.scsi_command(bytes(cdb), data_in_len=512)
        if status == 0 and data and len(data) >= 512:
            model = b''
            for i in range(27*2, 47*2, 2):
                model += bytes([data[i+1], data[i]])
            print(f"Model: {model.decode('ascii', errors='replace').strip()}")
        return status, data


def main():
    print("Samsung 850 PRO USB Direct ATA Passthrough")
    print("NOTE: This does NOT work — ROM mode rejects ATA PASS-THROUGH via USB.")
    print()

    try:
        ms = USBMassStorage()
    except Exception as e:
        print(f"Failed: {e}")
        return 1

    ms.inquiry()
    ms.ata_identify()
    return 0


if __name__ == "__main__":
    sys.exit(main())
