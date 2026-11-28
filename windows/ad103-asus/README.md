# ASUS RTX 4080 SUPER / Gigabyte B650M Windows 포트

대상은 `10de:2702 / 1043:8962`, A1, VBIOS `95.03.44.00.b8`,
Gigabyte B650M AORUS ELITE AX ICE BIOS F35이다. 읽기 전용 진단 CAP0001을
기반으로 언락 트랜잭션과 네 드라이버의 GPU 소유권 해제를 이식했다.
**초기 버전에서 실제 언락·GPU 리셋·Windows 복귀를 한 차례 확인했다.**
해당 검증에서 네 드라이버 해제, SS0/SS1 적용 및 리셋 후 유지, DMA 정리를
확인했다. 선택적으로 Windows 시작 시 다음 BootNext를 자동 예약할 수 있다.
기본 BootOrder는 Windows Boot Manager로 유지하며 EFI 대기 시간은 5초이다.
GPU 모델명만 일치하는 다른 시스템에는 적용하지 않는다.

부팅 전에 [Windows 설치 USB의 CMD 복구 절차](RECOVERY_WINPE.ko.md)를
USB나 다른 기기에 보관한다. 이 포트는 VBIOS를 플래시하지 않는다.

`../ad103-msi`의 Windows AD103 트랜잭션과 부팅 관리 코드를 기반으로 한다.
`gpu-unlock-4080s`의 Zotac `19da:4702`/Intel GOP 조건은 이 시스템과 다르므로
그 ROM 해시나 소유권 해제 조건을 그대로 사용하지 않았다.
EDK2 헤더는 `../ad103-msi/uefi/vendor/edk2`의 고정 입력을 공유한다.
자세한 변경 및 근거는 [CHANGES.md](uefi/ad103/CHANGES.md)와
[입력 출처](uefi/ad103/INPUTS.md)에 기록했다.

## 단일 시스템에서 관찰한 초기 적용 결과

동일한 스크립트·cuBLAS·드라이버·320W 전력 제한으로 4096/8192 크기를
번갈아 3회씩 측정했다. 아래는 **8192 행렬곱, 3회 중앙값, TFLOP/s**이다.

| 모드 | 적용 전 | 적용 후 | 변화 |
|---|---:|---:|---:|
| FP32 | 39.44 | 39.44 | -0.01% |
| FP16 입력 / FP32 누적 | 104.63 | 193.31 | +84.77% |
| BF16 입력 / FP32 누적 | 100.55 | 191.28 | +90.24% |

18개 계산 검증을 모두 통과했고 출력 해시도 적용 전과 일치했다.
원시 캡처·장치 식별값·실행 로그는 개인 보관 자료이며 이 공개 소스에는 포함하지 않는다.
이 결과는 한 번의 부팅과 짧은 행렬곱 측정에 한정한다. 반복 부팅·장시간 안정성이나
실제 AI 애플리케이션 속도는 별도 검증이 필요하다. 온도와 클럭은 고정하지 않았다.

## 빌드와 검증

관리자 PowerShell에서 이 폴더를 기준으로 실행한다. Python 3.14, GCC x64,
MSVC x64와 Windows SDK가 필요하다. 대상 시스템의 `local/profile.json`,
검토한 CAP0001, 원본 PROM 백업과 고정된 610.43.03 자산을 사용한다.
[개인 입력 준비](uefi/ad103/INPUTS.md)에 따라 `local/reviewed-inputs.json`을
별도로 작성해야 한다. 검토하지 않은 입력이나 예시 값으로는 빌드·예약할 수 없다.
프로필을 자동 갱신해 호환성 검사를 우회하지 않는다.

```powershell
$Python = Get-Command python.exe -All | Where-Object Source -NotMatch '\\WindowsApps\\' |
    Select-Object -First 1 -ExpandProperty Source
$Gcc = (Get-Command gcc.exe -ErrorAction Stop).Source
.\tools\BackupFirmware.ps1 verify
.\uefi\ad103\Build-Experimental.ps1 -Python $Python -Gcc $Gcc
& $Python -B -X utf8 .\uefi\ad103\tools\validate.py --gcc $Gcc
```

검사는 캡처한 PROM/드라이버 코드/소유 관계를 사용하는 호스트 모의 실행이다.
트랜잭션, 진입 거부 조건, EDID/콘솔 해제, 앱 흐름, 실제 ESP에서 복사한
Windows 로더를 이용한 파일 입출력을 검사한다. **모의 실행 통과는 실제 언락
성공을 의미하지 않는다.** 빌드와 검증 manifest가 같은 소스/EFI/프로필을
가리켜야 설치 및 예약이 허용된다. `local`과 `build` 출력은 Git에서 제외한다.

