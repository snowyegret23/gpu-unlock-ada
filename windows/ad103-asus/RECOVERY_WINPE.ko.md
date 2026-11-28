# GPU Unlock 실험 후 Windows 부팅 복구

Windows 설치 USB로 부팅하고 **Shift+F10**으로 연 **CMD**에서 사용하는 절차다.
명령은 단계별로 실행하고 결과를 확인한다. 전체 문서를 한 번에 붙여넣지 않는다.
이 파일은 미리 USB나 다른 기기에도 보관한다.

## 1. 먼저 시도할 복구

GPU 작업 직후 화면이 멈췄다면 전원을 완전히 끄고 10초 이상 기다린다.
다시 켜면서 펌웨어 부팅 메뉴에서 내부 SSD의 **Windows Boot Manager**를 직접 선택한다.
이 방법으로 Windows가 시작되면 아래의 디스크 복구는 생략하고 8절로 간다.

| 증상 | 진행할 단계 |
|---|---|
| 진단/언락 EFI로 반복 진입하거나 그 화면에서 멈춤 | 완전 종료 → Windows Boot Manager 선택 → 필요하면 2~5절 |
| Windows Boot Manager는 있지만 BCD·부팅 파일 오류가 남음 | 2~5절 후 6절 |
| Windows Boot Manager 항목 자체가 없음 | 6절의 파일 복구 후 7절 |
| BIOS 화면과 설치 USB 화면도 나오지 않음 | 이 CMD 절차를 사용할 수 없다. 전원·디스플레이·하드웨어 상태부터 확인 |

이 도구의 GPU 변경은 VBIOS 플래시가 아닌 임시 상태 변경이다. 완전 종료는
실패한 GPU 상태를 벗어나기 위한 첫 조치이며, 부팅 변수나 손상된 파일을 복구하지는 않는다.
반대로 `bcdboot`는 GPU 상태를 복구하는 명령이 아니다.

**이 절차에서는 파티션 포맷·삭제·변환을 하지 않는다.** `clean`, `format`,
`delete partition`, `convert`, `active`, `bootrec /fixmbr`를 실행하지 않는다.
현재 설치는 UEFI/GPT이다. BIOS의 CSM/Legacy 전환, TPM 초기화, Secure Boot 키 삭제도 하지 않는다.

## 2. 설치 USB를 UEFI 모드로 부팅

부팅 메뉴에서 **UEFI로 표시된 Windows 설치 USB**를 선택하고 설치 첫 화면에서
Shift+F10을 누른다. Windows 설치를 진행할 필요는 없다.

```cmd
wpeutil UpdateBootInfo
reg query HKLM\SYSTEM\CurrentControlSet\Control /v PEFirmwareType
```

`PEFirmwareType`이 **0x2**이면 UEFI이다. `0x1`이면 종료하고 USB를 UEFI 방식으로 다시 부팅한다.
값이 없으면 부팅 모드를 확인하기 전까지 펌웨어 항목을 수정하지 않는다.
[Microsoft의 WinPE 부팅 모드 확인 방법](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/boot-to-uefi-mode-or-legacy-bios-mode?view=windows-11).

## 3. Windows와 EFI 파티션 식별

설치 USB에서는 원래 C:가 다른 문자가 될 수 있고 디스크 번호도 바뀔 수 있다.
**X:는 설치 환경의 RAM 디스크이므로 복구 대상 Windows로 선택하지 않는다.**

디스크 번호와 용량은 시스템마다 다르다. 설치된 Windows가 있는 내부 디스크와
그 디스크의 EFI 시스템 파티션을 직접 확인한다. 모델명·용량·파티션 구조를
대조하고 다른 내부 디스크나 USB를 복구 대상으로 선택하지 않는다.

### 3-1. SSD와 파티션 확인

```cmd
diskpart
list disk
```

아래 `N`을 확인할 디스크의 실제 번호로 바꿔 입력한다.

```text
select disk N
detail disk
list partition
list volume
```

