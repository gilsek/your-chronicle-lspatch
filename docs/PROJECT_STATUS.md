# 유어 크로니클 한글 패치 — 현재 프로젝트 상태

최종 갱신: 2026-09-01

## 기준판

- 현재 패치: Mac·Windows `v1.011` / Android `v1.010`
- 게임 버전: Mac·Windows `2.7.16` / Android `2.7.15`
- Steam build: Mac·Windows `25001959`
- 상태: Mac·Windows 2.7.16 빌드·설치 완료, Android 공식 2.7.16 원본 대기
- 플랫폼별 재현 기준: [PROJECT_BASELINE.md](PROJECT_BASELINE.md)

`v1.011`은 2.7.16에서 변경된 터치 화면 명칭과 도움말·확인 문구, 신규 후원자·버전 기록을 번역하고 Mac·Windows 최신 원본에 다시 적용한 패치다. Android는 공식 2.7.16 APK가 확인될 때까지 `v1.010`을 유지한다. 전체 빌드 원칙은 `v1.008` 기준점을 유지한다.

## Steam Mac 2.7.16 v1.011

- 원본: Steam build `25001959`, depot manifest `7340341471509385465`
- 원본 정보·해시: `work/translation/mac_2.7.16_source.json`
- 추가 번역: `work/translation/mac_2.7.16_overrides.csv`
- 빌드 진입점: `work/tools/build_macos_v1008.py`
- 적용 결과: 번역 필드 13,665개, 현재 버전 신규 행 74개
- 신규 범위: 터치 화면 레이아웃 명칭·도움말·확인 문구, 신규 후원자 정보, 폭식·전체 로그 수정 문구, 2.7.16 변경 기록
- 레이아웃: 이름·계층·TMP type hash로 헤더 32개를 탐색하고 파티 4종·스킬 값 8개를 검증
- 폰트: 대상 override의 새 글자를 포함한 Pretendard 1,289자 atlas 검증 완료
- 설치 결과: Mac Data 8개 자산 적용 및 빌드 manifest 해시 일치. 사용자 요청에 따라 화면 조작·스크린샷은 수행하지 않음

## Android 2.7.15 v1.010 (유지)

- 원본: 패드 `TB373FU`에서 추출한 공식 `base.apk`와 `split_config.arm64_v8a.apk`
- 원본 정보·해시: `work/translation/android_2.7.15_source.json`
- 빌드 진입점: `work/tools/build_android_v1008.py`
- 병행 설치 패키지: `com.SamuraiGames.YourChronicle.ko`
- 게임 버전/versionCode: `2.7.15` / `6120`
- 적용 결과: 번역표 73개, 번역 필드 13,662개, 현재 버전 신규 행 72개
- 폰트: Android 원본 TMP 20,928자 구조와 CJK를 유지하고 1,288개 슬롯에 Pretendard 40pt 한글 적용
- 레이아웃: 정적 UI, 헤더 32개, PC·모바일 파티 4종과 스킬 값 8개 검증 완료
- 설치 결과: 기존 데이터 유지 덮어설치, 공식 패키지 보존, 실제 게임 내부 한글 UI 확인
- 2.7.16 상태: 공식 APK가 아직 확인되지 않아 새 빌드·설치를 보류하고 기존 설치판을 보존

## Steam Windows 2.7.16 v1.011

- 원본: Steam build `25001959`, depot manifest `139753147025221411`
- 원본 정보·해시: `work/translation/windows_2.7.16_source.json`
- 빌드 진입점: `work/tools/build_windows_v1008.py`
- Windows `GameAssembly.dll`과 metadata에서 전용 TMP type tree 생성
- 번역 13,665필드·신규 74행, 정적 라벨·헤더 32개·파티 레이아웃·Pretendard 검증 통과
- 설치 결과: Win11 Steam판 8개 자산 적용 및 빌드 manifest 해시 일치. 사용자 요청에 따라 화면 조작·스크린샷은 수행하지 않음

Android `2.7.13`/`v1.003`은 Git 이력에만 남기는 이전 기준판이다. 신규 작업의 입력은 이 릴리스 자산이 아니라 `v1.008`의 번역·폰트·패치 코드와 대상 플랫폼의 깨끗한 클라이언트다.

## 이전 Android 기준판 기록

- 최신 추적 릴리스: `yc-2.7.13-ko-v1.003`
- 게임 버전: Android `2.7.13`
- 기본 패키지: `com.SamuraiGames.YourChronicle`
- 병행 설치 패키지: `com.SamuraiGames.YourChronicle.ko`
- 상태: 패드 설치 및 타이틀 화면·게임 내부 주요 화면 확인 완료

v1.001에서는 메인 타이틀을 `Your Chronicle`로 되돌리고 모바일 `Sneak` 버튼을 `잠입`으로 변경했습니다. v1.002에서는 파티의 실제 스킬 값 4개를 가로 중앙정렬하고 대기실 스킬 값의 세로 TMP 정렬과 세로 박스를 파티 값 셀 기준으로 보정했습니다. v1.003에서는 모바일 상태 헤더를 `물공·물방·마공·마방`으로 축약하고 `이름` 헤더의 글자 크기·줄간격에 맞췄으며 헤더 위치는 유지했습니다. PC 레이아웃은 건드리지 않았습니다. 이후 작업의 기준은 과거 APK가 아니라 Git의 최신 커밋과 현재 패치 코드다. 릴리스 APK는 입력 재료로만 읽고 수정하지 않으며, 매 빌드마다 새 임시 출력 폴더를 만든다.

이 기준판을 이후 번역, 글리프, 레이아웃 수정의 시작점으로 사용한다. APK의 SHA-256은 릴리스 폴더의 `manifest.json`에 기록되어 있다.

