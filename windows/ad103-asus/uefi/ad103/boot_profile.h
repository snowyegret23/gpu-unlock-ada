/* SPDX-License-Identifier: GPL-2.0-only */
/* Keep the local ESP identifier out of the public source tree. */
#pragma once
#if defined(GU_HOST_TEST_PROFILE)
#define GU_WINDOWS_PARTITION_INITIALIZER {0x11111111,0x2222,0x3333,{0x84,0x44,0x55,0x66,0x77,0x88,0x99,0xaa}}
#define GU_WINDOWS_PARTITION_NUMBER 1u
#define GU_WINDOWS_START_LBA 2048ULL
#define GU_WINDOWS_SIZE_LBA 409600ULL
#define GU_WINDOWS_IMAGE_BYTES 3086680u
#define GU_WINDOWS_IMAGE_SHA256 "2d60a2203865122dad22772136b3d905167d9dcf926d602bb5f48b3b6668abec"
#else
#include "../../local/unlock-boot-profile.h"
#if !defined(GU_WINDOWS_PARTITION_INITIALIZER) || !defined(GU_WINDOWS_PARTITION_NUMBER) || \
    !defined(GU_WINDOWS_START_LBA) || !defined(GU_WINDOWS_SIZE_LBA) || \
    !defined(GU_WINDOWS_IMAGE_BYTES) || !defined(GU_WINDOWS_IMAGE_SHA256)
#error "Configure the reviewed ESP and Windows image in local/unlock-boot-profile.h before building."
#endif
#endif
