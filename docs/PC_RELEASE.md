# PC 배포 안내

이 패치는 현재 실행 확인된 Steam PC판의 전체 한글 UI 모드입니다.

## 설치

1. 게임을 종료합니다.
2. Steam 라이브러리에서 `Your Chronicle`을 우클릭하고 **관리 → 로컬 파일 보기**를 엽니다.
3. 압축파일을 게임 설치 폴더에 그대로 풉니다.
4. 다음 8개 파일이 교체되었는지 확인합니다. `.resS` 사이드카 파일을 빼면 모드가 정상 적용되지 않을 수 있습니다.

   ```text
   YourChronicle_Data/resources.assets
   YourChronicle_Data/sharedassets0.assets
   YourChronicle_Data/sharedassets1.assets
   YourChronicle_Data/level0
   YourChronicle_Data/level1
   YourChronicle_Data/resources.assets.resS
   YourChronicle_Data/sharedassets0.assets.resS
   YourChronicle_Data/sharedassets1.assets.resS
   ```

압축파일에는 위 경로 구조가 포함되어 있으므로, 게임 실행 파일이 있는 폴더를 압축 해제 위치로 선택하면 됩니다.

## 원상복구

설치 전에 위 5개 원본 파일을 다른 위치에 복사해 두었다가 문제가 생기면 다시 덮어씁니다.

## 배포 구성

- Git 저장소: 패치 코드와 작업 문서
- 배포 ZIP: `your-chronicle-windows-ko-v1.011.zip` (Steam 2.7.16)
- ZIP 내용: `YourChronicle_Data` 아래의 PC 한패 파일 8개와 이 안내문

원본 게임 파일, APK, 서명 키, 임시 빌드 산출물은 배포파일에 포함하지 않습니다.
