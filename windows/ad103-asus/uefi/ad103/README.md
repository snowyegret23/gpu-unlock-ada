# ASUS RTX 4080 SUPER experimental EFI 0.3.1

See the [machine-specific README](../../README.md) for prerequisites, one-time
BootNext setup and recovery. Version 0.3.1 shortens the skip window to five seconds. The admitted target is ASUS 10de:2702 / 1043:8962
on Gigabyte B650M AORUS ELITE AX ICE F35, using reviewed CAP0001 inputs.
One physical unlock/FLR/Windows return succeeded with version 0.3.0, followed by
matched GEMM measurements. This single observation does not qualify repeated
boots or endurance; the machine README records its scope and results.

Build with `Build-Experimental.ps1`; `Build.ps1` produces only the transaction
archive. Run `tools/validate.py` against the final build before staging. All
runtime private inputs remain under `../../local`; build outputs are ignored.

[CHANGES.md](CHANGES.md) describes the ASUS adaptation. [INPUTS.md](INPUTS.md)
records firmware and board-driver evidence. Original notices, licences and
upstream hashes are retained. Legacy `GuMsi*` function/file names are internal
interfaces inherited from the reference port, not this machine's identity.
