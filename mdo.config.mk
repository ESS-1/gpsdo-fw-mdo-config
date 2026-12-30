# Total Flash memory: 128*1024 = 131072
TOTAL_FLASH_SIZE     := 131072

# Bootloader size (excluding the bootloader data section): 13*1024 = 13312
BOOTLOADER_SIZE       := 13312
# Size of the bootloader data section at the end of the bootloader
BOOTLOADER_DATA_SIZE  := 1024

# Application firmware size (including metadata): 107*1024 = 109568
APP_SIZE              := 109568

# Plugin module size (including metadata): 6*1024 = 6144
PLUGIN_MODULE_SIZE    := 6144

# Reserved space for EEPROM emulation
EEPROM_SIZE           := 1024

ifneq ($(shell expr $(BOOTLOADER_SIZE) + $(BOOTLOADER_DATA_SIZE) + $(APP_SIZE) + $(PLUGIN_MODULE_SIZE) + $(EEPROM_SIZE)), $(TOTAL_FLASH_SIZE))
$(error Flash section sizes must sum to TOTAL_FLASH_SIZE)
endif

# Reserved space for metadata at the end of each section (HW ID, version, CRC)
SECTION_METADATA_SIZE := 24

################################################################################
# Flash layout:                                                                #
#     [BOOTLOADER + SECTION_METADATA]          ( 13 KB, metadata at end)       #
#     [BOOTLOADER_DATA + SECTION_METADATA]     (  1 KB, metadata at end)       #
#     [APP + SECTION_METADATA]                 (107 KB, metadata at end)       #
#     [PLUGIN_MODULE + SECTION_METADATA]       (  6 KB, metadata at end)       #
#     [EEPROM]                                 (  1 KB)                        #
################################################################################


# MDO-1A UF2 family ID
UF2_FAMILY           := 0xCA8A701A
# Hardware ID for firmware compatibility check; max 10 characters
BOARD_MODEL          := MDO-1A
BOARD_HWID           := MDO-1A*001
# Device firmware download link
FIRMWARE_URL         := https://github.com/ESS-1/gpsdo-fw-mdo-1a/releases
