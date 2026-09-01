# 플랫폼별 빌드

Mac, Windows, Android는 번역 규칙과 Pretendard 원본만 공유한다. 한 플랫폼에서 생성한 Unity asset이나 패치 결과를 다른 플랫폼의 입력으로 사용하지 않는다.

## 공통 입력

- `work/translation/translation_workbook.final.csv`
- 대상 버전의 플랫폼별 override CSV
- `work/fonts/pretendard/Pretendard-Regular.ttf`
- 공식 v1.006 ZIP: 번역 문자열을 읽는 용도로만 사용
- 대상 플랫폼의 깨끗한 최신 클라이언트

원본 파일은 플랫폼별 source manifest의 SHA-256과 일치해야 한다. 게임 업데이트 후에는 기존 manifest나 빌드 산출물을 재사용하지 않고 새 원본에서 manifest를 다시 만든다.

## macOS

입력:

- `YourChronicle.app/Contents/Resources/Data`
- `YourChronicle.app/Contents/Frameworks/GameAssembly.dylib`
- `work/translation/mac_2.7.16_source.json`
- `work/translation/mac_2.7.16_overrides.csv`

빌드:

```sh
python3 work/tools/build_macos_v1008.py \
  /path/to/your-chronicle-mac-ko-v1.006.zip \
  "/path/to/YourChronicle.app/Contents/Resources/Data" \
  /path/to/output-macos \
  --manifest work/translation/mac_2.7.16_source.json \
  --overrides work/translation/mac_2.7.16_overrides.csv
```

Mac은 현재 Mac MonoBehaviour 헤더와 object ID를 보존한 뒤 PC용 Pretendard 86pt atlas를 생성한다. Windows와 동일하게 한글 `-3px` 광학 자간과 `normalStyle 0.35`를 적용한다. 출력 디렉터리의 8개 파일과 `build-manifest.json`을 게임 Data 디렉터리에 적용한다. Steam build `25001959`의 2.7.16 원본으로 `v1.011` 빌드·해시 검증과 설치를 완료했다.

## Windows

입력:

- `YourChronicle_Data`
- 실행 파일 옆의 `GameAssembly.dll`
- `YourChronicle_Data/il2cpp_data/Metadata/global-metadata.dat`
- `work/translation/windows_2.7.16_source.json`

깨끗한 Windows 클라이언트를 받은 최초 1회에 manifest를 만든다.

```powershell
py work/tools/capture_pc_source_manifest.py `
  windows 2.7.16 `
  "C:\path\to\YourChronicle_Data" `
  "C:\path\to\your-chronicle-mac-ko-v1.006.zip" `
  work\translation\windows_2.7.16_source.json
```

빌드:

```powershell
py work/tools/build_windows_v1008.py `
  "C:\path\to\your-chronicle-mac-ko-v1.006.zip" `
  "C:\path\to\YourChronicle_Data" `
  "C:\path\to\output-windows" `
  --manifest work\translation\windows_2.7.16_source.json `
  --overrides work\translation\mac_2.7.16_overrides.csv
```

Windows 빌더는 Windows `GameAssembly.dll`에서 TMP type tree를 만들고 Windows 원본 폰트를 재생성한다. v1.006 ZIP의 Mac 폰트 payload나 atlas는 이식하지 않는다. Steam build `25001959`의 깨끗한 Windows 2.7.16 원본으로 전체 빌드와 자동 검증을 통과했다. 출력 디렉터리의 8개 asset 파일과 `build-manifest.json`을 보관하고, 적용할 때는 asset 파일만 `YourChronicle_Data`에 복사한다.

## Android

현재 확인 가능한 공식 Android APK는 2.7.15/versionCode `6120`이다. 9월 1일 2.7.16 공식 APK가 배포되기 전에는 PC 자산을 Android 입력으로 사용하지 않고 기존 `v1.010` 설치판을 유지한다.

입력:

- 공식 `base.apk`
- 공식 `split_config.arm64_v8a.apk`
- `work/translation/android_2.7.15_source.json`

빌드:

```sh
python3 work/tools/build_android_v1008.py \
  /path/to/base.apk \
  /path/to/split_config.arm64_v8a.apk \
  /path/to/your-chronicle-mac-ko-v1.006.zip \
  /path/to/output-android \
  --manifest work/translation/android_2.7.15_source.json \
  --overrides work/translation/mac_2.7.15_overrides.csv \
  --patch-version v1.010
```

서명:

```sh
python3 work/tools/sign_apk_with_keychain.py \
  /path/to/output-android/your-chronicle-2.7.15-ko-v1.010-aligned.apk \
  /path/to/output-android/your-chronicle-android-ko-v1.010.apk
```

Android는 PC용 전체 폰트 재생성 함수를 사용하지 않는다. 원본 TMP 폰트의 문자·glyph·used/free rect 길이와 CJK를 유지하고 단독 참조 CJK 슬롯 1,288개만 Pretendard 한글로 교체한다. 40pt atlas에는 데스크톱 `-3/86em`과 같은 비율인 약 `-1.40px` 광학 자간과 `normalStyle 0.35`를 적용한다. `sharedassets1.assets`는 정상 Android 패키징과 동일하게 병합본과 split 파일을 함께 넣는다.

## 절대 금지

- Mac, Windows, Android의 완성 asset을 다른 플랫폼 빌드 입력으로 사용
- 과거 릴리스나 임시 추출 폴더를 현재 원본 대신 사용
- source manifest 해시 불일치를 무시
- Android에서 `rebuild_pretendard_font()` PC 경로 사용
- Android TMP 폰트의 CJK 전체 제거 또는 20,928개 문자 테이블 축소
- 실행 확인 전 버전 확정·릴리스

## 완료 기준

모든 플랫폼은 다음을 통과해야 확정한다.

1. source manifest 입력 해시 일치
2. 번역·정적 라벨·폰트·레이아웃 검증 통과
3. 빌드 산출물과 설치 파일 해시 일치
4. 실제 게임 진입 및 주요 화면 확인
5. 그 후에만 커밋·태그·릴리스
