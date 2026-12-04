# 전달 코드의 실제 출력 토큰 수 확인

11월 16일 면담에서 검토한 HwGauge 전달본을 기준으로 정리했다.

## 벤치마크에서 출력 토큰 수 읽기

`deploy2/sweep_benchmark.py`에서 `send_request()`는 프록시에 추론 요청을 보내고, 응답을 `resp.json()`으로 변환해 반환한다. `run_sweep()`는 응답을 `result`로 받아 다음과 같이 토큰 수를 읽고 화면에 출력한다. [요청 및 응답 처리](HwGauge/deploy2/sweep_benchmark.py#L120) · [토큰 수 처리](HwGauge/deploy2/sweep_benchmark.py#L179)

```python
if result:
    usage      = result.get("usage", {})
    actual_in  = usage.get("prompt_tokens", "?")
    actual_out = usage.get("completion_tokens", "?")
    print(f"done in {elapsed:.1f}s  "
          f"(actual in={actual_in} out={actual_out})")
```

`actual_out`은 vLLM 응답의 `usage.completion_tokens`에 담긴 실제 출력 토큰 수다. 예를 들어 응답에 `"completion_tokens": 256`이 들어 있으면 `out=256`을 출력한다. 해당 필드가 빠져 있으면 `out=?`를 출력한다. 요청을 보낼 때 `max_tokens`와 `min_tokens`에 넣는 `output_tokens`는 벤치마크가 지정한 목표 길이다. [요청 설정](HwGauge/deploy2/sweep_benchmark.py#L120)

## 번역 테스트에서 출력 토큰 수 읽기

`deploy/test_vllm.py`도 vLLM 응답의 같은 필드를 읽는다. 값이 없으면 기본값 `0`을 사용하고, 성공 로그에서 `C:` 뒤에 출력 토큰 수를 표시한다. [번역 테스트 코드](HwGauge/deploy/test_vllm.py#L43)

```python
usage = res_json.get("usage", {})
prompt_tokens = usage.get("prompt_tokens", 0)
completion_tokens = usage.get("completion_tokens", 0)
total_tokens = usage.get("total_tokens", 0)
```

## TCES 구현 확인 범위

위 두 스크립트는 추론 완료 후 실제 출력 토큰 수를 읽어 콘솔에 표시한다. 현재 HwGauge 전달본에서는 **프롬프트를 출력 길이 등급으로 분류하는 구현**, **등급별 예상 토큰 수 조회 및 TCES 서버 점수 계산 구현**, **실제 출력 토큰 수로 등급별 예상값을 EWMA로 갱신하는 구현**을 찾지 못했다.

선행논문은 5.3.2절에서 예상 출력 토큰 수와 EWMA 갱신식을 설명하고, 5.3.6절에서 서버 점수 계산 의사코드를 제시한다. 부록 A(p.64)는 별도의 TCES 실험 코드 위치로 `npu_sche` 브랜치를 안내한다. 이 노트의 코드 확인 범위는 HwGauge 전달본이다. [선행논문 출력 토큰 수 예측 정리](../thesis-analysis/05_tces_output_token_prediction.md) · [TCES 실험 코드 브랜치](https://github.com/fogyshion/llm/tree/npu_sche)