`detail disk`에서 복구할 Windows가 설치된 **내부 디스크**인지 확인한다.
다른 SSD나 USB라면 해당 디스크에 드라이브 문자를 할당하거나 파일을 쓰지 않는다.

### 3-2. EFI 파티션에 임시 문자 S: 할당

확인한 내부 디스크에서 `list partition`을 보고 EFI 파티션 번호를 찾는다.
아래 `P`를 그 번호로 바꿔 입력한다.

```text
select partition P
detail partition
```

FAT32인 EFI 시스템 파티션인지 확인한다. GPT 유형은
`c12a7328-f81f-11d2-ba4b-00a0c93ec93b`이다. 예시 번호나 용량만으로 파티션을 선택하지 않는다.

`list volume`에서 **S:가 비어 있을 때만** 다음을 실행한다.
이미 사용 중이면 다른 빈 문자를 선택하고 이후 문서의 `S:`도 모두 바꾼다.

```text
assign letter=S
list volume
exit
```

```cmd
dir S:\EFI
dir S:\EFI\Microsoft\Boot
```

이 경로에서 내부 SSD의 EFI 파일이 보여야 한다. `assign`이 거부되면
파티션 유형이나 속성을 강제로 바꾸지 말고 선택한 디스크·파티션부터 다시 확인한다.
`EFI\Microsoft\Boot`가 없을 때도 즉시 새 폴더를 만들지 말고, 대상이 맞는지 먼저 확인한다.

DiskPart는 선택된 디스크·파티션·볼륨에 작업을 적용한다.
[Microsoft DiskPart 설명](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/diskpart).

### 3-3. 실제 Windows 드라이브 확인

`list volume`에서 확인한 내부 디스크의 Windows 파티션 문자를 확인한다.
문자가 없다면 DiskPart에서 그 SSD와 Windows 파티션을 선택하고 빈 문자 W:를 할당한다.
이미 문자가 있으면 그대로 사용한다.

예를 들어 설치 USB에서 Windows가 **C:**로 보일 때 다음과 같이 설정한다.
실제 문자가 D: 또는 W:라면 첫 줄의 `C:`를 해당 문자로 바꾼다.

```cmd
set "WIN=C:"
dir "%WIN%\Windows\System32\Config\SYSTEM"
dir "%WIN%\Windows\System32\winload.efi"
dir "%WIN%\Users"
```

설치된 Windows와 기존 사용자 폴더가 확인되어야 한다. 경로가 없거나 다른 Windows라면 진행하지 않는다.

BitLocker로 잠겨 있다면 먼저 상태를 확인한다.

```cmd
manage-bde -status %WIN%
```

잠긴 경우에만 본인이 보관한 48자리 복구 암호로 해제한다. 아래 `복구암호`는 실제 값으로 바꾸며
문서나 공유 로그에 암호를 저장하지 않는다. 복구 암호가 없으면 이 단계에서 중단한다.

```text
manage-bde -unlock %WIN% -RecoveryPassword 복구암호
```

[Microsoft의 BitLocker 볼륨 잠금 해제 명령](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/manage-bde-unlock).

## 4. 복구 전 파일과 부팅 상태 보존

아래는 확인된 Windows 드라이브에 백업을 만드는 예다. 해당 드라이브가 정상적으로 읽히고
쓸 수 있을 때 사용한다. 디스크 I/O 오류가 있으면 파일 복구를 반복하지 말고 데이터 보존부터 진행한다.

```cmd
set "REC=%WIN%\GPU-RECOVERY-01"
dir "%REC%"
```

폴더가 이미 있으면 `GPU-RECOVERY-02`처럼 다른 이름으로 `REC`를 다시 설정한다.
기존 복구 백업을 덮어쓰지 않는다.

```cmd
mkdir "%REC%"
xcopy S:\EFI "%REC%\EFI\" /E /H /K /I
bcdedit /enum firmware /v > "%REC%\firmware-before.txt" 2>&1
bcdedit /store S:\EFI\Microsoft\Boot\BCD /enum all /v > "%REC%\bcd-before.txt" 2>&1
```