## 다음 부팅 1회 적용

Secure Boot가 꺼진 상태에서 다음을 실행한다. BIOS 키 삭제나 TPM 초기화는
필요하지 않다. 기존 BootNext가 있으면 덮어쓰지 않는다.

```powershell
Confirm-SecureBootUEFI  # False
.\tools\Unlock.ps1 stage
.\tools\Unlock.ps1 arm
.\tools\Unlock.ps1 status
```

이 명령은 재부팅하지 않는다. 내부 ESP의 `EFI\gpu-unlock`에 EFI와 자산을
설치하고 BootNext로 한 번만 예약한다. Windows Boot Manager 파일/항목과
BootOrder는 보존한다. 자동 예약 작업이 이미 켜져 있으면 아래의 `AutoBoot.ps1 disable`로
작업과 소유 예약을 정리한 뒤 수동 1회 적용을 준비한다.

작업을 저장한 후 재부팅한다. EFI의 5초 대기 중 **S 또는 Esc**로 건너뛰거나
**U**로 즉시 시작할 수 있다. 무입력이면 한 번 시도한다. GOP 해제 뒤 화면이
멈추거나 꺼질 수 있으며, 화면만으로 진행 여부를 판단하지 않는다.
4분 이상 Windows로 돌아오지 않으면 전원을 완전히 끄고 10초 이상 기다린 뒤
Windows Boot Manager로 부팅하고 로그를 확인한다. 자동 재시도하지 않는다.

실행 전 검사 실패/건너뛰기는 검증된 Windows 로더로 인계한다. GPU 소유권 해제나
GPU 쓰기 후 실패하면 불확실한 DMA 메모리를 해제하지 않고 정지한다.
이 경우에도 Windows로 복귀한 뒤 새 적용을 예약하기 전에 로그를 검토한다.

## 매 부팅 BootNext 자동 예약

관리자 PowerShell에서 실행한다. 검증된 EFI 빌드와 자산이 준비돼 있어야 한다.

```powershell
.\tools\AutoBoot.ps1 enable
.\tools\AutoBoot.ps1 status
```

`GpuUnlock-ad103-asus-BootNext` 작업이 Windows 시작 15초 뒤 SYSTEM 권한으로
실행된다. 로그인은 필요하지 않으며 **GPU 상태와 직전 언락 결과는 검사하지 않는다**.
설치된 EFI·자산·Windows 로더·소유 부팅 항목을 확인한 뒤 빈 BootNext에만 예약한다.
이미 같은 항목이 예약되어 있으면 그대로 두고, 다른 BootNext가 있으면 덮어쓰지 않는다.
기본 부팅 순서는 Windows Boot Manager로 유지한다. `Unlock.ps1 status`의
`every_boot_enabled`는 BootOrder 방식만 뜻하므로 이 설정은 `AutoBoot.ps1 status`로 확인한다.

BootNext는 EFI 실행 전에 소비된다. 따라서 언락이 멈춘 뒤 전원을 끄고 다시 켜면
기본 Windows 경로를 사용할 수 있다. Windows가 시작되면 성공 여부와 관계없이
다음 BootNext가 다시 예약된다. 계속 건너뛰려면 아래 명령으로 작업과 예약을 해제한다.

```powershell
.\tools\AutoBoot.ps1 disable
```

[UEFI BootNext 동작](https://uefi.org/specs/UEFI/2.10_A/03_Boot_Manager.html),
[Windows 시작 트리거](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasktrigger?view=windowsserver2025-ps).

## Windows 복귀 후

```powershell
.\tools\Unlock.ps1 collect
```

자동 예약을 유지할 때는 `collect`만 실행한다. 수동 1회 적용을 정리할 때만
`Unlock.ps1 cancel`을 사용한다. `cancel`은 소유 부팅 항목도 삭제하므로 자동
예약 중에는 `AutoBoot.ps1 disable`로 작업부터 해제한다.

로그는 `local/unlock-runs/RUN????.TXT`에 보관된다. 트랜잭션/FLR/Windows 인계
로그와 장치 상태를 확인하고, 적용 전 기준 측정과 같은 스크립트/조건으로
측정해야 적용 여부와 성능 차이를 평가할 수 있다.
전원 종료 또는 이후 부팅에서 임시 언락 상태가 유지된다고 가정하지 않는다.

읽기 전용 진단을 다시 준비하려면 기존 `tools/Probe.ps1`과
`uefi/diagnostic/Build.ps1`을 사용한다. 새 캡처가 기존 핀과 다르면 먼저 이식
근거를 검토하며, 파일 이름만 바꾸거나 해시만 갱신해서 적용하지 않는다.
