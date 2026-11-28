# ASUS RTX 4080 SUPER Windows port changes

The immediate base is `windows/ad103-msi/uefi/ad103` from local repository
commit `ec937002dbef74de93470fae7e965efaeaa68405`. The original AD104 provenance
and notices remain in provenance.json and the notice/licence files. The sibling
reference ports and Linux admission rules are unchanged.

- Admit this ASUS 10de:2702 / 1043:8962 GPU and its captured physical PROM hash.
  Retain the AD103 16 GiB geometry; the parsed ASUS FWSEC offsets, sizes,
  interfaces and signatures match the reused transaction's expected geometry.
- Permit the captured SS1=0 entry state, retaining validity checks and equality
  to the latched SS0/SS1 at every entry boundary. The captured SEC2 CPUCTL BADF
  read is not an entry requirement: SEC2 is reset before use. Its original
  diagnostic incomplete-register flag is preserved, not reclassified as success.
- Pin all four actual driver code hashes, images, binding versions, Stop offsets,
  protocols and paths. Release GPU EDID, TextOut, GraphicsConsole, then NVIDIA
  GOP; preserve the EDID driver's console pointer connections. Verify its
  display-poll flag becomes zero after EDID Stop. No driver code/data patching.
- Use the captured single physical GOP and ownership graph. Preserve the known
  secondary USB keyboard relationships in addition to the primary host's
  narrowly bounded USB lifecycle handling. Refuse unexpected GPU owners,
  callbacks, descendants or protected graph changes.
- Keep the reference transaction's intent logging, exclusive PCI claim, FLR,
  decode restoration, Windows handoff and uncertain-DMA failure retention.
  Bind ESP access to the reviewed private partition and signed Windows loader.
- Reuse the existing AD104 host suites with this capture and memory geometry,
  including EDID identity, detach, flag and console-preservation failures.
  Bind validation reports to the exact source, binary, profile, capture and
  shared EDK2 headers before staging.
- Reuse the backup and boot manager with ASUS capture pins. The default setup
  uses one-time BootNext; recurring reservation is an explicit opt-in. Preserve Windows boot
  files and original BootOrder. No reboot is issued by setup.

An initial version 0.3.0 run recorded one successful physical transaction,
all four driver detaches, selector retention through FLR and release of DMA
mappings, followed by Windows return. Matched 8192 GEMM medians changed from
104.63 to 193.31 TFLOP/s (FP16/FP32) and 100.55 to 191.28 (BF16/FP32).
All 18 numerical checks passed with output hashes matching the stock baseline;
FP32 remained 39.44 TFLOP/s. These aggregate observations do not establish
repeated-boot reliability, physical recovery, endurance or application speedups.
Raw machine records and their fingerprints remain private. Host validation
manifests continue to identify their tests as simulated.

## Private input separation

Capture/build/PROM fingerprints are supplied through an explicitly reviewed,
ignored local manifest and generated header. The same exact-value admission
checks remain in force; missing inputs stop the build or staging. Local input
hashes are bound into the build and validation manifests. Public documentation
uses disk-selection placeholders instead of one installation's disk layout.

## 0.3.1: automatic BootNext and five-second skip window

- Shorten the EFI countdown to five seconds; keep U/S/Esc behavior and the
  ten-second power-off recovery wait. Update the manifest admission and host
  timer/cancellation checks. The GPU transaction and ownership code are unchanged.
- Add `tools/auto_boot.py` and `tools/AutoBoot.ps1`: restore Windows as the
  default BootOrder and reserve the owned one-time option at each Windows
  startup (SYSTEM task, 15-second delay). Verify files and boot identity;
  preserve another BootNext. No GPU-health or previous-result gate is used.
- Record task status separately from the historical BootOrder-mode status.
  Disabling the task cancels only the owned option/reservation. Version 0.3.1
  has host validation; the recorded physical success above used 0.3.0.