## 주요 기술 구성

- Android Unity 게임이며 실행 코드는 IL2CPP로 빌드되어 있다.
- Unity serialized asset을 `UnityPy`와 IL2CPP metadata 기반 TypeTree로 읽고 재저장한다.
- 텍스트는 Unity `TextAsset`을 추출해 영어·중국어·일본어·한국어를 한 행에 둔 CSV workbook으로 관리한다.
- 번역은 키라우터 초벌 결과, 판타지 용어 사전, 오타·마크업 검토 기록을 거쳐 TextAsset에 주입한다.
- TMP 폰트와 메뉴·행동 버튼·스킬 UI는 `sharedassets0.assets`, `sharedassets1.assets`, `level0`, `level1`을 대상으로 패치한다.
- 기준 APK는 기본 APK와 `arm64-v8a` split APK로 구성되며 `zipalign`, `apksigner`, `adb install-multiple`로 검증한다. 원본 병행 설치판은 ARM64 라이브러리를 합친 단일 APK이며 `adb install -r`로 검증한다.
- 현재 기준판은 LSPatch 모듈이 아니라 직접 수정·재서명한 APK 방식이다.
- 병행 설치판은 패키지명을 바꿔 원본 앱과 공존시키며, Unity 세이브 경로도 원본과 분리된다.

## 폰트 기준

- 적용 폰트: `work/fonts/pretendard/Pretendard-Regular.ttf`
- Mac·Windows는 한글 완성형·자모 1,288자를 86pt로 렌더링한다.
- Android는 원본 TMP 구조를 유지하기 위해 동일 문자 집합을 40pt로 기존 단독 참조 glyph 슬롯에 렌더링한다.
- 세 플랫폼 모두 Pretendard의 실제 글자별 잉크 bbox를 기준으로 한글 advance를 계산하고, `-3/86em` 광학 자간과 TMP `normalStyle 0.35`를 적용한다. Android 40pt atlas의 자간은 같은 비율인 약 `-1.40px`다.
- Mac·Windows SDF atlas는 `8192×8192`, padding `9`, render mode `4169`로 직접 생성한다.

개별 글자별 임시 보정이나 과거 나눔바른고딕 공통 셀 POC는 기준판에 적용하지 않는다.

## Android 2.7.13 당시 확정 레이아웃

- 메인 메뉴, 지역, 분노, 그림, 오만, 상점, 스토리, 파티, 일과 메뉴 제목을 가로 중앙 정렬한다.
- `루틴 메뉴`는 `일과 메뉴`로 통일한다.
- 상단 행동 탭 5개를 중앙 정렬한다.
- 런타임 생성 행동 버튼 템플릿 3종의 글꼴 크기를 기존 대비 `0.965`배로 줄인다. 긴 문구만 따로 축소하지 않는다.
- 파티와 예약 스킬명은 가로 중앙 정렬한다.
- 예약 스킬 템플릿은 세로 `Middle` 정렬과 대응 파티 템플릿의 TMP 스타일·세로 RectTransform 값을 사용한다.

### 모바일 파티 헤더 유지 기준

- 대상은 PC `[Template]AllyParty`가 아니라 모바일 `[MobileTemplate]AllyParty`와 `[MobileTemplate]AllyReserve`다.
- 헤더 위치의 기준은 헤더에 보이는 숫자 글자의 중심이 아니라, 실제 값 행의 각 배경 셀 경계와 셀 중심이다.
- 상태 헤더 표기는 `이름`, `레벨`, `HP`, `물·공`, `물·방`, `마·공`, `마·방`으로 유지한다.
- `이름`부터 `마·방`까지 헤더 TMP 글자 크기는 기존 `이름` 헤더 크기(12)와 동일하게 유지한다.
- `레벨`은 실제 레벨 셀 중앙에 맞추고, `체력`부터 `마·방`은 각 값 셀 중앙을 기준으로 같은 간격으로 배치한다. 숫자 표시가 오른쪽 정렬이라는 이유로 헤더를 숫자 글자 중심에 맞추지 않는다.
- 2026-07-30 실기기 스크린샷 측정값: 레벨 헤더 `28`, 상태 헤더 `58, 105, 152, 199, 246`(모바일 헤더 RectTransform 로컬 X).
- 파티 스킬 선택 라벨 `General`은 `일반`으로 유지한다.

현재 패치는 고정된 과거 path ID보다 대상 자산의 오브젝트 이름과 계층을 우선해 찾는다. 재현용 도구는 `work/tools/`에 보존한다.

## 검증 및 남은 이슈

- `apksigner` 검증, `adb install-multiple` 설치, 타이틀 화면, 게임 내부 주요 UI 확인 완료.
- 일부 영문, 예: `Unlock`,은 원문 범주 확인 후 추가 번역할 수 있다.
- 긴 문구가 들어가는 개별 버튼·팝업은 실제 화면에 따라 추가 미세 조정할 수 있다.
- 모바일 파티 헤더는 실제 값 행 스크린샷에서 셀 경계를 확인한 뒤에만 좌표를 확정한다. 임의의 보정값을 기준으로 삼지 않는다.
- 결제·Play Billing 동작은 이 기준판의 범위가 아니며, 결제 우회나 구매 검증 변경은 적용하지 않는다.

## 프로젝트 보존 범위

반복 제작된 POC APK와 이전 빌드는 제외하고, 번역 원장·용어 사전·검증 기록·폰트·패치 스크립트·설치 가능한 기준 릴리스만 저장한다. 테스트용 서명키와 원본 키스토어는 저장소에 포함하지 않는다.
