#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$gpu = @(Get-CimInstance Win32_PnPEntity -Filter "Name = 'NVIDIA GeForce RTX 4080 SUPER'")
if ($gpu.Count -ne 1 -or $gpu[0].PNPDeviceID -notlike 'PCI\VEN_10DE&DEV_2702&SUBSYS_89621043&REV_A1\*') {
    throw 'This diagnostic is restricted to one ASUS 10de:2702 / 1043:8962 A1 GPU.'
}
$board = Get-CimInstance Win32_BaseBoard
if ($board.Product -ne 'B650M AORUS ELITE AX ICE' -or $board.Manufacturer -ne 'Gigabyte Technology Co., Ltd.') { throw 'Unexpected motherboard.' }
$bios = (Get-CimInstance Win32_BIOS).SMBIOSBIOSVersion
if ($bios -ne 'F35') { throw 'Review the diagnostic for this BIOS revision.' }
$bus = (Get-PnpDeviceProperty -InstanceId $gpu[0].PNPDeviceID -KeyName DEVPKEY_Device_BusNumber).Data
$address = (Get-PnpDeviceProperty -InstanceId $gpu[0].PNPDeviceID -KeyName DEVPKEY_Device_Address).Data
if ($bus -ne 1 -or $address -ne 0) { throw 'Expected PCI bus 1, device 0, function 0.' }
$gpuInfo = @(& nvidia-smi.exe --query-gpu=pci.bus_id,vbios_version,driver_version,memory.total --format=csv,noheader,nounits)
if ($LASTEXITCODE -ne 0 -or $gpuInfo.Count -ne 1) { throw 'Expected one NVIDIA GPU.' }
$gpuFields = $gpuInfo[0].Split(',').Trim()
if ($gpuFields[0] -ne '00000000:01:00.0' -or $gpuFields[1] -ne '95.03.44.00.B8') { throw 'Unexpected PCI location or VBIOS; review the target.' }
$systemDisks = @(Get-Disk | Where-Object IsSystem)
if ($systemDisks.Count -ne 1) { throw 'Expected one system disk.' }
$esp = @(Get-Partition -DiskNumber $systemDisks[0].Number | Where-Object {
    $_.GptType -eq '{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}' -and $_.IsSystem
})
if ($esp.Count -ne 1) { throw 'Expected one active EFI system partition on the system disk.' }
$esp = $esp[0]
$windowsPartition = Get-Partition -DriveLetter ($env:SystemDrive.TrimEnd(':'))
if ($windowsPartition.DiskNumber -ne $systemDisks[0].Number) { throw 'Windows and the system ESP are on different disks; review the boot path.' }
$sectorSize = $systemDisks[0].LogicalSectorSize
if ($sectorSize -ne 512 -or $esp.Offset % $sectorSize -or $esp.Size % $sectorSize) {
    throw 'Unexpected partition geometry.'
}
$resources = @(Get-CimAssociatedInstance -InputObject $gpu[0] -Association Win32_PNPAllocatedResource | Where-Object {
    $_.CimClass.CimClassName -eq 'Win32_DeviceMemoryAddress' -and
    ([uint64]$_.EndingAddress - [uint64]$_.StartingAddress + 1) -eq 0x1000000
})
if ($resources.Count -ne 1 -or [uint64]$resources[0].StartingAddress -gt [uint32]::MaxValue) {
    throw 'Expected a single 16 MiB, 32-bit BAR0 resource.'
}
$volumePath = '\\?\Volume{' + ([guid]$esp.Guid).ToString() + '}\'
if ($volumePath -notin $esp.AccessPaths) { throw 'GPT and volume identity differ.' }
$volume = $esp | Get-Volume
if ($volume.FileSystem -ne 'FAT32' -or $volume.SizeRemaining -lt 16MB) { throw 'Expected a FAT32 ESP with at least 16 MiB free.' }
$bootManager = $volumePath + 'EFI\Microsoft\Boot\bootmgfw.efi'
if (-not (Test-Path -LiteralPath $bootManager)) { throw 'Windows Boot Manager is not accessible.' }
$profile = [ordered]@{
    schema = 1
    device = '10de:2702'
    subsystem = '1043:8962'
    revision = 'a1'
    pci = '0000:01:00.0'
    board = $board.Product
    bios = $bios
    vbios = $gpuFields[1]
    driver_version = $gpuFields[2]
    memory_mib = [int]$gpuFields[3]
    bar0 = ('0x{0:x8}' -f [uint64]$resources[0].StartingAddress)
    esp_guid = ([guid]$esp.Guid).ToString()
    esp_partition = $esp.PartitionNumber
    esp_start_lba = [uint64]($esp.Offset / $sectorSize)
    esp_size_lba = [uint64]($esp.Size / $sectorSize)
    volume_path = $volumePath
    windows_boot_manager_bytes = (Get-Item -LiteralPath $bootManager).Length
    windows_boot_manager_sha256 = (Get-FileHash -LiteralPath $bootManager -Algorithm SHA256).Hash.ToLowerInvariant()
    secure_boot = [bool](Confirm-SecureBootUEFI)
    capture_utc = [DateTime]::UtcNow.ToString('o')
    hardware_unlock_validated = $false
}
$localDir = Join-Path $root 'local'
New-Item -Path $localDir -ItemType Directory -Force | Out-Null
$profilePath = Join-Path $localDir 'profile.json'
if (Test-Path -LiteralPath $profilePath) { throw 'local/profile.json already exists; review it before reconfiguring.' }
$profile | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $profilePath -Encoding utf8
Write-Output 'Saved local/profile.json. No GPU or boot settings changed.'
