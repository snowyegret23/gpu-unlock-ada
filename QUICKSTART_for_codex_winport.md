**GPU Unlock Windows 포팅 가이드 — 다른 시스템에서 재부팅을 최소화하기**

이 문서는 각 사용자가 자신의 NVIDIA GPU·메인보드·UEFI 환경에 맞게 Windows 포트를 만드는 개발 절차이다. Codex는 대상 PC에서 수집한 자료로 진단 도구, 하드웨어 프로필, UEFI 어댑터와 설치 도구를 수정하고 검증한다. 저장소의 기존 Windows 구현은 특정 시스템의 캡처에 연결되어 있으므로, 새 시스템의 식별 정보와 동작 조건을 먼저 확정한다.

| 대상 상태 | 준비가 끝난 뒤의 최소 부팅 계획 |
|---|---|
| 같은 시스템에서 이미 검증한 캡처·코드·에셋을 재사용할 수 있음 | 적용 1회 |
| 새 GPU·보드·UEFI 구성의 캡처가 필요함 | 진단 1회 + 적용 1회 |
| EFI 파티션 작업 또는 펌웨어 설정 변경이 필요함 | 해당 준비 작업의 부팅을 위 횟수에 추가 |

위 횟수는 각 단계의 검사가 통과했을 때의 목표다. 새로운 GPU 트랜잭션이나 드라이버 소유 관계를 구현해야 하는 대상은 추가 분석과 검증이 필요할 수 있다. 재부팅 전에 필요한 조사를 모으고, 첫 진단에서 충분한 자료를 수집한 뒤, 코드 수정과 모의 검사를 Windows에서 완료한다.

1. **대상과 재사용할 구현을 결정한다.**

    사용자가 허가한 GPU와 Windows 설치를 특정하고, 작업할 소스 버전을 고정한다. 현재 저장소의 출발점은 다음과 같다.

    | 구현 | 재사용할 부분 | 새 대상에 맞춰 검토할 부분 |
    |---|---|---|
    | `windows/ad103-msi` | 자동 실행, 내부 EFI 배치, BootNext 관리, 프로필 기반 Windows 인계 | 카드·보드·BIOS 조건, ROM·드라이버 해시, 소유 관계, 캡처와 검증 자료 |
    | `windows/ad104-msi` | UEFI 어댑터, GPU 트랜잭션, 공개된 호스트 테스트 | USB 실행 구조, 수동 진입, 고정된 하드웨어·Windows 인계 조건 |
    | `kernel/gpu_unlock`, `firmware` | 지원 칩의 트랜잭션과 고정 입력 생성 | 대상 GPU의 펌웨어·메모리 구조와 Windows 전부팅 환경에서의 적합성 |

    PCI ID, 서브시스템, 칩 리비전, VBIOS, 메모리 구성이 사용하려는 트랜잭션에 맞는지 확인한다. 기존 Linux 지원 기록은 GPU 트랜잭션 검토에 활용하고, UEFI의 장치 소유권 해제와 Windows 드라이버 인계는 대상 시스템에서 확인한다.

    이후 명령은 AD103 디렉터리 구조를 재사용해 **대상 시스템용으로 수정한 작업 사본**을 기준으로 한다. AD104 구조를 유지한다면 해당 디렉터리의 빌드·진단·테스트 경로를 사용한다. 구현별 상세 조건을 함께 읽는다. [AD103 설명](windows/ad103-msi/README.ko.md), [AD104 설명](windows/ad104-msi/README.md)

