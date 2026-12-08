# 실손 예상금 계산기 로컬 검수

- 기존 워크스페이스 권한 및 메뉴에서 계산기 컴포넌트를 엽니다.
- 브라우저에는 원본·OCR 결과·입력값을 보낼 수 있는 Streamlit 컴포넌트 값 전송 코드가 없습니다. UI 높이와 준비 여부만 전달합니다.
- 텍스트 PDF는 기존 PDF.js 자산을, 스캔은 같은 출처에서 제공하는 Tesseract WASM과 `kor/eng` 모델을 사용합니다.
- `python -m unittest discover -s tests -p test_silson_estimate.py`로 금액/정책 비교 회귀 검사.
- 브라우저 검수: 로컬 Streamlit에서 합성 인증 세션으로 실손 페이지를 초기 화면에 띄우고, `python tests/silson_local/fixtures.py /tmp`를 실행한 뒤 `node tests/silson_local/browser_check.cjs` 실행. Playwright와 Chromium이 필요합니다. `SILSON_URL` (기본 localhost:8765), `SILSON_CHROME`, `SILSON_PLAYWRIGHT`, `SILSON_FIXTURES`, `SILSON_SCREENSHOT`을 선택적으로 지정할 수 있습니다. 실행 시 Streamlit의 사용통계 보고를 끕니다.
- 합성 문서에만 적용한 검수이며, 실제 접수 서식/다른 브라우저의 인식률이나 보험사 지급 결과를 보장하지 않습니다.

- 복수 영수증 합산 검수: 위 합성 파일을 만든 후 같은 방법으로 `node tests/silson_local/batch_browser_check.cjs` 실행. 바이너리 중복, 별개 진료 확인, 진료별 공제 합산, 사용자 입력 잔여 한도, 미판독 제외, 리셋, 외부 전송 방지를 검사합니다.
- 같은 PDF의 각 페이지는 사용자가 명시적으로 추가하는 방식입니다. 같은 진료의 다른 사본·분할본까지 자동으로 묶지는 않으므로 사용자 확인 없이 합산하지 않습니다. 연결 약제비는 기존 진료 건에서 함께 입력합니다.

PDF 전체 합산 경로는 `node tests/silson_local/pdf_rollup_browser_check.cjs`로 검사합니다.
가상 다쪽 PDF를 통해 여러 진료의 독립 공제, 중복 페이지, 세부내역과 미판독 제외,
페이지별 선택 버튼 미노출, 초기화, 영수증 네트워크 경계를 대조합니다.

서식별 OCR 안전 조건은 `node --test tests/silson_local/{mixed_receipt,rotated_receipt}.test.mjs`로 검증합니다.
세로 표·회전 표·숫자 글자층만 있는 혼합 서식은 별도로 판독하고, 인쇄 총액 대조가 불가능한 값은 내보내지 않습니다.
CAD/스캔 개인정보, 자료 원문 및 실제 사례의 금액은 이 테스트들에 넣지 않습니다.

영수증과 세부내역은 같은 PDF 또는 여러 PDF를 한 번에 첨부하면 대조합니다.
사진을 함께 읽으려면 첨부 전 사진 일괄 읽기를 선택합니다. 같은 진료일·기관과 공통 영수증 번호 또는 환자명이 있고,
급여/공단/전액본인부담/비급여 네 열의 합계가 지출 영수증 및 각 내역 행과 대조되는 유일한 조합만 연결됩니다.
읽을 수 없는 열, 여러 내역 페이지가 같은 진료를 가리키는 경우, 식별 정보가 맞지 않는 경우는 합계에 더하지 않습니다.
명확한 제증명료는 제외하며, 나머지 비급여는 가입 약관·특약을 사용자 확인하기 전에는 보험금에 넣지 않습니다.
`node --test tests/silson_local/receipt_pair.test.mjs`로 일치/불일치/중복/금액 보존을 검사합니다.

`node tests/silson_local/page_queue_browser_check.cjs`는 합성 스캔 PDF로
PC의 4개·모바일의 1개 OCR 작업 및 동일 합산 결과를 확인합니다.
`node --test tests/silson_local/page_queue.test.mjs`는 저사양 기기, 원래 페이지 순서, 취소 후 정리를 확인합니다.