복사 결과와 백업 폴더를 확인한다. 펌웨어/BCD 조회에 실패하면 오류 메시지도 보존한다.
`firmware-before.txt`는 조회 기록이며 **NVRAM을 자동 복원할 수 있는 백업 파일은 아니다**.
BCD 조회 실패만으로 전체 EFI 파티션이 손상됐다고 판단하지 않는다.

## 5. GPU EFI 실행 차단 및 해당 부팅 항목 정리

### 5-1. 진단 EFI 파일 이름 변경

현재 이 PC에 배치된 진단 파일은 다음 경로다.

```cmd
dir S:\EFI\gpu-unlock-probe
```

`AD103-PROBE.EFI`가 있고 같은 이름의 `.disabled` 파일이 없는지 확인한 뒤 실행한다.

```cmd
ren S:\EFI\gpu-unlock-probe\AD103-PROBE.EFI AD103-PROBE.EFI.disabled
dir S:\EFI\gpu-unlock-probe
```

원래 EFI 경로에서 실행 파일을 찾을 수 없게 하며, 캡처와 설정은 남긴다.
`.disabled`가 이미 있으면 덮어쓰거나 삭제하지 않는다. 원본 파일도 없다면 이미 차단됐는지 확인한다.
이름 변경만으로 BootNext나 BootOrder가 지워지는 것은 아니다.
[CMD 이름 변경 문법](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/ren).

**언락 EFI도 설치된 경우:** 실제 배치된 `\EFI\gpu-unlock\AD103-EXPERIMENTAL.EFI`를
확인하고, 같은 이름의 `.disabled` 파일이 없을 때 같은 방법으로 이름을 바꾼다.

```cmd
ren S:\EFI\gpu-unlock\AD103-EXPERIMENTAL.EFI AD103-EXPERIMENTAL.EFI.disabled
```

`S:\EFI\Microsoft`, `S:\EFI\Boot` 또는 EFI 전체 폴더는 이름을 바꾸거나 삭제하지 않는다.

### 5-2. 펌웨어에서 GPU 항목만 식별

```cmd
bcdedit /enum firmware /v
bcdedit /enum {fwbootmgr}
```

GPU 진단 항목은 설명이 `AD103 read-only diagnostic`이고 `path`가
`\EFI\gpu-unlock-probe\AD103-PROBE.EFI`인 항목이다. **설명뿐 아니라 경로도 확인한다.**
미래의 언락 항목도 실제 GPU EFI 경로로 식별한다.

여기 표시되는 `identifier`의 `{GUID}`를 사용한다. Python 상태 파일의
`Boot8F00` 같은 UEFI 변수 이름은 BCDEdit의 identifier가 아니다.
`{bootmgr}`, `{fwbootmgr}`, Windows Boot Manager 또는 설치 USB 항목을 삭제 대상으로 고르지 않는다.

시스템 저장소를 열 수 없거나 어느 ESP인지 모호하다는 오류가 나면,
S:가 내부 SSD의 EFI임을 확인한 상태에서 다음을 한 번 시도한다.

```cmd
bcdedit /sysstore S:
bcdedit /enum firmware /v
```

`/sysstore`는 현재 세션의 시스템 저장소 장치를 지정한다. 이 설정은 재부팅 후 유지되지 않는다.
계속 실패하면 GUID를 추측하지 않는다. EFI 파일 차단 상태를 유지하고 필요하면 6절로 간다.
`/enum firmware`는 펌웨어 항목 조회이고, `/store ...\BCD`는 디스크의 BCD 조회이다.
오프라인 BCD만 편집해서 BootNext가 해제됐다고 판단하지 않는다.
[Microsoft BCDEdit 열거 설명](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/bcdedit--enum).

### 5-3. GPU를 가리키는 일회성 예약만 해제

`bcdedit /enum {fwbootmgr}`의 `bootsequence`가 **확인한 GPU 항목만** 가리킬 때 실행한다.
다른 예약이거나 무엇인지 알 수 없으면 이 명령을 생략한다.

