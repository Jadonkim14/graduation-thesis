# 시스템 수집기 실행 기록

## 목적과 환경

- 일자: 2026-10-28
- 목적: WSL에서 HwGauge 시스템 지표 수집과 종료를 작은 범위로 확인한다.
- 대상: `.local-analysis/hwgauge-sys-study/` 학습용 복사본. 교수님 전달 원본과 구분한다.
- 환경: WSL Ubuntu; Windows에서 확인된 그래픽 장치 AMD Radeon 780M. NVIDIA GPU는 확인되지 않았다.
- 도구: CMake 4.2.3, g++ 15.2.0. WSL에서 Docker 명령은 사용할 수 없었다.
- 서브모듈: CLI11 `457839d482455e746faabc07e2e6fa4c30f2d553`, spdlog `32dd298dc2d60fe0454e70b818d64941392c5b41` 체크아웃. PCM·prometheus-cpp는 미초기화 상태.
- CMake의 선택 기능 기본값 OFF로 설정했다. 이 기록은 GPU·NPU·Prometheus 출력 실행 결과가 아니다.

## 설정과 빌드

```bash
cmake -S .local-analysis/hwgauge-sys-study \
  -B .local-analysis/hwgauge-sys-study/build-sys
cmake --build .local-analysis/hwgauge-sys-study/build-sys --parallel 2
```

CMake 설정은 성공했다. 첫 빌드는 `SYSImpl.cpp`의 `std::remove`에서 실패했다. 학습용 복사본에 `<algorithm>`을 추가한 뒤 재빌드해 `[100%] Built target HwGauge`를 확인했다. 사용하지 않는 `label`과 `pclose` 템플릿 인수 속성 관련 경고는 남았다.

## 실행과 첫 종료

```bash
.local-analysis/hwgauge-sys-study/build-sys/bin/hwgauge --sysInfo --interval 1
```

- 시스템 메모리·디스크·네트워크 지표가 반복 출력됐다.
- 한 회차에서 메모리 `1.75194/7.12128GB (24.6015%)`가 출력됐다. 코드는 1024로 두 번 나누므로 값의 계산 단위는 GiB다.
- 앞서 `/proc/meminfo`에서 관찰한 `MemTotal: 7467200 kB`를 변환하면 약 7.12 GiB로, 출력된 전체 메모리와 부합한다. 사용량은 서로 다른 시각에 측정했으므로 직접 일치 비교하지 않았다.
- 시작 과정에서 sudo를 통한 ipmitool 전력 센서 탐색이 있었고, 지원되는 방법을 찾지 못했다. `systemPower: -1`은 조회 실패 표시이며 `totalPower: 0 W`를 실제 전력 0으로 해석하지 않는다.
- 첫 Ctrl+C 종료에서 `Stopping exposer` 후 `terminate called without an active exception`, `Aborted`가 출력됐다.

## 종료 수정과 재확인

`SYSImpl` 생성자에서 전력 수집 스레드를 시작하지만 소멸자에 종료 요청·join이 없음을 확인했다. 학습용 복사본의 소멸자에서 파일을 닫기 전에 종료 플래그 설정과 `joinable()` 확인 후 `join()`을 추가했다. 이것이 첫 비정상 종료의 유력한 원인이지만 디버거로 원인을 확정하지는 않았다.

다시 빌드한 결과 성공했고, 같은 명령으로 메모리 등 시스템 지표가 반복 출력됐다. Ctrl+C 후 프롬프트가 돌아왔으며 즉시 확인한 `echo $?`의 결과는 `0`이었다. 이번 실행에서 `terminate`와 `Aborted`는 재현되지 않았다. 시스템 전력 조회 실패 경고는 여전히 발생했다.

## 메모리 지표 비교 — 2026-10-28

수집기를 1초 간격으로 실행하면서 다른 터미널에서 `/proc/meminfo`를 조회했다.

- MemTotal: 7,467,200 kB
- MemAvailable: 5,602,168 kB
- 계산한 사용량: 약 1.7786 GiB
- 계산한 이용률: 약 24.98%
- 수집기 출력 중 가까운 값: `1.77893/7.12128GB (24.9805%)`

조회 시점은 정확히 같지 않지만 값이 가까웠다. 이번 비교는 메모리 지표 한 건에 대한 확인이다. Ctrl+C 후 즉시 확인한 종료 코드는 0이었다.

## 시스템 CSV 출력 확인 — 2026-10-28

`--sysInfo --interval 1 --outFile --file-path .local-analysis/sys-metrics.csv`로 실행했다. 시스템 CSV 로거가 파일명에 `_sys`를 추가해 실제 경로는 `.local-analysis/sys-metrics_sys.csv`였다.

16:41:46 회차의 터미널 출력은 전체 메모리 7.12128, 사용 메모리 1.57088, 이용률 22.059%였고 CSV는 각각 7.12, 1.57, 22.06으로 기록됐다. 소수점 둘째 자리 반올림과 부합한다. CSV의 `SysPower=-1.00`은 전력 조회 실패를 나타내며, `TotalPower=0.00`은 실제 전력 0W의 증거가 아니다.

파일에는 16:40대와 16:41대의 행이 함께 있었다. 로거가 추가 모드로 파일을 열므로 실험별로 결과를 구분하려면 다른 파일명을 지정해야 한다. 이번에는 헤더와 측정 행을 확인했으며 디스크·네트워크 값의 정확도는 별도로 검증하지 않았다.

## 확인 범위와 다음 단계

- 이번 WSL 환경에서 시스템 지표 수집·Ctrl+C 종료를 한 차례 확인했다. 모든 종료 상황의 안정성을 검증한 것은 아니다.
- `/proc/meminfo`와 메모리 사용량·이용률을 가까운 시점에 비교했다. 정확히 동시 측정한 것은 아니다.
- 추론 요청, GPU 전력, Prometheus 조회, 요청별 에너지 CSV는 실행하지 않았다.
- 남은 컴파일 경고와 전력 센서 실패의 원인은 별도로 검토한다.
