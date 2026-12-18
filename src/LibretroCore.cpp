// LibretroCore.cpp — libretro .dll/.so 동적 로딩 및 콜백

#include "LibretroCore.h"
#include "EmulatorState.h"
#include "AppSettings.h"

#include <QDebug>
#include <QFile>
#include <QSet>
#include <QCoreApplication>
#include <QStringList>
#include <cstdarg>
#include <cstring>
#include "NetplayManager.h"

#ifdef _WIN32
#  include <windows.h>
#else
#  include <dlfcn.h>
#endif

// ── 전역 코어 포인터 (정적 콜백에서 인스턴스 접근용) ──────
static LibretroCore* g_core = nullptr;

// ── 생성자/소멸자 ─────────────────────────────────────────
LibretroCore::LibretroCore(QObject* parent)
    : QObject(parent)
{
    g_core = this;
}

LibretroCore::~LibretroCore() {
    unloadGame();
    unload();
    if (g_core == this) g_core = nullptr;
}

// ── 라이브러리 로딩 ───────────────────────────────────────
void* LibretroCore::getProcAddress(const char* name) {
#ifdef _WIN32
    return reinterpret_cast<void*>(
        GetProcAddress(static_cast<HMODULE>(m_handle), name));
#else
    return dlsym(m_handle, name);
#endif
}