```cmd
bcdedit /deletevalue {fwbootmgr} bootsequence
bcdedit /enum {fwbootmgr}
```

`bootsequence`가 처음부터 없으면 이 단계는 필요 없다. 실행 후 해당 요소를 찾을 수 없다는
오류는 이미 없는 경우와 구분해 확인한다. 성공 메시지만 보지 말고 다시 열거한 결과도 확인한다.
[Microsoft BCDEdit 요소 삭제 문법](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/bcdedit--deletevalue).

### 5-4. 확인한 GPU 펌웨어 항목 삭제

아래 명령은 **`{GPU_GUID}`를 5-2에서 확인한 실제 `{GUID}`로 바꾼 뒤** 한 줄씩 실행한다.
첫 조회의 경로가 GPU EFI인지 다시 확인하고, 일치할 때만 두 번째 명령을 실행한다.

```text
bcdedit /enum {GPU_GUID}
bcdedit /delete {GPU_GUID} /cleanup
```

```cmd
bcdedit /enum firmware /v
bcdedit /enum {fwbootmgr}
```

GPU 항목과 그 참조가 없어졌는지 확인한다. 항목이 이미 없으면 삭제는 생략한다.
다른 부팅 항목을 정리하거나 모든 NVRAM 항목을 초기화하지 않는다.
BootNext는 일회성 예약이므로 이미 소비됐을 수 있지만, 추측으로 완료 처리하지 않는다.

정상 Windows Boot Manager가 남아 있으면 완전 종료 후 그 항목으로 부팅해 본다.
Windows가 시작되면 6~7절은 생략한다.

## 6. Windows 부팅 파일이나 BCD 오류가 남을 때

진단 EFI가 실행된다는 이유만으로 이 단계까지 수행할 필요는 없다.
Windows Boot Manager로 직접 부팅해도 파일 누락·BCD 오류가 남는 경우에 진행한다.
3절에서 확인한 `WIN`과 S:, 4절의 백업을 다시 확인한다.

```cmd
echo %WIN%
dir "%WIN%\Windows\System32\Config\BCD-Template"
dir S:\EFI\Microsoft\Boot
bcdboot "%WIN%\Windows" /s S: /f UEFI /v
echo %errorlevel%
```

부팅 파일 생성 성공 메시지와 종료 코드 `0`을 확인한다. 실패하면 메시지를 기록하고
포맷이나 BCD 삭제로 넘어가지 않는다. 다른 드라이브 문자를 추측해서 재실행하지 않는다.

```cmd
dir S:\EFI\Microsoft\Boot\bootmgfw.efi
bcdedit /store S:\EFI\Microsoft\Boot\BCD /enum all
```

Windows 로더의 `device`, `osdevice`, `path`가 확인한 설치를 가리키는지 확인한다.
UEFI Windows 로더 경로는 `\Windows\system32\winload.efi`이다.

**`/s S:`는 대상 ESP를 지정하지만, Windows Boot Manager의 NVRAM 항목을 새로 만들지 않는다.**
부팅 항목이 남아 있으면 그 항목으로 부팅하고, 없다면 7절로 간다.
`bcdboot`는 Windows의 부팅 파일과 BCD를 변경할 수 있으므로 이후 GPU 도구의 고정 해시가
달라져 실행이 거부될 수 있다. 예전 Windows 로더를 덮어써 해시를 맞추지 않는다.
[Microsoft BCDBoot 설명과 `/s` 동작](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/bcdboot-command-line-options-techref-di?view=windows-11).

## 7. Windows Boot Manager NVRAM 항목이 없을 때

6절에서 파일 복구가 성공했다면 BIOS의 부팅 메뉴를 확인한다.

1. 확인한 **내부 디스크**의 `Windows Boot Manager` 또는 `UEFI OS`가 있으면 선택한다.
2. 펌웨어가 **Boot from File / Add Boot Option**을 제공하면 내부 SSD의
   `\EFI\Microsoft\Boot\bootmgfw.efi`를 선택해 부팅하거나 항목을 등록한다.
