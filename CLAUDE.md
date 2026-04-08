# HTAF — HIL Test Automation Framework

## Project Overview

Typhoon HIL 기반 HIL 테스트 자동화 프레임워크.
`.tse` 모델 파일을 파싱하여 pytest 테스트 코드를 자동 생성하고 실행한다.

## Project Structure

```
typhoonhiltest/
├── CLAUDE.md                    # 이 파일 (Claude Code 지시사항)
├── dab standard.tse             # 루트 모델 파일
├── HTAF/
│   ├── app.py                   # FastAPI 웹앱
│   ├── generate_tests.py        # 테스트 생성 엔트리포인트
│   ├── htaf.md                  # 프로젝트 문서
│   ├── config/
│   │   └── test_config.yaml     # 테스트 설정
│   ├── generator/               # AI 기반 테스트 생성기
│   │   ├── test_generator.py
│   │   ├── prompt_template.py
│   │   ├── workflow.py
│   │   └── exporter.py
│   ├── hil/                     # HIL 런타임 레이어
│   │   ├── analyzer.py
│   │   ├── runner.py
│   │   ├── session.py
│   │   ├── signal.py
│   │   └── reporting.py
│   ├── models/
│   │   └── dab standard.tse     # HIL 모델
│   ├── static/                  # 웹 UI 정적 파일
│   └── tests/                   # pytest 테스트 출력 디렉토리
```

## Core Workflow: TSE → pytest

### Step 1: TSE 파일 형식 판별

```bash
head -1 "<tse_path>"
# "version = 4.2" → 텍스트 형식 (2026.1+) → 직접 파싱
# "<?xml"          → XML 형식 (구버전) → extract_tse_params.py 사용
```

### Step 2: TSE 파싱 — 추출 대상

| 컴포넌트 타입 | 추출 정보 |
|--------------|----------|
| `core/Voltage Measurement` | 아날로그 신호 (전압) |
| `core/Current Measurement` | 아날로그 신호 (전류) |
| `core/Probe` | 프로브 신호 |
| `core/Digital Probe` | 디지털 신호 |
| `core/Voltage Source` | 소스, `init_const_value` 추출 |
| `core/SCADA Input` | SCADA 입력, `def_value` 추출 |
| `core/Boost\|Buck\|H Bridge\|Three Phase Inverter\|...` | 토폴로지 판별 |
| `configuration` 블록 | `simulation_time_step`, `dsp_timer_periods` |
| `CODE model_init` 블록 | 제어 파라미터 (Kp, Ki, Ts 등) |

### Step 3: 파싱 결과 요약 후 사용자 확인

### Step 4: 테스트 코드 생성 → `HTAF/tests/` 에 출력

---

## Generated File Structure

```
HTAF/tests/
├── conftest.py            # model.load + 공통 fixture
├── pytest.ini             # 마커, 타임아웃, 로깅
├── constants.py           # TSE에서 추출한 파라미터 상수
├── tests/
│   ├── test_signals.py    # 신호 기본 검증
│   ├── test_<topo>.py     # 토폴로지별 기능 테스트
│   └── test_protection.py # 보호 기능이 있는 경우
└── utils/
    └── analysis.py        # 보조 파형 분석
```

---

## MANDATORY API Rules

### Official API — MUST use

| 영역 | 공식 API | NEVER use |
|------|---------|-----------|
| 모델 로드 | `from typhoon.api.schematic_editor import model` → `model.load()`, `model.compile()` | `SchematicAPI()` 직접 사용 |
| CPD 경로 | `model.get_compiled_model_file(MODEL_PATH)` | 수동 `.tse→.cpd` 확장자 변환 |
| 캡처 | `from typhoon.test import capture` → `capture.start_capture(duration=, rate=, signals=)` | `hil.start_capture()` 직접 호출 |
| 캡처 결과 | `capture.get_capture_results(wait_capture=True)` → DataFrame 반환 | `dataBuffer` + polling loop |
| 신호 검증 | `from typhoon.test import signals` → `signals.assert_is_constant()`, `signals.assert_is_first_order()` | `assert abs(v - ref) < tol` 수동 비교 |
| 허용 범위 | `from typhoon.test.ranges import around` → `around(50, tol_p=0.02)` | 수동 tolerance 계산 |
| 리포팅 | `import typhoon.test.reporting.messages as report` → `report.report_message()` | `print()` |
| 타이밍 | `hil.wait_sec(0.5)` | `time.sleep(0.5)` |
| HIL API | `from typhoon.api import hil` | `import typhoon.api.hil as hil` |

