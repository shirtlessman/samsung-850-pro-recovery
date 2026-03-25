/*
 * Samsung 850 PRO ATA Passthrough via macOS IOKit.
 *
 * Attempts to send ATA IDENTIFY and ATA DOWNLOAD MICROCODE commands
 * through macOS IOKit's SCSITaskDeviceInterface.
 *
 * RESULT: Does not work — macOS returns kIOReturnExclusiveAccess (0xe00002c7)
 * because the USB mass storage driver holds the device. Preserved for reference.
 *
 * Compile: clang -o ata_passthrough ata_passthrough.c \
 *          -framework IOKit -framework CoreFoundation
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>

#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/storage/IOStorageDeviceCharacteristics.h>
#include <IOKit/scsi/SCSITaskLib.h>
#include <IOKit/scsi/SCSICommandOperationCodes.h>

#define ATA_PASS_THROUGH_16 0x85
#define ATA_IDENTIFY_DEVICE    0xEC
#define ATA_DOWNLOAD_MICROCODE 0x92
#define DM_SUBCOMMAND_DOWNLOAD_SAVE 0x07

static void build_ata_passthrough16(uint8_t *cdb,
    uint8_t command, uint8_t features, uint16_t sector_count,
    uint64_t lba, uint8_t device,
    uint8_t protocol, uint8_t t_length, uint8_t t_dir,
    uint8_t byte_block, uint8_t ck_cond)
{
    memset(cdb, 0, 16);
    cdb[0] = ATA_PASS_THROUGH_16;
    cdb[1] = (protocol << 1) & 0x1E;
    cdb[2] = (t_length & 0x03) |
             ((byte_block & 0x01) << 2) |
             ((t_dir & 0x01) << 3) |
             ((ck_cond & 0x01) << 5);
    cdb[4] = features & 0xFF;
    cdb[5] = (sector_count >> 8) & 0xFF;
    cdb[6] = sector_count & 0xFF;
    cdb[7] = (lba >> 24) & 0xFF;
    cdb[8] = lba & 0xFF;
    cdb[9] = (lba >> 32) & 0xFF;
    cdb[10] = (lba >> 8) & 0xFF;
    cdb[11] = (lba >> 40) & 0xFF;
    cdb[12] = (lba >> 16) & 0xFF;
    cdb[13] = device;
    cdb[14] = command;
}

static IOCFPlugInInterface **find_scsi_device(const char *bsd_name)
{
    CFMutableDictionaryRef match;
    io_iterator_t iterator;
    io_object_t device;
    kern_return_t kr;

    match = IOBSDNameMatching(kIOMasterPortDefault, 0, bsd_name);
    if (!match) {
        fprintf(stderr, "IOBSDNameMatching failed for %s\n", bsd_name);
        return NULL;
    }

    kr = IOServiceGetMatchingServices(kIOMasterPortDefault, match, &iterator);
    if (kr != KERN_SUCCESS) {
        fprintf(stderr, "IOServiceGetMatchingServices failed: 0x%x\n", kr);
        return NULL;
    }

    device = IOIteratorNext(iterator);
    IOObjectRelease(iterator);

    if (!device) {
        fprintf(stderr, "No matching device found for %s\n", bsd_name);
        return NULL;
    }

    io_object_t parent = device;
    io_object_t scsi_device = 0;

    for (int i = 0; i < 15; i++) {
        io_name_t className;
        IOObjectGetClass(parent, className);
        printf("  Level %d: %s\n", i, className);

        if (strstr(className, "IOSCSIPeripheralDeviceType00") ||
            strstr(className, "IOSCSILogicalUnitNub")) {
            scsi_device = parent;
            IOObjectRetain(scsi_device);
            printf("  >> Found: %s\n", className);
            break;
        }

        io_object_t next_parent;
        kr = IORegistryEntryGetParentEntry(parent, kIOServicePlane, &next_parent);
        if (kr != KERN_SUCCESS) break;
        if (parent != device) IOObjectRelease(parent);
        parent = next_parent;
    }

    if (parent != device) IOObjectRelease(parent);
    IOObjectRelease(device);

    if (!scsi_device) {
        fprintf(stderr, "Could not find SCSI device in hierarchy\n");
        return NULL;
    }

    SInt32 score;
    IOCFPlugInInterface **plugin = NULL;

    kr = IOCreatePlugInInterfaceForService(
        scsi_device,
        kIOSCSITaskDeviceUserClientTypeID,
        kIOCFPlugInInterfaceID,
        &plugin,
        &score
    );

    IOObjectRelease(scsi_device);

    if (kr != KERN_SUCCESS || !plugin) {
        fprintf(stderr, "IOCreatePlugInInterfaceForService failed: 0x%x\n", kr);
        return NULL;
    }

    return plugin;
}

int main(int argc, char *argv[])
{
    const char *disk = "disk4";

    printf("=== Samsung 850 PRO ATA Passthrough (macOS IOKit) ===\n");
    printf("NOTE: This approach does NOT work on macOS USB mass storage.\n");
    printf("      Preserved for reference only.\n\n");

    if (argc >= 2) disk = argv[1];
    printf("Target: %s\n\n", disk);

    IOCFPlugInInterface **plugin = find_scsi_device(disk);
    if (!plugin) {
        fprintf(stderr, "\nFailed. macOS holds exclusive access to USB mass storage.\n");
        fprintf(stderr, "Use Linux with hdparm instead.\n");
        return 1;
    }

    printf("Unexpectedly got SCSI task interface — trying IDENTIFY...\n");
    /* If we somehow get here, attempt IDENTIFY */
    /* (omitted for brevity — see full version in repo history) */

    IODestroyPlugInInterface(plugin);
    return 0;
}