3. 해당 기능이 없고 내부 SSD 부팅도 실패하면, 현재 파일과 로그를 보존하고
   펌웨어 항목 복구를 별도로 검토한다. 이 메뉴의 제공 여부는 BIOS에 따라 다르다.

설치 USB가 연결된 복구 환경에서 `/s`를 빼고 `bcdboot`를 반복 실행하지 않는다.
여러 디스크나 USB가 있는 상태에서 목적지를 잘못 선택하는 일을 피하기 위함이다.

파일 경로를 직접 선택해 **설치된 Windows에 들어온 뒤** NVRAM 재등록이 필요하면,
관리자 CMD에서 다음 명령을 사용할 수 있다. **이 블록은 Shift+F10의 WinPE CMD에서 실행하지 않는다.**

```cmd
bcdboot "%SystemRoot%" /v
bcdedit /enum firmware
```

이 명령은 기본 동작에 따라 Windows Boot Manager 항목을 만들거나 갱신하고 부팅 순서도
바꿀 수 있다. 현재 Windows의 시스템 ESP가 복구 대상 내부 디스크에 있는지 먼저 확인한다.
[Microsoft BCDBoot의 NVRAM 처리 설명](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/bcdboot-command-line-options-techref-di?view=windows-11).

## 8. 종료하고 Windows 정상 부팅 확인

설치 USB의 CMD에서 작업이 끝나면 다음으로 완전 종료한다.

```cmd
wpeutil shutdown
```

전원이 꺼진 뒤 USB를 분리하고 10초 이상 기다린다. 다시 켜서 내부 SSD의
**Windows Boot Manager**를 선택한다.
[Microsoft Wpeutil 종료 명령](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/wpeutil-command-line-options?view=windows-11).

Windows 복귀 후에는 다음을 확인한다.

- 장치 관리자에서 NVIDIA GPU 오류가 없는지, `nvidia-smi`가 정상 응답하는지 확인한다.
- `bcdedit /enum firmware`로 GPU 항목과 일회성 예약 상태를 확인한다.
- 현재 자동 예약 작업은 `GpuUnlock-ad103-asus-BootNext`이다. Windows가 시작되면 직전 실패 여부와 관계없이 다시 예약하므로, 복구 중에는 관리자 PowerShell에서 포트 폴더의 `.\tools\AutoBoot.ps1 disable`을 실행해 작업과 소유 예약을 해제한다. 또는 작업 스케줄러에서 실행 경로가 이 포트의 `tools\auto_boot.py`인지 확인하고 해당 작업을 사용 안 함으로 바꾼 뒤 예약을 정리한다.
- EFI의 `captures`와 복구 백업을 보존한다. `.disabled` 파일을 바로 원래 이름으로 돌리거나 다시 `arm`하지 않는다.
- 외부에서 항목을 삭제했거나 `bcdboot`로 로더가 바뀌면 로컬 프로필·설치 상태와 달라질 수 있다. 기존 도구가 거부하면 검사를 제거하지 말고 현재 상태와 로그를 대조한다.
- GPU 실험을 중단하고 정상 부팅으로 복구했다면 원래의 Secure Boot 설정으로 되돌린다. 키를 삭제하거나 TPM을 초기화할 필요는 없다.

## 작성 기준과 확인 범위

ASUS RTX 4080 SUPER / Gigabyte B650M AORUS ELITE AX ICE F35용 Windows
포트를 기준으로 정리했다. 실제 디스크 구성과 현재 설치·부팅 상태를 먼저 확인한다.

명령 문법은 Microsoft 문서와 이 PC의 `bcdedit /?` 도움말을 대조했다.
**이 문서 작성을 위해 실제 부팅을 고장 내거나, EFI 이름 변경·부팅 항목 삭제·BCDBoot 복구를 실행하지 않았다.**
설치 USB에서의 실복구는 아직 검증하지 않았다. 복구를 보장하는 절차나 GPU 펌웨어 복원 도구는 아니다.