### Signal Name Rules

- 접두사 없이 컴포넌트 이름만: `"Vout"`, `"Iin"`, `"PWM Enable"`
- NEVER: `"My model.Vout"` — 서브시스템 접두사 절대 금지

### DataFrame index = timedelta64[ns]

`capture.get_capture_results()` 반환 DataFrame의 index는 timedelta64[ns].
float 비교 시 TypeError 발생하므로 반드시 헬퍼 사용:

```python
# WRONG — TypeError
response[response.index >= 0.5]

# CORRECT
import pandas as pd
def ts(seconds: float) -> pd.Timedelta:
    return pd.Timedelta(seconds=seconds)
response[response.index >= ts(0.5)]
```

NOTE: `signals.assert_is_constant()`의 `during=[0.5, 1.5]`는 내부 변환됨 → float OK.
문제는 report용 수동 슬라이싱에서만 발생.

---

## Fixture Pattern

```python
# conftest.py
@pytest.fixture(scope="module")
def setup():
    """model.load → compile → hil.load_model"""
    report.report_message("Virtual HIL device is used.")
    model.load(MODEL_PATH)
    model.compile(conditional_compile=True)
    hil.load_model(COMPILED_MODEL_PATH, vhil_device=True)

@pytest.fixture()
def reset_parameters():
    """각 테스트 전 SCADA / 소스 초기값 복원"""
    hil.set_scada_input_value(SCADA_PWM_ENABLE, 1.0)
    hil.set_scada_input_value(SCADA_REFERENCE, VOUT_REFERENCE_V)
    hil.set_source_constant_value(SOURCE_VIN, value=VIN_DC_V)
```

### Fixture Prohibitions

- NEVER: `hil.connect()` / `hil.disconnect()`
- NEVER: `scope="session"` → use `scope="module"`
- NEVER: `sim_running` / `sim_with_pwm` 통합 fixture → 각 테스트 내부에서 `hil.start_simulation()` / `hil.stop_simulation()` 직접 제어

---

## Test Code Pattern

```python
import pytest
from typhoon.api import hil
from typhoon.test import capture, signals
from typhoon.test.ranges import around
import typhoon.test.reporting.messages as report
from constants import *

@pytest.mark.parametrize("vin_dist", [0.80, 1.10])
def test_disturbance_vin(setup, reset_parameters, vin_dist):
    """입력 전압 외란에 대한 출력 전압 조정 능력 검증"""
    # 1. 캡처 설정 (시뮬 시작 전)
    capture.start_capture(duration=1.5, rate=10e3, signals=["Vout", "Iin"])
    # 2. 시뮬레이션 시작
    hil.start_simulation()
    # 3. 정상상태 대기
    hil.wait_sec(0.5)
    # 4. 외란 인가
    hil.set_source_constant_value('Vin', value=35.0 * vin_dist)
    # 5. 캡처 결과 수집
    df_meas = capture.get_capture_results(wait_capture=True)
    # 6. 시뮬레이션 정지
    hil.stop_simulation()
    # 7. 검증
    signals.assert_is_constant(
        df_meas['Vout'], around(50, tol_p=0.02),
        during=[0.5, 1.5], strictness=0.75
    )
```

### Key Assertion Functions

- `signals.assert_is_constant(response, at_value, during, strictness)`
  - `at_value`: `around(target, tol_p=비율)` or `around(target, tol_a=절대값)`
  - `strictness`: 0.0~1.0, 구간 내 조건 만족 비율

- `signals.assert_is_first_order(response, time_constant, init_value, final_value, tol, during, time_tol)`
  - 1차 응답 추종 검증

---

## Topology-Specific Test Guide

### DC-DC Converter (Boost/Buck)
- 외란 응답: `vin_dist=[0.80, 1.10]` → `assert_is_constant`
- 기준값 추종: `desired_reference=[60, 90]` → `assert_is_first_order`
- PWM 비활성: SCADA PWM Enable OFF → 출력 강하 확인
- 극단 조건: `vin_pct=[0.60, 1.30]` → 발산 여부

### 3-Phase Inverter / ESS / PCS
- DC 링크 전압: `assert_is_constant(Vdc, around(700, tol_p=0.05))`
- 3상 출력 전압: 각 상 RMS → `assert_is_constant`
- THD: FFT 분석 + assert
- 부하 변동: contactor ON/OFF 전후 안정성

### DPT / Switching
- Turn-on/off 시간: 캡처 후 `calc_switching_time`
- dV/dt, dI/dt: 수치 미분