bool LibretroCore::loadAllProcs() {
#define LOAD(fn) \
    m_##fn = reinterpret_cast<fn##_t>(getProcAddress(#fn)); \
    if (!m_##fn) { emit logMessage(QString("Missing: ") + #fn); return false; }

    LOAD(retro_init)
    LOAD(retro_deinit)
    LOAD(retro_api_version)
    LOAD(retro_get_system_info)
    LOAD(retro_get_system_av_info)
    LOAD(retro_load_game)
    LOAD(retro_unload_game)
    LOAD(retro_run)
    LOAD(retro_serialize_size)
    LOAD(retro_serialize)
    LOAD(retro_unserialize)
    LOAD(retro_reset)
    LOAD(retro_set_environment)
    LOAD(retro_set_video_refresh)
    LOAD(retro_set_audio_sample)
    LOAD(retro_set_audio_sample_batch)
    LOAD(retro_set_input_poll)
    LOAD(retro_set_input_state)
#undef LOAD

    // 선택적 (없어도 동작)
    m_retro_get_memory_data = reinterpret_cast<retro_get_memory_data_t>(
        getProcAddress("retro_get_memory_data"));
    m_retro_get_memory_size = reinterpret_cast<retro_get_memory_size_t>(
        getProcAddress("retro_get_memory_size"));
    m_retro_set_cpd = reinterpret_cast<retro_set_controller_port_device_t>(
        getProcAddress("retro_set_controller_port_device"));

    return true;
}

bool LibretroCore::load(const QString& libPath) {
    if (m_loaded) unload();
    m_libPath = libPath;

#ifdef _WIN32
    m_handle = LoadLibraryW(libPath.toStdWString().c_str());
    if (!m_handle) {
        emit logMessage(QString("LoadLibrary 실패: %1 (오류: %2)")
                        .arg(libPath).arg(GetLastError()));
        return false;
    }
#else
    m_handle = dlopen(libPath.toUtf8().constData(), RTLD_LAZY);
    if (!m_handle) {
        emit logMessage(QString("dlopen 실패: %1 (%2)")
                        .arg(libPath).arg(dlerror()));
        return false;
    }
#endif

    if (!loadAllProcs()) {
        unload();
        return false;
    }

    // 콜백 등록
    m_retro_set_environment(environmentCb);
    m_retro_set_video_refresh(videoRefreshCb);
    m_retro_set_audio_sample(audioSampleCb);
    m_retro_set_audio_sample_batch(audioSampleBatchCb);
    m_retro_set_input_poll(inputPollCb);
    m_retro_set_input_state(inputStateCb);

    // API 버전 확인
    unsigned api = m_retro_api_version();
    if (api != RETRO_API_VERSION) {
        emit logMessage(QString("경고: API 버전 불일치 (코어=%1, 기대=%2)")
                        .arg(api).arg(RETRO_API_VERSION));
    }

    // 시스템 정보
    m_retro_get_system_info(&m_sysInfo);

    // 코어 초기화
    m_retro_init();

    m_loaded = true;
    emit logMessage(QString("코어 로드: %1 %2")
                    .arg(m_sysInfo.library_name)
                    .arg(m_sysInfo.library_version));
    return true;
}

void LibretroCore::unload() {
    if (!m_handle) return;
    if (m_loaded && m_retro_deinit) m_retro_deinit();
    m_loaded = false;

#ifdef _WIN32
    FreeLibrary(static_cast<HMODULE>(m_handle));
#else
    dlclose(m_handle);
#endif
    m_handle = nullptr;
    std::memset(&m_sysInfo, 0, sizeof(m_sysInfo));
    std::memset(&m_avInfo,  0, sizeof(m_avInfo));
}

// ── 게임 로딩 ─────────────────────────────────────────────
bool LibretroCore::loadGame(const QString& romPath) {
    if (!m_loaded) return false;
    if (m_gameLoaded) unloadGame();

    // ★ 두 번째 게임부터는 코어를 통째로 다시 불러온다.
    //   FBNeo 코어는 버튼 정의(SET_INPUT_DESCRIPTORS)를 프로세스에서 처음 실행한 게임에서만 보내고,
    //   그 뒤로는 다시 보내지 않는다. 그대로 두면 앞 게임(예: 네오지오)의 버튼 이름이 다음 게임
    //   (예: 스트리트 파이터 II)에 남아 컨트롤 표가 엉뚱하게 나온다.
    if (m_hadGame && !m_libPath.isEmpty()) {
        const QString lib = m_libPath;
        const bool quiet = blockSignals(true);       // "코어 로드" 안내가 게임을 켤 때마다 뜨지 않게
        unload();
        const bool ok = load(lib);
        blockSignals(quiet);
        if (!ok) { emit logMessage("코어 다시 불러오기 실패: " + lib); return false; }
    }
    gState.inputDesc.clear();

    // ROM 파일 읽기
    QFile f(romPath);
    if (!f.open(QIODevice::ReadOnly)) {
        emit logMessage("ROM 파일 열기 실패: " + romPath);
        return false;
    }
    QByteArray romData = f.readAll();
    f.close();

    // need_fullpath 코어: 경로만 전달
    retro_game_info info{};
    QByteArray pathBa = romPath.toUtf8();
    info.path = pathBa.constData();
    if (!m_sysInfo.need_fullpath) {
        info.data = romData.constData();
        info.size = static_cast<size_t>(romData.size());
    }

    if (!m_retro_load_game(&info)) {
        emit logMessage("retro_load_game 실패: " + romPath);
        return false;
    }

    // AV 정보
    m_retro_get_system_av_info(&m_avInfo);
    m_fps = m_avInfo.timing.fps > 0 ? m_avInfo.timing.fps : 60.0;
    gState.coreFps        = m_fps;
    gState.coreSampleRate = m_avInfo.timing.sample_rate > 0
                            ? m_avInfo.timing.sample_rate : 44100.0;

    // (건 게임 판별과 장치 전환은 코어가 입력 설명을 보내는 첫 프레임에 한다 — run() 참고)
    gState.gunMode = false;
    gState.gunX = gState.gunY = 0;
    gState.gunOff = gState.gunTrig = gState.gunAux = false;
    gState.gunTrigHold = gState.gunAuxHold = 0;
    m_gameLoaded = true;
    m_hadGame = true;
    gState.gameLoaded = true;
    emit logMessage(QString("ROM 로드: %1 (FPS=%2)")
                    .arg(romPath).arg(m_fps, 0, 'f', 2));
    return true;
}

void LibretroCore::unloadGame() {
    if (!m_gameLoaded || !m_retro_unload_game) return;
    m_retro_unload_game();
    m_gameLoaded = false;
    gState.gameLoaded = false;
    // 다음 게임이 건 게임이 아닐 수 있으니 1P 포트를 일반 패드로 되돌린다
    if (gState.gunMode && m_retro_set_cpd) m_retro_set_cpd(0, RETRO_DEVICE_JOYPAD);
    gState.gunMode = gState.gunGame = false;
    m_gunPending = false;
}

// ── 에뮬레이션 ────────────────────────────────────────────
void LibretroCore::run() {
    if (m_gunPending && m_retro_set_cpd) {
        m_gunPending = false;
        m_retro_set_cpd(0, RETRO_DEVICE_LIGHTGUN);
        gState.gunMode = true;
    }
    if (m_retro_run) m_retro_run();
}

void LibretroCore::reset() {
    if (m_retro_reset) m_retro_reset();
}

// ── 세이브스테이트 ───────────────────────────────────────
size_t LibretroCore::serializeSize() {
    return m_retro_serialize_size ? m_retro_serialize_size() : 0;
}

bool LibretroCore::serialize(void* data, size_t size) {
    return m_retro_serialize ? m_retro_serialize(data, size) : false;
}

bool LibretroCore::unserialize(const void* data, size_t size) {
    return m_retro_unserialize ? m_retro_unserialize(data, size) : false;
}

void* LibretroCore::getMemoryData(unsigned memId) {
    return m_retro_get_memory_data ? m_retro_get_memory_data(memId) : nullptr;
}
size_t LibretroCore::getMemorySize(unsigned memId) {
    return m_retro_get_memory_size ? m_retro_get_memory_size(memId) : 0;
}

// ── 경로 설정 ────────────────────────────────────────────
void LibretroCore::setSystemDir(const QString& dir) {
    m_systemDirBa = dir.toUtf8();
    gState.systemDir = m_systemDirBa;
}

void LibretroCore::setSaveDir(const QString& dir) {
    m_saveDirBa = dir.toUtf8();
    gState.saveDir = m_saveDirBa;
}

// ════════════════════════════════════════════════════════════
//  정적 콜백 구현
// ════════════════════════════════════════════════════════════

bool LibretroCore::environmentCb(unsigned cmd, void* data) {
    if (!g_core) return false;

    switch (cmd) {
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: {
        auto fmt = static_cast<retro_pixel_format*>(data);
        g_core->m_pixelFormat = *fmt;
        gState.pixelFormat = *fmt;
        return true;
    }
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
        *static_cast<const char**>(data) = gState.systemDir.constData();
        return !gState.systemDir.isEmpty();

    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *static_cast<const char**>(data) = gState.saveDir.constData();
        return !gState.saveDir.isEmpty();

    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS: {
        // 코어가 현재 게임의 버튼 의미를 알려준다.
        //   예) NeoGeo → id 1 = "Button A", id 0 = "Button B" ...
        //   이 정보가 있어야 "네오지오 A=약손" 같은 배치를 추측 없이 맞출 수 있다.
        gState.inputDesc.clear();
        gState.gunGame = false;
        auto d = static_cast<const retro_input_descriptor*>(data);
        while (d && d->description) {
            static const bool kLogD = qEnvironmentVariableIsSet("FBNRX_INPUT_LOG");
            if (kLogD && d->port == 0)
                qDebug("[INPUT] desc dev=%u idx=%u id=%u \"%s\"", d->device, d->index, d->id, d->description);
            if (d->port == 0 && d->description && std::strncmp(d->description, "Gun X", 5) == 0)
                gState.gunGame = true;   // 건 슈팅 게임
            if (d->port == 0 && d->device == RETRO_DEVICE_JOYPAD && d->id < 16)
                gState.inputDesc.insert(int(d->id),
                                        QString::fromUtf8(d->description).trimmed());
            ++d;
        }
        // 건 게임이면 다음 프레임 직전에 1P 포트를 라이트건 장치로 바꾼다 (환경 콜백 안에서 바꾸지 않는다)
        if (gState.gunGame && gSettings.lightgunEnabled && g_core) g_core->m_gunPending = true;
        qDebug() << "[core] 입력 설명" << gState.inputDesc.size() << "개 수신";
        return true;
    }
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: {
        auto cb = static_cast<retro_log_callback*>(data);
        cb->log = logCb;
        return true;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        auto var = static_cast<retro_variable*>(data);
        if (!var->key) return false;
        QString key = QString::fromUtf8(var->key);
        if (gState.variables.contains(key)) {
            // static buffer — 생명 주기 주의 (Phase4에서 개선)
            static QHash<QString, QByteArray> valCache;
            valCache[key] = gState.variables[key].toUtf8();
            var->value = valCache[key].constData();
            return true;
        }
        return false;
    }
    case RETRO_ENVIRONMENT_SET_VARIABLES: {
        auto vars = static_cast<const retro_variable*>(data);
        while (vars && vars->key) {
            QString key = QString::fromUtf8(vars->key);
            QString raw = QString::fromUtf8(vars->value ? vars->value : "");
            // 포맷: "설명 텍스트; opt1|opt2|opt3"
            int semi = raw.indexOf(';');
            QString desc = (semi >= 0) ? raw.left(semi).trimmed() : key;
            QString opts = (semi >= 0) ? raw.mid(semi + 2).trimmed() : raw;
            QStringList choices = opts.split('|');
            for (QString& c : choices) c = c.trimmed();
            choices.removeAll({});

            gState.variableDescriptions[key] = desc;
            gState.variableOptions[key]       = choices;
            // 첫 번째 옵션이 libretro 기본값
            if (!gState.variables.contains(key) && !choices.isEmpty())
                gState.variables[key] = choices.first();
            ++vars;
        }
        return true;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: {
        *static_cast<bool*>(data) = gState.variablesUpdated.exchange(false);
        return true;
    }
    case RETRO_ENVIRONMENT_SET_ROTATION: {
        // 코어가 요청하는 화면 회전: 0=0°, 1=90°CCW, 2=180°, 3=270°CCW(=90°CW)
        unsigned rot = *static_cast<const unsigned*>(data);
        gState.videoRotation = static_cast<int>(rot & 3);
        return true;
    }
    case RETRO_ENVIRONMENT_SET_GEOMETRY: {
        auto geom = static_cast<const retro_game_geometry*>(data);
        if (g_core->m_gameLoaded) {
            g_core->m_avInfo.geometry = *geom;
        }
        return true;
    }
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO: {
        // 진단: FBNRX_INPUT_LOG=1 이면 코어가 포트마다 지원하는 장치 종류를 로그로 남긴다
        static const bool kLog = qEnvironmentVariableIsSet("FBNRX_INPUT_LOG");
        if (kLog && data) {
            struct Desc { const char* desc; unsigned id; };
            struct Info { const Desc* types; unsigned num; };
            const Info* ports = static_cast<const Info*>(data);
            for (int p = 0; ports[p].types; ++p)
                for (unsigned i = 0; i < ports[p].num; ++i)
                    qDebug("[INPUT] port%d type: \"%s\" id=%u", p, ports[p].types[i].desc, ports[p].types[i].id);
        }
        return false;
    }
    case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
        return false;  // 비트마스크 미지원 — false 반환으로 id-based 쿼리 유지

    // ── 롤백 넷플레이 세이브스테이트 컨텍스트 ───────────────────
    // FBNeo: 이 값이 없으면 hiscore.dat 등 비결정론적 데이터 포함 포맷 사용
    //        → retro_serialize()가 절대 포인터를 포함 → 크로스-머신 unserialize 크래시
    //
    // crash_log.txt 실측으로 확인된 FBNeo v1.0.0.03 사용 값:
    //   · 65608 = 72 | 0x10000  (EXPERIMENTAL 버전, 실측)
    //   · 127                   (최신 libretro 스펙 대비 호환용)
    case RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT:       // 127
    case RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT_EX: {  // 65608 = 72|0x10000
        // FBNeo는 data=null로 "지원하냐?" 프로브를 먼저 보냄
        // → null이면 true 반환(지원 표명)만 하고 쓰지 않는다
        // → 이후 valid ptr로 다시 호출 시 실제 컨텍스트 값 기록
        if (!data) return true;
        static const bool kForceCtx = qEnvironmentVariableIsSet("FBNRX_SOLO_CTX");
        bool netActive = gNetplay().active() || kForceCtx;
        int ctx = netActive
                  ? RETRO_SAVESTATE_CONTEXT_ROLLBACK_NETPLAY
                  : RETRO_SAVESTATE_CONTEXT_NORMAL;
        *static_cast<int*>(data) = ctx;
        // per-serialize 마다 호출되므로 로그 제거 (플러드 방지)
        return true;
    }

    default:
        return false;
    }
}

void LibretroCore::videoRefreshCb(const void* data, unsigned w, unsigned h, size_t pitch) {
    if (!data) return;

    // bpp는 현재 pitch 기반 sz 계산에 불필요 (pitch가 이미 바이트 단위)
    Q_UNUSED(w)
    size_t sz = static_cast<size_t>(h) * pitch;
    if (static_cast<size_t>(gState.videoBuffer.size()) != sz)
        gState.videoBuffer.resize(static_cast<int>(sz));
    std::memcpy(gState.videoBuffer.data(), data, sz);

    gState.videoWidth  = w;
    gState.videoHeight = h;
    gState.videoPitch  = pitch;
    // 플래시 감소: 에뮬이 낸 모든 프레임을 검사한다 (롤백 재시뮬레이션 프레임은 화면에 안 나가므로 제외)
    if (!gState.netplayResim)
        gState.flashGain = gState.flashGuard.process(
            reinterpret_cast<const uint8_t*>(data), int(w), int(h), pitch,
            gState.pixelFormat == RETRO_PIXEL_FORMAT_XRGB8888);
    {   // 진단: FBNRX_FLASH_LOG=1 이면 플래시로 판정된 프레임을 로그로 남긴다
        static const bool kLog = qEnvironmentVariableIsSet("FBNRX_FLASH_LOG");
        if (kLog && gState.flashGain < 0.999f)
            qDebug("[FLASH] frame=%d gain=%.2f", gState.frameCount, double(gState.flashGain));
        static const bool kAll = qEnvironmentVariable("FBNRX_FLASH_LOG") == QLatin1String("2");
        if (kAll) {   // 모든 프레임의 수치 (임계값 점검용)
            const auto& s = gState.flashGuard.last;
            qDebug("[FSTAT] %d %.3f %.3f %.3f %.3f %.2f", gState.frameCount, double(s.mean), double(s.white),
                   double(s.step), double(s.ref), double(gState.flashGain));
        }
    }
    gState.frameReady.store(true, std::memory_order_release);
}

void LibretroCore::audioSampleCb(int16_t left, int16_t right) {
    if (gState.netplayResim) return;
    int16_t buf[2] = {left, right};
    gState.audioPending.append(reinterpret_cast<const char*>(buf), 4);
    if (gState.isRecording)
        gState.audioRecBuf.append(reinterpret_cast<const char*>(buf), 4);
}

size_t LibretroCore::audioSampleBatchCb(const int16_t* data, size_t frames) {
    if (gState.netplayResim) return frames;
    const int bytes = static_cast<int>(frames * 4);
    gState.audioPending.append(reinterpret_cast<const char*>(data), bytes);
    if (gState.isRecording)
        gState.audioRecBuf.append(reinterpret_cast<const char*>(data), bytes);
    return frames;
}

void LibretroCore::inputPollCb() {
    // 게임패드 폴링은 MainWindow의 에뮬 루프에서 처리
}

int16_t LibretroCore::inputStateCb(unsigned port, unsigned device,
                                    unsigned index, unsigned id) {
    {   // 진단: 조이패드 말고 코어가 실제로 물어보는 입력 (FBNRX_INPUT_LOG=1)
        static const bool kLog = qEnvironmentVariableIsSet("FBNRX_INPUT_LOG");
        if (kLog) {
            static QSet<quint64> seen;
            const quint64 k = (quint64(port) << 48) | (quint64(device) << 32) | (quint64(index) << 16) | id;
            if (!seen.contains(k)) { seen.insert(k); qDebug("[INPUT] 요청 port=%u device=%u index=%u id=%u", port, device, index, id); }
        }
    }
    // ── 라이트건 / 포인터: 마우스·터치가 만든 조준 위치와 방아쇠 ──────────
    if (gState.gunMode && port == 0) {
        const unsigned dev = device & 0xFF;
        if (dev == RETRO_DEVICE_LIGHTGUN) {
            switch (id) {
            case RETRO_DEVICE_ID_LIGHTGUN_SCREEN_X:     return int16_t(gState.gunX);
            case RETRO_DEVICE_ID_LIGHTGUN_SCREEN_Y:     return int16_t(gState.gunY);
            case RETRO_DEVICE_ID_LIGHTGUN_IS_OFFSCREEN: return gState.gunOff ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_TRIGGER:
                return (gState.gunTrig || gState.gunTrigHold > 0 || gState.keys[RETRO_DEVICE_ID_JOYPAD_B]) ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_AUX_A:
            case RETRO_DEVICE_ID_LIGHTGUN_RELOAD:
                return (gState.gunAux || gState.gunAuxHold > 0 || gState.keys[RETRO_DEVICE_ID_JOYPAD_A]) ? 1 : 0;
            case RETRO_DEVICE_ID_LIGHTGUN_START:        return gState.keys[RETRO_DEVICE_ID_JOYPAD_START];
            case RETRO_DEVICE_ID_LIGHTGUN_SELECT:       return gState.keys[RETRO_DEVICE_ID_JOYPAD_SELECT];
            default: return 0;
            }
        }
    }
    if (device != RETRO_DEVICE_JOYPAD || id >= 16) return 0;

    // 1P↔2P 스왑 모드: port 0↔1 교환 (싱글 플레이 연습용)
    if (gState.swapPlayers) {
        if (port == 0) return gState.p2Keys[id];
        if (port == 1) return gState.keys[id];
    }
    // port 0: 터보/넷플레이 처리된 keys 사용 (rawKeys는 터보 미적용)
    if (port == 0) return gState.keys[id];
    if (port == 1) return gState.p2Keys[id];
    if (port == 2) return gState.p3Keys[id];   // 3P (로컬 멀티)
    if (port == 3) return gState.p4Keys[id];   // 4P
    return 0;
}

void LibretroCore::logCb(retro_log_level level, const char* fmt, ...) {
    char buf[512];
    va_list args;
    va_start(args, fmt);
    vsnprintf(buf, sizeof(buf), fmt, args);
    va_end(args);

    // 콘솔 출력 (항상)
    if (level >= RETRO_LOG_WARN)
        qDebug() << "[Core]" << buf;

    // UI EVENTS 패널로 전달 (WARN 이상)
    if (level >= RETRO_LOG_WARN && g_core) {
        const char* prefix = (level == RETRO_LOG_ERROR) ? "❌ " : "⚠ ";
        emit g_core->logMessage(QString(prefix) + QString::fromUtf8(buf).trimmed());
    }
}