2. **Windows에서 시스템 정보와 도구를 한 번에 준비한다.**

    EFI와 UEFI 부팅 변수 작업은 관리자 PowerShell 세션에 모은다. 다음 예시의 `$PortDir`은 작업 중인 포트 디렉터리로 지정한다.

    ```powershell
    $RepoRoot = (Get-Location).Path
    $PortDir = Join-Path $RepoRoot 'windows\ad103-msi'
    $LocalDir = Join-Path $PortDir 'local'
    $Python = Get-Command python.exe -All |
        Where-Object Source -NotMatch '\\WindowsApps\\' |
        Select-Object -First 1 -ExpandProperty Source

    Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer, Product
    Get-CimInstance Win32_BIOS | Select-Object SMBIOSBIOSVersion
    Get-CimInstance Win32_VideoController |
        Select-Object Name, PNPDeviceID, DriverVersion, ConfigManagerErrorCode

    $WindowsPartition = Get-Partition -DriveLetter ($env:SystemDrive.TrimEnd(':'))
    $SystemDisk = $WindowsPartition | Get-Disk
    $SystemDisk | Select-Object Number, UniqueId, Guid, LogicalSectorSize
    Get-Partition -DiskNumber $SystemDisk.Number |
        Sort-Object Offset |
        Select-Object PartitionNumber, Guid, GptType, Offset, Size, IsSystem

    Confirm-SecureBootUEFI
    manage-bde.exe -status $env:SystemDrive
    bcdedit.exe /enum firmware /v
    nvidia-smi.exe
    ```

    대상 GPU의 정확한 PCI 위치와 BAR 리소스는 PNP 할당 리소스에서도 확인한다. 여러 GPU가 있으면 진단·해제·벤치마크의 대상이 같은 장치인지 확인한다.

    실제 Python, MinGW-w64 GCC와 같은 디렉터리의 `ar`·`nm`, MSVC x64 링크 도구를 준비한다. 사용할 GCC 실행 파일의 버전을 확인해 `$Gcc`에 지정한다. Windows PowerShell 5.1은 일부 큰 16진수 리터럴을 음수로 해석하므로 주소 변환에는 `[Convert]::ToUInt64(value, 16)`처럼 형식을 명시한다.

    생성할 펌웨어 입력은 `make assets`의 고정 버전·해시 검증 절차를 따른다. Linux/WSL에서 생성한 필요한 파일과 라이선스를 대상 포트의 에셋 디렉터리에 준비한다. 대상 칩에 필요한 에셋 이름·크기·해시는 해당 트랜잭션과 프로필 코드에서 대조한다. [입력 생성 설명](firmware/README.md)

