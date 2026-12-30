#pragma once

#include <stdint.h>

#define HARDWARE_ID_SIZE     10
#define SECTION_VERSION_SIZE 10
#define SECTION_CRC_SIZE     (sizeof(uint32_t))

typedef struct __attribute__((packed)) {
    char hardware_id[HARDWARE_ID_SIZE] __attribute__((nonstring));
    char version[SECTION_VERSION_SIZE] __attribute__((nonstring));
} section_metadata_t;

_Static_assert(sizeof(section_metadata_t) + SECTION_CRC_SIZE == SECTION_METADATA_SIZE,
               "section_metadata_t + CRC size must match SECTION_METADATA_SIZE");
