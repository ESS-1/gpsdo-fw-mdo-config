#pragma once

#include <stdint.h>

// Boot logo
typedef struct {
    const uint8_t* image;
    uint32_t       image_length;
    uint32_t       format;
    uint16_t       width;
    uint16_t       height;
} boot_logo_t;

// Barcode
typedef struct {
    const uint8_t* data;
    uint32_t       data_length;
    uint16_t       width;
    uint16_t       height;
    uint16_t       bar_color;
    uint16_t       bg_color;
} barcode_t;

// LCD initialization commands
typedef struct {
    const uint8_t* init_commands;
    uint32_t       init_commands_length;

    uint16_t       vcom_min;
    uint16_t       vcom_max;
    uint16_t       vcom_adjust_step;
    uint16_t       vcom_default;
    int16_t        vcom_offset_mv;
    int16_t        vcom_step_mv;
} display_config_t;

// Section types
typedef enum : uint16_t {
    SECTION_TYPE_BOOTLOADER = 0x01,
    SECTION_TYPE_BOOTLOADER_DATA = 0x02,
    SECTION_TYPE_APPLICATION = 0x03,
    SECTION_TYPE_PLUGIN_MODULE = 0x04,
    SECTION_TYPE_EEPROM = 0x05,
} section_type_t;

// Section flags
typedef enum : uint16_t {
    SECTION_FLAGS_METADATA = 0x01,
    SECTION_FLAGS_OPTIONAL = 0x02,
} section_flags_t;

// Section reference
typedef struct {
    uint32_t        base_addr;
    uint32_t        size;
    section_type_t  type;
    section_flags_t flags;
} section_ref_t;

_Static_assert(sizeof(section_ref_t) == 12, "section_ref_t size mismatch");

// Boot data
typedef struct {
    const section_ref_t* sections;
    uint32_t             section_count;
    display_config_t     display_config;
    boot_logo_t          boot_logo;
    barcode_t            app_update_url;
} boot_data_t;

_Static_assert(sizeof(boot_data_t) == 60, "boot_data_t size mismatch");

#define G_BOOT_DATA ((const volatile boot_data_t*)(FLASH_BASE + BOOTLOADER_SIZE))