3. **EFI와 정상 Windows 부팅 경로를 먼저 확정한다.**

    Windows가 사용하는 시스템 디스크에서 `IsSystem = True`이고 GPT 유형이 `{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}`인 EFI 파티션을 찾는다. 여러 디스크가 있으면 Windows 설치와 해당 EFI의 관계를 확인한다.

    필요한 여유 공간은 EFI 실행 파일, 에셋, 라이선스, 로그를 합산해 계산한다. 현재 AD103 설치 도구는 이 합계에 로그용 4MiB를 더한다. 기존 EFI가 충분하면 그대로 사용하고, 부족하면 사용자가 선택한 파티션 조정 방법으로 먼저 준비한다. 파티션 이동·확장 후 Windows 정상 부팅과 FAT32 파일시스템 크기를 확인한다.

    파티션 번호·GUID·시작 LBA·크기 LBA·논리 섹터 크기를 함께 기록한다. LBA는 실제 섹터 크기를 기준으로 계산하고, 구현이 지원하는 섹터 크기와 대조한다. 접근 경로는 `\\?\Volume{현재-EFI-GUID}\` 형식으로 정규화한다.

    UEFI의 Windows 항목이 같은 설치를 중복해서 가리키면 로더 경로, GPT 정보와 부가 로드 데이터의 용도를 확인해 중복만 정리한다. 정상적인 멀티부팅에서는 사용할 Windows 항목을 명시적으로 선택하도록 관리자를 구성한다. EFI 변경 후 UEFI 항목에 이전 파티션 길이가 남아 있으면 현재 정보로 갱신하고 읽어 확인한다.

    현재 Windows 로더의 크기·SHA-256·서명을 기록한다. 실험 EFI의 서명 정책과 Secure Boot 상태를 확인하고 필요한 설정 변경을 준비 단계에 모은다. BitLocker를 사용하는 시스템은 복구 키 접근과 해당 PC의 부팅 설정 변경 절차를 확인한다. 원래 Windows 부팅 항목, 프로필과 UEFI 변수의 복원에 필요한 소형 기록도 보관한다.

4. **첫 부팅 전에 대상용 읽기 전용 진단을 만든다.**

    AD103의 `tools/Configure.ps1`, `uefi/diagnostic/Build.ps1`와 진단 소스에는 참조 GPU·보드의 조건이 들어 있다. 수집한 대상 정보에 맞춰 프로필 생성과 식별 검사를 이식한다. 분석기와 부팅 관리자도 같은 대상으로 연결한다.

    진단은 할당된 PCI 리소스와 대상 칩에서 검토한 읽기 범위 안에서 동작하도록 한다. 한 번의 캡처에 다음 자료가 모두 포함되게 준비한다.

    - PCI 구성, BAR, 장치 경로, GPU·서브시스템·리비전 정보
    - 물리 PROM과 캐시된 EFI ROM, 각 데이터의 길이와 해시
    - GPU의 GOP·콘솔·그래픽 드라이버 이미지와 관련 코드
    - 프로토콜 핸들, 컨트롤러·자식 관계, 소유권과 런타임 그래프
    - 대상 칩의 초기 상태, 메모리 구성, 실행 환경과 실패 단계
    - 캡처 완결성, 빌드 ID, 오류·잘림 여부와 각 자료의 검증 값

    파티션 프로필에는 현재 EFI의 GUID·번호·시작 위치·크기와 Windows 로더 정보를 넣는다. `Configure.ps1`이 반환하는 `volume_path`가 드라이브 문자라면 실제 볼륨 GUID 경로로 정규화한다.

    진단의 호스트 테스트와 PE 검사를 먼저 통과시킨다. 대상 프로필로 이식한 AD103 구조에서는 다음 순서로 준비한다.

    ```powershell
    & (Join-Path $PortDir 'tools\Configure.ps1')
    # 생성된 대상 프로필과 볼륨 GUID 경로를 검토한다.
    & (Join-Path $PortDir 'uefi\diagnostic\Build.ps1') -Python $Python
    & (Join-Path $PortDir 'tools\Probe.ps1') stage
    & (Join-Path $PortDir 'tools\Probe.ps1') arm
    ```

    정상 Windows를 기본 부팅 경로로 두고 진단만 BootNext로 예약한다. 예약과 파일 해시를 읽어 확인한 뒤 진단 부팅 1회를 수행한다. 같은 시스템의 유효한 캡처를 재사용할 수 있으면 6단계로 진행한다. [진단 구현](windows/ad103-msi/uefi/diagnostic/README.md)

5. **진단 부팅 1회에서 자료를 수집하고 Windows로 돌아온다.**

    ```powershell
    shutdown.exe /r /t 0
    ```

    Windows 복귀 후 `Probe.ps1 collect`와 `Probe.ps1 cancel`을 실행한다. 캡처가 실제 대상과 빌드 ID에 대응하고, 필요한 데이터가 완결됐는지 확인한다. 원본 캡처는 보존하고 ROM·드라이버 코드·구조화된 요약을 추출한다.

    빠진 자료가 있으면 다음 진단에서 필요한 항목을 모두 수집하도록 진단을 수정한다. 이후 코드 분석·이식·모의 검증은 이 Windows 세션에서 진행한다. 캡처와 분석기, 빌드 프로필을 연결하는 기준을 참고한다. [AD103 분석기](windows/ad103-msi/uefi/diagnostic/tools/analyze.py), [AD104 캡처 추출기](windows/ad104-msi/tools/extract_private_capture.py)

6. **캡처를 근거로 GPU 트랜잭션과 Windows 인계를 이식한다.**

    | 수정 지점 | 대상 시스템에서 확인할 근거 |
    |---|---|
    | `profile.c`, `checks.c` | GPU 식별, ROM·FWSEC, 메모리 구조, 초기 상태와 에셋 일치 |
    | `msi_release.c` | 실제 드라이버 코드, 컨트롤러·자식 소유 관계, 해제 순서와 오류 복구 |
    | `port.c`, `compat.c` | PCI·MMIO 접근, DMA 매핑·수명, 타임아웃, FLR, Windows 인계 |
    | `vendor/` | 대상 칩과 펌웨어 버전에 맞는 기존 트랜잭션 |
    | `boot_io.c`, `boot_profile.h` | 현재 EFI, 로그·에셋 경로, Windows 로더 검증, 자동 진입 |
    | `probe_boot.py`, `unlock_boot.py`, `backup_firmware.py` | 대상 프로필, 캡처 해시·경로, 에셋, 부팅 항목 소유권과 취소 |

    대상의 값으로 검증 조건과 테스트 입력을 함께 갱신한다. 고정해야 하는 식별 정보와 실행 시 캡처해 복원해야 하는 상태를 코드에서 명확히 한다. 참조 보드의 드라이버 오프셋과 해시를 새 캡처에 연결하고, 모든 GPU 접근을 선택한 장치로 한정한다.

    무입력 실행이 목표라면 EFI의 기본 동작을 대기 후 1회 시도로 구성하고, 건너뛰기·취소 경로도 구현한다. GPU 변경 전 거부, 드라이버 해제 중 실패, GPU 변경 후 실패와 DMA 정리 실패를 각각 다룬다. 성공 경로는 최종 하드웨어 확인, 자원 정리, 검증된 Windows 이미지로의 인계까지 연결한다.

7. **첫 적용 부팅 전에 빌드·모의 검사·기준 성능 측정을 끝낸다.**

    이식한 AD103 구조의 빌드 예시는 다음과 같다.

    ```powershell
    & (Join-Path $PortDir 'uefi\ad103\Build-Experimental.ps1') `
        -Gcc $Gcc -Python $Python
    ```

    공개된 AD104 테스트를 대상 코드와 캡처에 맞춰 재사용한다. 진입 조건, 트랜잭션, 소유권 해제, 애플리케이션 흐름과 부팅 I/O를 모두 검사한다. 테스트를 실행하는 드라이버 스크립트도 해당 타깃의 도구 경로와 입력을 사용하도록 맞춘다. [호스트 테스트](windows/ad104-msi/tests), [테스트 실행 예제](windows/ad104-msi/Test-Experimental.ps1)

    특히 잘못된 파티션·로더·에셋의 거부, 무입력 시작과 취소, 로깅 실패, 중간 실패의 자원 수명, Windows 인계를 검사한다. PE의 x64 EFI 형식, 재배치, 임포트, 스택 사용량도 확인한다.

    `validation-manifest.json`은 실제 테스트 결과와 소스·프로필·헤더·바이너리 해시를 연결해 생성한다. 코드와 입력이 동일한 검사 결과는 해시를 대조해 재사용할 수 있다. 대상이나 동작이 바뀐 부분의 검사는 새 입력으로 실행한다. 새 타깃의 캡처 해시와 ROM 보존 검증도 설치 도구까지 연결한다.

    적용 전 성능은 해제가 적용되지 않은 상태를 확인한 뒤 동일 GPU·드라이버·라이브러리·전력 제한에서 수치 검사와 함께 측정한다. 같은 조건과 실행 상태가 확인된 기존 측정은 재사용할 수 있다. `$BenchPython`에는 CUDA 지원 PyTorch 환경의 Python을, `$RunDir`에는 이번 측정 디렉터리를 지정한다. 벤치마크의 cuBLAS DLL 요구와 해당 환경을 대조한다. 여러 GPU에서는 벤치마크의 대상 선택도 조정한다.

    ```powershell
    & $BenchPython -B -X utf8 (Join-Path $RepoRoot 'windows\ad104-msi\benchmark.py') `
        --out (Join-Path $RunDir 'stock.json') --label stock `
        --size 4096 --samples 15 --batch 5 --warmup 1
    ```

