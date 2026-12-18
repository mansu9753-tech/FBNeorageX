# FBNeoRageX v2.5.0

> Steam Deck Flatpak installer, light gun support, a rebuilt flash guard, and several input fixes.
> 스팀덱 Flatpak 설치 파일, 라이트건, 다시 만든 플래시 감소, 입력 관련 수정.

---

## ✨ New / 새 기능

| English | 한국어 |
|---|---|
| **Steam Deck Flatpak** (`FBNeoRageX.flatpak`): double-click to install from Discover. Put ROMs and the core in `~/FBNeoRageX` (names.txt is copied there on first run). | **스팀덱 Flatpak**(`FBNeoRageX.flatpak`): 더블클릭으로 설치. ROM 과 코어는 `~/FBNeoRageX` 에 넣습니다(names.txt 는 첫 실행 때 복사됨). |
| **Light gun**: in gun games the core reports "Gun X/Y"; touch or mouse position becomes the aim, left click / tap fires, right click reloads (shoots off-screen). Works at any scale mode or bezel. Toggle: CONTROLS → LIGHTGUN (MOUSE/TOUCH). Verified on House of the Dead (Steam Deck touch screen). Not synced in netplay. | **라이트건**: 코어가 "Gun X/Y" 를 알리는 건 게임에서 터치/마우스 위치가 조준점이 되고, 좌클릭·탭은 발사, 우클릭은 재장전(화면 밖 발사)입니다. 스케일 모드·베젤과 무관하게 정확합니다. 설정: CONTROLS → LIGHTGUN (MOUSE/TOUCH). 하우스 오브 더 데드에서 스팀덱 터치로 확인. 넷플레이에서는 동기화되지 않음. |
| **Flash guard rebuilt**: every emulated frame is checked; only whole-screen flashes are dimmed (fighting-game hit flashes where the background turns white, shotgun flashes). Partial brightening, TV-noise intros and fades are left alone. Works with any shader. Only ON/OFF now (the level setting was removed). | **플래시 감소 재작성**: 에뮬이 만든 모든 프레임을 검사하고, 화면 전체가 번쩍이는 프레임(배경이 하얘지는 대전 강타, 샷건 등)만 어둡게 합니다. 부분 밝아짐·TV 노이즈 인트로·페이드는 건드리지 않습니다. 어떤 셰이더에서도 동작. ON/OFF 만 있습니다(강도 설정 삭제). |
| New FBNeo cores (Namco System 11/12, Capcom ZN-1/2, Sega ST-V, Dynax, ...) run through the core; the menu shows ROM names, and categories fall back to ETC. | 새 FBNeo 코어(남코 시스템 11/12, 캡콤 ZN-1/2, 세가 ST-V, 다이낵스 등)의 게임은 코어로 실행됩니다. 메뉴에는 롬 이름으로 표시되고 기종 탭은 ETC 로 들어갑니다. |

## 🐛 Fixes / 수정

| English | 한국어 |
|---|---|
| **Steam Deck crash on launch** of the tar.gz package: libraries were packaged as dangling symlinks. The package now bundles the real files, restores exec permission, and the `.desktop` file no longer has a hard-coded path. | tar.gz 패키지가 **실행하자마자 종료**되던 문제: 라이브러리가 끊어진 링크로만 들어 있었습니다. 실제 파일을 포함하고, 실행 권한을 복구하며, `.desktop` 의 고정 경로를 없앴습니다. |
| **"Save for this platform"** in CONTROLS did not persist the mapping (only turbo). Gamepad **SELECT (coin)** had no default and had to be mapped for every game. | CONTROLS 의 **"이 기종 전체에 저장"** 이 매핑을 저장하지 않던 문제(터보만 저장됨), 게임패드 **SELECT(코인)** 기본 배정이 없어 매 게임마다 지정해야 하던 문제. |
| **Steam Deck: A button stuck "pressed"** after launching a game with A (kernel joystick buffer overflow while the game loads; the resync was discarded). The next A press cleared it. Please report if it still happens (launch.log lines `[pad] 상태 재동기 INIT`). | **스팀덱: A 로 게임을 실행하면 A 가 눌린 채 남는 문제**(게임 로딩 중 커널 조이스틱 버퍼가 넘치고, 다시 보내 준 상태를 버렸음). 계속되면 알려 주세요(launch.log 의 `[pad] 상태 재동기 INIT` 줄). |
| `names.txt` was not read under Flatpak. | Flatpak 에서 `names.txt` 를 읽지 못하던 문제. |
| Many new avatar items; small dead-code cleanup. | 아바타 아이템 다수 추가, 사용하지 않는 코드 정리. |

## ⚠️ Known notes / 알려 둘 점

- **The FBNeo core is not included.** Put `fbneo_libretro.dll` (Windows) or `fbneo_libretro.so` (x86_64 Linux / Steam Deck — not the AArch64 build) next to the program (Flatpak: `~/FBNeoRageX`). Use a recent core for the newly added systems.
  **FBNeo 코어는 포함되어 있지 않습니다.** 프로그램 옆(Flatpak 은 `~/FBNeoRageX`)에 `fbneo_libretro.dll`(Windows) 또는 `fbneo_libretro.so`(x86_64 리눅스/스팀덱, AArch64 아님)를 넣어 주세요. 새 기종은 최신 코어가 필요합니다.
- The flash guard thresholds were tuned on KOF98 and House of the Dead. A flash longer than ~0.2 s is treated as a bright scene and not dimmed.
  플래시 감소 기준은 KOF98·하우스 오브 더 데드로 맞췄습니다. 약 0.2초보다 길게 이어지는 밝은 화면은 장면으로 보고 어둡게 하지 않습니다.
- Light gun was verified only on House of the Dead. MULTIPLAYER is still under construction.
  라이트건은 하우스 오브 더 데드에서만 확인했습니다. 멀티플레이는 아직 공사중입니다.
- Windows Defender may flag the unsigned executable (heuristic).
  서명 없는 실행 파일이라 Windows Defender 가 오탐할 수 있습니다.

## 📦 Downloads / 다운로드

| File / 파일 | Platform |
|---|---|
| `FBNeoRageX.exe` | Windows 10/11 x64 — single portable executable / 단일 포터블 실행 파일 |
| `FBNeoRageX.flatpak` | Steam Deck (recommended) — `flatpak install --user FBNeoRageX.flatpak` or double-click / 스팀덱 권장 |
| `FBNeoRageX-linux-x86_64.tar.gz` | Linux x86_64 / Steam Deck (manual) |
