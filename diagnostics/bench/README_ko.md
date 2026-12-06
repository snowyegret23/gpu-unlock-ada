[English](README.md#koboldcpp-inference-benchmark) | **한국어**

# KoboldCpp 추론 벤치마크

KoboldCpp에서 모델을 미리 로드하고 다른 클라이언트의 생성 요청을 멈추세요.
두 번 모두 KoboldCpp 바이너리, 모델과 양자화, GPU 레이어, 백엔드, KV 캐시,
컨텍스트, 배치 크기, 스레드 설정을 동일하게 유지하세요. `--nofastforward`로
프롬프트 재사용을 끄고 병렬 요청을 사용하지 마세요.
API의 프롬프트 토큰 수만으로는 캐시 재사용 여부를 확인할 수 없습니다.

128 Ki 토큰 컨텍스트에서 약 125,000토큰의 프롬프트를 처리하는 예시입니다.

```powershell
$bench = 'diagnostics/bench/koboldcpp_bench.py'
python $bench run --context 131072 --prompt-tokens 125000 --generate 128 --label baseline --settings-id same-config --output baseline.json
python $bench run --context 131072 --prompt-tokens 125000 --generate 128 --label candidate --settings-id same-config --output candidate.json
python $bench compare baseline.json candidate.json
```

각 구성으로 서버를 시작한 뒤 해당 측정을 실행하세요. 두 측정에서 같은 모델
파일과 실행 설정을 썼다는 식별자를 `--settings-id`에 지정하세요. 기본 포트가
아니면 `--url http://127.0.0.1:PORT`를 사용하세요. 서버 인증이 필요한 경우
`KOBOLDCPP_API_KEY` 환경 변수에 토큰을 설정하세요.

프롬프트 처리, 토큰 생성, 전체 응답 시간의 중앙값과 범위를 출력합니다.
워밍업은 집계에서 제외합니다. 합성 프롬프트를 사용하며, 프롬프트 토큰 수와 생성
토큰 수가 맞지 않거나 다른 요청이 감지되면 해당 측정을 중단합니다.
GPU 설정을 변경하거나 현재 하드웨어 상태를 판별하지 않습니다.
구성 차이로 성능이 바뀌었는지 판단하기 전에 반복 측정해 온도와 실행 편차를 확인하세요.
