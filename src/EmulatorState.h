#pragma once
// EmulatorState.h — 에뮬레이터 전역 상태 (Python의 EmulatorState 클래스 대응)

#include <QByteArray>
#include <QImage>
#include <QString>
#include <QSet>
#include <QHash>
#include <atomic>
#include <array>

#include "libretro.h"
#include "FlashGuard.h"

// ── 에뮬레이터 전역 상태 ──────────────────────────────────
struct EmulatorState {
    // ── 게임 상태 ──────────────────────────────────────────
    bool    gameLoaded      = false;
    bool    isPaused        = false;
    bool    fastForward     = false;
    double  coreFps         = 60.0;
    double  coreSampleRate  = 44100.0;  // 코어가 실제로 출력하는 샘플레이트
    int     frameCount      = 0;
    int     gameLoadFrame   = 0;  // 게임 로드 시점 프레임 (치트 딜레이 기준)

    // ── 입력 ──────────────────────────────────────────────
    // rawKeys: 물리 키보드/패드 상태 (항상 현재)
    // keys   : P1 논리 입력 (넷플레이 처리 후)
    // p2Keys : P2 논리 입력
    std::array<int, 16> rawKeys  = {};
    std::array<int, 16> keys     = {};
    std::array<int, 16> p2Keys   = {};
    // 3P/4P — 로컬 멀티플레이용. 넷플레이와 1P↔2P 스왑은 위 keys/p2Keys 만
    // 사용하므로, 아래를 추가해도 기존 동작에 영향이 없다.
    std::array<int, 16> p3Keys   = {};
    std::array<int, 16> p4Keys   = {};

    // 연습용 1P↔2P 포트 스왑 (싱글 플레이 연습 모드)
    bool swapPlayers = false;

    // ── 서비스 모드 ─────────────────────────────────────────
    // true 일 때만 START 장누름이 코어로 전달됨 (기판 서비스 메뉴 진입 허용)
    // ` (백틱) 키로 토글. 5초(300프레임) 후 자동 해제.
    bool serviceMode        = false;
    int  serviceModeFrames  = 0;    // 활성화 후 경과 프레임

    // 현재 눌린 키보드 인덱스 집합
    QSet<int>   kbHeld;

    // ── 터보 ──────────────────────────────────────────────
    // turboBtns: libretro 버튼인덱스 → 터보 활성 여부
    QHash<int, bool> turboBtns;
    // 터보 주기 (프레임). 기본 6 = ON 6프레임 / OFF 6프레임
    int  turboPeriod = 6;
    // 내부 카운터 (MainWindow 에서 증가)
    int  turboFrame  = 0;

    // ── 넷플레이 ────────────────────────────────────────────
    bool netplayResim = false;  // 롤백 재시뮬레이션 중 (오디오 억제)

    // ── 비디오 ────────────────────────────────────────────
    QByteArray          videoBuffer;   // retro_video_refresh 에서 복사된 프레임
    unsigned            videoWidth  = 0;
    unsigned            videoHeight = 0;
    size_t              videoPitch  = 0;
    retro_pixel_format  pixelFormat = RETRO_PIXEL_FORMAT_RGB565;
    std::atomic<bool>   frameReady  = false;

    // ── 라이트건 (건 슈팅 게임: 마우스/터치 = 조준 위치, 클릭 = 방아쇠) ──
    bool  gunGame    = false;   // 코어가 이 게임을 건 게임으로 알렸다 (입력 설명에 "Gun X")
    bool  gunMode    = false;   // 1P 포트를 라이트건 장치로 쓰는 중
    int   gunX       = 0;       // 게임 화면 기준 -32767 ~ 32767
    int   gunY       = 0;
    bool  gunOff     = false;   // 화면 밖을 조준 중 (재장전 동작)
    bool  gunTrig    = false;   // 방아쇠를 누르고 있다
    int   gunTrigHold = 0;      // 짧은 탭도 코어가 놓치지 않게 몇 프레임 유지
    bool  gunAux     = false;   // 보조(재장전) 버튼
    int   gunAuxHold = 0;
    // 플래시 감소: 코어가 프레임을 낼 때마다 검사하고, 화면에 올릴 때 이 배율만큼 어둡게 한다 (1=그대로)
    FlashGuard          flashGuard;
    float               flashGain   = 1.0f;
    // 코어가 보고한 회전값 (RETRO_ENVIRONMENT_SET_ROTATION)
    // 0=0°, 1=90°CCW, 2=180°, 3=270°CCW(=90°CW)
    int                 videoRotation = 0;

    // ── 오디오 ────────────────────────────────────────────
    QByteArray  audioPending;    // retro_audio_batch 로 누적된 PCM 데이터

    // ── 설정 경로 (코어에 전달) ────────────────────────────
    QByteArray  systemDir;
    QByteArray  saveDir;

    // ── DIP 스위치 / 변수 ─────────────────────────────────
    QHash<QString, QString>     variables;          // key → 현재 값
    QHash<QString, QStringList> variableOptions;    // key → ["opt1","opt2",...]
    QHash<QString, QString>     variableDescriptions; // key → 설명 텍스트

    // 코어가 알려준 버튼 의미 (port 0 기준): libretro 버튼 id → 이름
    //   예) NeoGeo: 1="Button A", 0="Button B", 9="Button C", 8="Button D"
    //   컨트롤 매핑 UI 표시와 기종별 기본 배치 계산에 사용.
    QHash<int, QString>         inputDesc;
    std::atomic<bool>           variablesUpdated = false; // SET_VARIABLE 후 true

    // ── 녹화 ──────────────────────────────────────────────
    std::atomic<bool> isRecording{false};
    QByteArray        audioRecBuf;      // 녹화용 오디오 복사본 (main thread만 접근)
    QString           lastRecordPath;    // 현재 녹화 중인 파일 경로 (togglePreviewRecord 참조용)

    // 싱글톤 접근
    static EmulatorState& instance() {
        static EmulatorState s;
        return s;
    }

private:
    EmulatorState() = default;
};

// 전역 참조 (편의)
inline EmulatorState& gState = EmulatorState::instance();