### BMS / Battery
- OVP/OCP 동작: 과전압/과전류 인가 → 보호 트리거 확인
- SOC 범위: 충방전 시나리오

### DAB (Dual Active Bridge) — 현재 모델
- 위상 천이(phase shift) 제어 검증
- 1차/2차 전압·전류 파형 검증
- 전력 전달 효율 측정
- 소프트 스위칭(ZVS) 영역 확인

---

## constants.py Template

```python
from pathlib import Path
import os
import pandas as pd
from typhoon.api.schematic_editor import model

# timedelta helper (DataFrame slicing)
def ts(seconds: float) -> pd.Timedelta:
    return pd.Timedelta(seconds=seconds)

# Model path
FILE_DIR_PATH = Path(__file__).parent
MODEL_PATH = os.path.join(FILE_DIR_PATH, "..", "models", "<model_name>.tse")
COMPILED_MODEL_PATH = model.get_compiled_model_file(MODEL_PATH)

# Electrical parameters (extracted from TSE)
# VIN_DC_V        = ...
# VOUT_REFERENCE_V = ...

# Test tolerances
VOLTAGE_TOL_PCT    = 0.02     # 2% → around(x, tol_p=0.02)
VOLTAGE_TOL_STRICT = 0.75     # strictness for assert_is_constant
TIME_CONSTANT_S    = 0.10
TIME_TOL_S         = 20e-3

# Capture settings
CAPTURE_RATE_HZ    = 10e3
CAPTURE_DURATION_S = 1.5
SETTLE_TIME_S      = 0.5

# Signal names (NO subsystem prefix)
ANALOG_SIGNALS = []
DIGITAL_SIGNALS = []

# Source / SCADA names (NO subsystem prefix)
# SOURCE_VIN       = "Vin"
# SCADA_REFERENCE  = "Reference"
```

---

## utils/analysis.py Template

```python
import numpy as np

def calc_ripple_pp(series) -> float:
    arr = np.asarray(series)
    return float(np.max(arr) - np.min(arr))

def calc_ripple_pct(series, nominal: float) -> float:
    if nominal == 0:
        return 0.0
    return calc_ripple_pp(series) / abs(nominal) * 100.0

def calc_thd(arr, fundamental_hz, sample_rate_hz, max_harmonics=10):
    arr = np.asarray(arr)
    n = len(arr)
    fft_mag = np.abs(np.fft.rfft(arr)) / n * 2
    bin_res = sample_rate_hz / n
    f1_idx = int(round(fundamental_hz / bin_res))
    fundamental = fft_mag[f1_idx] if f1_idx < len(fft_mag) else 1.0
    harmonics_sq = sum(
        fft_mag[min(f1_idx * k, len(fft_mag) - 1)] ** 2
        for k in range(2, max_harmonics + 1)
    )
    return float(np.sqrt(harmonics_sq) / fundamental * 100)

def calc_efficiency(v_in, i_in, v_out, i_out):
    p_in = v_in * i_in
    if p_in <= 0:
        return 0.0
    return float(v_out * i_out / p_in * 100.0)
```

---

## External Documentation References

코드 생성 전 최신 API 문서를 확인한다:

### pytest (Context7 MCP)
```
context7:query-docs(
  libraryID="/websites/pytest_en_stable",
  topic="fixtures parametrize markers conftest scope module function",
  tokens=5000
)
```

### Typhoon HIL API (web fetch)
- HIL API: https://www.typhoon-hil.com/documentation/typhoon-hil-api-documentation/hil_api.html
- Test API: https://www.typhoon-hil.com/documentation/typhoon-hil-api-documentation/test_api.html
- SchematicEditor: https://www.typhoon-hil.com/documentation/typhoon-hil-api-documentation/schematic_editor_api.html

### Fallback
외부 문서 조회 실패 시 이 CLAUDE.md의 내장 규칙만으로 코드 생성을 진행한다.
외부 문서와 이 파일의 규칙이 충돌하면 **이 파일의 규칙을 우선**한다.

---

## Code Quality Rules

- All generated Python code MUST be pure ASCII (no Unicode/Korean in code)
- Comments in Korean are OK, but variable names, strings in API calls must be ASCII
- `VOLTAGE_TOL_PCT`는 비율(0.02 = 2%)로 표기 — `around(50, tol_p=0.02)` 호환
- `constants.py`에 `ts()` 헬퍼 반드시 포함
- 캡처는 시뮬레이션 시작 전에 설정
- `model.compile(conditional_compile=True)` — 불필요한 재컴파일 방지

## Running Tests

```bash
cd HTAF
pytest tests/ -v
```
