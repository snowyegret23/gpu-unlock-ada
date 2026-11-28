# Reviewed local inputs

All binaries below remain under the ignored `../../local` directory. They are
not redistributed with this source port. SHA-256 pins are enforced at build,
validation or staging as appropriate.

## Capture and physical ROM

The complete read-only diagnostic capture, physical PROM, cached EFI ROM,
partition profile and their fingerprints remain private. Keep the reviewed
capture at `../../local/captures/CAP0001.JSON`. After reviewing the capture and
firmware compatibility, create `../../local/reviewed-inputs.json` with:

```json
{
  "schema": 1,
  "reviewed": true,
  "capture_sha256": "<SHA-256 of the reviewed capture file>",
  "capture_build_id": "<build ID of the diagnostic that produced that capture>",
  "physical_prom_sha256": "<SHA-256 of the reviewed complete physical PROM>"
}
```

Placeholders are deliberately rejected. Do not populate these fields merely
to bypass a failed check. A different capture requires reviewing identity,
firmware geometry, driver ownership/code and the host fixtures before use.
`Build.ps1` generates the private `reviewed-inputs.h` only when absent, and
refuses an existing header that disagrees. The build, validation and staging
manifests bind both private files. No private hash is replaced with a wildcard.
`BackupFirmware.ps1 create` preserves the exact reviewed capture and ROMs in
`../../local/firmware-backups/ad103-reviewed`; `verify` checks them again.
The private header, capture, backup, build outputs and installation logs must
remain untracked. Firmware/vendor source hashes below identify public inputs.

The ASUS FWSEC descriptor parses to image offset 0x45b48, size 0x10500,
IMEM size 0xf700, DMEM data offset 0xf700/size 0xd80, PKC 0xb24,
interface 0x1c, ucode ID 9, engine 0x400, two signatures/version mask 3,
signature offset 0x45848 and 768 signature bytes. This matches the reference
AD103 parser's expected layout; PROM identity is separately pinned.

## NVIDIA 610.43.03 assets

Original mirror links from the 4080S repository were unavailable or failed
pinned verification. Inputs were obtained from NVIDIA directly. No checksum
requirement was weakened, and the Linux installer was never executed.

- [Kernel source archive](https://download.nvidia.com/XFree86/NVIDIA-kernel-module-source/NVIDIA-kernel-module-source-610.43.03.tar.xz):
  SHA-256 `7e118923c7a23edc36114d63273a46e3e04e9af98695a42203e7ac2dfe9fc1dc`.
  The repository's `firmware/extract_boot_assets.py` verifies the generated
  AD102 source files and extracts the booter/GSP boot descriptor and code.
- [Linux installer archive](https://download.nvidia.com/XFree86/Linux-x86_64/610.43.03/NVIDIA-Linux-x86_64-610.43.03.run):
  SHA-256 `45e2d4c134a23c35e50f253a4aa63e7e5e8d17e3d185d4a07c8a58e9612ed392`.
  The shell header's skip=1022 places the zstd tar payload at byte 160635.
  Only `firmware/gsp_ga10x.bin` and `LICENSE` were extracted with Python 3.14
  tarfile streaming, without running shell code or extracting arbitrary paths.
- The repository's `firmware/generate_v67.py:build_ad102_payload` generates the
  pinned four-PLM payload. All six final files (including NVIDIA licence) match
  the size/SHA-256 table in `../../tools/unlock_boot.py` exactly.

## Gigabyte F35 EDID driver review

The official [F35 BIOS archive](https://download.gigabyte.com/FileList/BIOS/mb_bios_b650m-aorus-elite-ax-ice_8arpl238_f35.zip)
was read offline. BIOS image SHA-256:
`fd2f6d2e66d8a20f12cf76919e02b726301b740ff9eabe93312f418f6e5e19f9`.
It was not executed or flashed. PE images extracted with uefi_firmware 1.17
were mapped by section RVA and examined using capstone 5.0.9. The three board
GPU-consumer code hashes all match the live UEFI capture exactly.

Driver 135, file GUID c7a7030c-c3d8-45ee-bed9-5d9e76762953, owns standard
[EFI_EDID_DISCOVERED_PROTOCOL](https://github.com/tianocore/edk2/blob/master/MdePkg/Include/Protocol/EdidDiscovered.h)
on the GPU child. Its Stop callback at RVA 0x14b8 first opens that protocol
with GET_PROTOCOL; success clears its display-poll byte at RVA 0x54d1 and
closes only this controller's EDID open. Pointer Stop branches are bypassed.
Display callbacks check the flag before using display state. The port pins
that code and the referenced GUID at RVA 0x5000, reads back the flag after
Stop, and checks that console pointer opens remain. Runtime driver memory is
not unloaded. This is offline code evidence, not a physical detach result.
