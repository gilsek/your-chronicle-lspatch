# Your Chronicle 한글 패치 프로젝트

유어 크로니클 한글 패치의 기준 프로젝트입니다.

## 현재 기준판

- 최신 패치: Mac·Windows `v1.011` / Android `v1.010`
- 게임 버전: Mac·Windows `2.7.16` / Android `2.7.15`
- Steam build: Mac·Windows `25001959`
- 상태: Mac·Windows 2.7.16 빌드·설치 완료, Android 공식 2.7.16 원본 대기

이번 기준판에는 전체 번역 workbook, 판타지 용어 사전·검증 기록, 텍스트/폰트/레이아웃 패치 스크립트와 Pretendard Regular 원본 폰트가 포함되어 있습니다.

현재 기술 구성과 확정 레이아웃은 [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)에 정리되어 있습니다.
Mac·Windows·Android의 서로 다른 입력과 명령은 [플랫폼별 빌드](docs/BUILD_PLATFORMS.md)에 고정했습니다.

## 한글화 화면

패드 메인 화면의 한글화 적용 예시입니다.

![패드 메인 화면 한글화 예시](docs/images/your-chronicle-main-screen-ko.png)

## 작업 원칙

이후 작업의 기준은 Git 태그 `v1.008`과 현재 패치 코드입니다. Steam PC판과 APK는 각각의 깨끗한 최신 클라이언트를 기반으로 다시 빌드하며, Mac 완성 자산이나 이전 빌드 산출물을 입력으로 재사용하지 않습니다. 자세한 기준은 [v1.008 기준점](docs/PROJECT_BASELINE.md)에 기록되어 있습니다.

파티 헤더는 숫자 글자의 위치가 아니라 실제 값 셀의 경계와 중심을 기준으로 맞춥니다. PC·모바일 파티와 예비 파티를 모두 검증하며, 스킬 값은 가로·세로 중앙 정렬합니다. 모바일 `Level`은 상태 화면에만 표시되어 스킬 값과 겹치지 않아야 합니다.

테스트용 키스토어, 원본 APK 추출물, UnityPy 가상환경, 대형 중간 빌드 디렉터리는 저장소에서 제외했습니다. 서명키는 저장소에 넣지 않습니다.

## Steam Mac 2.7.16

`v1.011`은 Steam 업데이트로 교체된 2.7.16 자산에 전체 번역·Pretendard·정적 라벨·레이아웃을 다시 적용합니다. 터치 화면 레이아웃 명칭, 신규 후원자 정보, 폭식·전체 로그 수정 문구를 포함하며 입력 해시는 `work/translation/mac_2.7.16_source.json`, 추가 번역은 `work/translation/mac_2.7.16_overrides.csv`에 고정되어 있습니다.

## Android 2.7.15

패드에서 추출한 공식 `base.apk`와 `arm64-v8a` split을 원본으로 사용하며, 입력 해시는 `work/translation/android_2.7.15_source.json`에 고정되어 있습니다. `work/tools/build_android_v1008.py`가 번역·Pretendard·정적 라벨·모바일 레이아웃을 현재 자산에 직접 적용합니다.

패드에는 공식 앱을 보존하고 `com.SamuraiGames.YourChronicle.ko` 패키지로 병행 설치했습니다. 현재 설치판은 게임 버전 `2.7.15`, versionCode `6120`이며 Android 2.7.16 공식 원본이 배포되면 갱신합니다.

Android 폰트는 원본 CJK 폰트 테이블을 유지한 채 필요한 glyph 슬롯만 Pretendard 한글로 교체한다. PC/Mac용 전체 폰트 재생성 경로를 Android에 사용하면 안 된다.

## Steam Windows 2.7.16

Steam Windows 한패는 `your-chronicle-windows-ko-v1.011.zip`을 게임 설치 폴더에 그대로 압축 해제합니다. 원본과 출력 해시는 `work/translation/windows_2.7.16_source.json` 및 빌드 manifest로 검증합니다. 자세한 내용은 [PC 배포 안내](docs/PC_RELEASE.md)를 참고합니다.

## 폴더 안내

- `work/tools/`: 추출·번역 workbook·텍스트·폰트·APK 빌드 도구
- `work/translation/`: 번역 원장, 용어 사전, 검증 기록
- `work/fonts/pretendard/`: 적용에 사용한 Pretendard Regular 원본 폰트와 라이선스
- `docs/`: 프로젝트 운영 메모