8. **검증된 파일을 배치하고 첫 BootNext를 예약한다.**

    ```powershell
    & (Join-Path $PortDir 'tools\Unlock.ps1') stage
    & (Join-Path $PortDir 'tools\Unlock.ps1') arm
    & (Join-Path $PortDir 'tools\Unlock.ps1') status
    ```

    `stage`는 검증된 빌드와 에셋을 선택한 EFI에 배치하고, `arm`은 도구가 소유하는 새 부팅 항목을 BootNext로 예약한다. 현재 Windows 항목과 다른 일회성 예약의 소유 관계를 확인한다. 기존 설치의 상태 파일이 있으면 그 설치의 예약을 먼저 정리하고 원본 기록을 보관한다.

    계속 자동 적용하려면 Windows 시작 시 BootNext를 재예약하는 도구를 함께 준비한다. 다음 예제는 이식한 AD103 관리자의 API를 사용하는 `tools/auto_boot.py`의 출발점이다. 소스와 설치 상태를 검증하고, 다른 BootNext 예약은 보존한다. 대상 포트에서 API나 상태 형식이 바뀌었으면 예제도 함께 맞춘다.

    ```python
    from datetime import datetime, timezone
    import re
    import struct

    import probe_boot as probe
    import unlock_boot as unlock

    profile, volume = probe.environment()
    firmware = unlock.Firmware()
    state = probe.read_json(unlock.STATE)
    order, entries, candidate = probe.inventory(firmware, profile)
    name = state.get("boot_option")
    if state.get("persistent") or not re.fullmatch(r"Boot8F[89A-F][0-9A-F]", name or ""):
        raise ValueError("Expected an owned one-time installation")
    if order.hex() != state["boot_order"] or candidate[0] != state["windows_option"]:
        raise ValueError("Review changed Windows boot selection")
    expected = unlock.experimental_option(candidate[1])
    if state["option_hex"] != expected.hex() or firmware.read(name) != expected:
        raise ValueError("Owned EFI option changed")
    if firmware.read("SecureBoot") != b"\0":
        raise ValueError("Review changed Secure Boot policy")

    binary, manifest = unlock.verified_build()
    folder = volume / "EFI/gpu-unlock"
    unlock.check_assets(folder / "assets")
    if (state["sha256"] != manifest["sha256"]
            or (folder / unlock.BINARY).read_bytes() != binary
            or probe.read_json(folder / "manifest.json") != manifest):
        raise ValueError("Staged installation differs")

    token = struct.pack("<H", int(name[4:], 16))
    next_boot = firmware.read("BootNext")
    if next_boot is None:
        if firmware.read("BootNext") is not None:
            raise ValueError("BootNext changed during inspection")
        firmware.write("BootNext", token)
    observed_next = firmware.read("BootNext")
    probe.save_json(probe.LOCAL / "auto-boot-status.json", {
        "utc": datetime.now(timezone.utc).isoformat(),
        "boot_current": (firmware.read("BootCurrent") or b"").hex(),
        "current_boot_used_unlock": firmware.read("BootCurrent") == token,
        "boot_next": observed_next.hex() if observed_next else None,
        "next_unlock_reserved": observed_next == token,
        "other_bootnext_preserved": next_boot not in (None, token),
    })
    ```

    예제의 예약 로직은 모의 펌웨어로 소유 항목 일치, 빈 BootNext, 이미 예약된 자기 항목, 다른 예약 보존과 변경된 설치 거부를 검사한다. 대상 PC에서는 첫 적용 전에 직접 실행해 파일 접근과 예약 읽기 검증까지 확인한다.

    ```powershell
    $AutoHelper = Join-Path $PortDir 'tools\auto_boot.py'
    $TaskName = 'GpuUnlock-' + (Split-Path $PortDir -Leaf)
    & $Python -B -X utf8 $AutoHelper
    if ($LASTEXITCODE -ne 0) { throw '자동 예약 도구를 확인해야 합니다.' }

    $Action = New-ScheduledTaskAction -Execute $Python `
        -Argument ('-B -X utf8 "' + $AutoHelper + '"')
    $Trigger = New-ScheduledTaskTrigger -AtStartup
    $Trigger.Delay = 'PT15S'
    $Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
    Register-ScheduledTask -TaskName $TaskName -Action $Action `
        -Trigger $Trigger -User SYSTEM -RunLevel Highest -Settings $Settings `
        -Description 'Reserve the verified GPU Unlock EFI for the next boot.'
    ```

    기존에 같은 이름의 작업이 있으면 실행 경로와 소유 설치를 먼저 확인한다. 시작 작업에 사용하는 설치 경로와 Python은 재부팅 후에도 접근 가능한 위치에 두고, 관리자 권한으로 실행할 파일의 쓰기 권한도 관리한다. BootNext 방식의 상태는 `auto-boot-status.json`과 작업 스케줄러에서 확인한다. 기존 `Unlock.ps1 status`의 `every_boot_enabled` 필드는 BootOrder 방식에 해당한다.

9. **적용 부팅 1회에서 실행·Windows 복귀·자동 재예약을 확인한다.**

    현재 EFI와 스테이징 파일, 무입력 진입 설정, Windows 인계 경로, 첫 BootNext와 시작 작업의 준비 상태를 함께 확인한다. 대상이 냉간 시작 조건을 요구하면 계획한 적용 부팅을 완전 종료 후 전원 켜기로 수행한다. 일반 재시작이 허용되는 대상은 다음 명령을 사용할 수 있다.

    ```powershell
    shutdown.exe /r /t 0
    ```

    Windows로 돌아온 뒤 시작 작업이 실행될 시간을 주고 다음을 확인한다.

    - 이번 BootCurrent가 설치한 GPU Unlock 항목과 일치함
    - 새 실행 로그에 트랜잭션 성공, 최종 읽기 확인과 정상 자원 정리가 기록됨
    - 대상 GPU의 Windows 오류 코드가 0이고 NVIDIA 드라이버가 정상 동작함
    - 시작 작업이 성공했고 다음 BootNext가 같은 설치로 재예약됨
    - 적용 전과 같은 연산에서 수치 검사와 성능 비교가 완료됨

    ```powershell
    & (Join-Path $PortDir 'tools\Unlock.ps1') collect
    Get-Content -Raw -LiteralPath (Join-Path $LocalDir 'auto-boot-status.json')
    Get-ScheduledTask -TaskName $TaskName
    Get-ScheduledTaskInfo -TaskName $TaskName
    Get-CimInstance Win32_VideoController |
        Select-Object Name, DriverVersion, ConfigManagerErrorCode
    nvidia-smi.exe

    & $BenchPython -B -X utf8 (Join-Path $RepoRoot 'windows\ad104-msi\benchmark.py') `
        --out (Join-Path $RunDir 'unlocked.json') --label unlocked `
        --size 4096 --samples 15 --batch 5 --warmup 1
    ```

    상태 파일의 시각과 실행 로그가 이번 부팅에서 생성됐는지 확인한다. 실제 부팅 선택은 UEFI 변수를 다시 읽어 대조한다. 비교할 성능 수치는 GPU·드라이버·연산·라이브러리·전력 조건이 같은 측정끼리 사용하고 수치 검사 결과를 함께 기록한다.

10. **실패한 단계만 수정하고, 완료 범위를 명확히 기록한다.**

    | 관찰 | 다음 확인 |
    |---|---|
    | 새 로그가 없고 BootCurrent가 Windows임 | BootNext, UEFI 항목의 경로·소유권, 서명 정책 |
    | GPU 변경 전 식별·프로필 검사에서 거부됨 | 실제 캡처와 프로필, 파티션·로더·에셋 차이 |
    | 소유권 해제 또는 GPU 트랜잭션 중 실패함 | 마지막 성공 단계, 타임아웃, 장치 경로, 자원 수명 |
    | Windows 복귀 후 드라이버 오류 또는 수치 불일치 | 인계·정리 상태와 동일 입력의 결과 비교 |
    | 실행은 성공했지만 다음 예약이 없음 | 작업 실행 결과, 설치 경로·권한, 바뀐 부팅 순서나 다른 BootNext |

    부팅 실패의 원인을 그대로 둔 채 반복 재시작하지 말고, 증거에 맞는 소스·입력·설정을 수정한 뒤 관련 검사를 실행한다. EFI 단계에서 Windows가 돌아오지 않을 때 사용할 완전 종료와 정상 Windows 선택 절차를 대상 포트의 복구 경로에 마련한다. 현재 AD103 참조는 4분 뒤 완전 종료, 10초 대기, Windows Boot Manager 선택을 안내한다.

    자동 적용을 해제할 때는 자신이 등록한 시작 작업의 경로를 확인해 중지·삭제한 뒤 설치 도구로 예약을 취소한다.

    ```powershell
    Get-ScheduledTask -TaskName $TaskName | Select-Object -ExpandProperty Actions
    Stop-ScheduledTask -TaskName $TaskName
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    & (Join-Path $PortDir 'tools\Unlock.ps1') cancel
    ```

    완료 보고에는 대상 GPU·보드·BIOS·Windows·드라이버, 코드·프로필·바이너리 해시, 실제 성공 부팅 횟수, 트랜잭션·Windows 복귀·다음 예약, 수치·성능 결과를 남긴다. 반복 냉간 부팅과 장기 안정성은 수행한 범위만 명시한다. 원본 ROM·드라이버 캡처와 머신 고유 자료는 로컬에 보존하고, 공유할 보고서는 공개 가능한 요약과 재현 절차로 작성한다.

소스의 역할과 성공 조건을 더 확인하려면 Windows 포트 설명과 공통 검증 문서를 참고한다. [AD103 Windows 포트](windows/ad103-msi/README.ko.md), [AD104 Windows 포트](windows/ad104-msi/README.md), [검증과 결과 해석](docs/testing.md)
