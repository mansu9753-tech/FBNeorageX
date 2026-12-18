#pragma once
// FlashGuard.h — 플래시 감소 (눈 보호)
//
// 대전 격투의 강타, 메탈슬러그의 샷건처럼 "화면 전체가 아주 짧은 프레임 동안 확 밝아지는"
// 연출만 어둡게 한다. 켜고 끄기만 있다 (강도 조절 없음).
// 에뮬레이션에는 손대지 않는 화면 표시 전용 처리다 (세이브스테이트·넷플레이·녹화·스크린샷은 원본).
//
// ── 무엇을 플래시로 보나 ─────────────────────────────────────────
//  시작(번쩍이는 첫 프레임) — 전부 만족해야 한다.
//   1) 화면 거의 전체(kWhiteArea 이상)가 밝다.            → 화면 일부만 밝은 건 플래시가 아니다
//   2) 평소 밝기(ref)보다 kOnsetRise 이상 밝다.            → 원래 밝은 장면은 제외
//   3) 바로 앞 프레임보다 kStep 이상 갑자기 올라왔다.      → 서서히 밝아지는 페이드는 제외
//  이어짐 — 시작한 뒤에는 "평소보다 확실히 밝고(kHoldRise) 화면 절반 이상이 밝은" 동안 계속 어둡게 한다.
//   → 번쩍임이 몇 프레임 이어지거나 서서히 꺼지는 꼬리까지 같이 잡는다.
//  kHoldMax 프레임을 넘기면 연출이 아니라 밝은 장면으로 보고 풀어 준다.
//  인트로의 TV 노이즈·회색 깜빡임·로고 화면처럼 "전체가 하얗지 않은" 것은 잡지 않는다.
//
// ── 처리 ────────────────────────────────────────────────────────
//  · 코어가 프레임을 낼 때마다 검사한다 (화면에 올리는 프레임만 보면 번쩍이는 프레임을 놓친다).
//  · 플래시 프레임은 직전 평소 밝기(ref)에 맞춰 어둡게 한다 (어두운 장면이면 거의 검정).
//  · 끝나는 프레임부터는 바로 정상. 잔상 없음.
//  · 올리는 프레임 자체를 어둡게 하므로 어떤 셰이더 위에서도 똑같이 동작한다.

#include <algorithm>
#include <cstddef>
#include <cstdint>

class FlashGuard {
public:
    static constexpr int   kGX = 64, kGY = 48;
    static constexpr float kBright    = 0.75f;   // "하얀 칸" 기준 휘도
    static constexpr float kWhiteArea = 0.70f;   // 칸의 이 비율 이상이 하야야 전체 번쩍임 (KOF 타격 플래시는 배경만 흰색이고 캐릭터·HUD 가 남아 0.80 안팎이다)
    static constexpr float kStep      = 0.25f;   // 직전 프레임 대비 평균 휘도 상승 (갑작스러움). 흰색으로 6프레임에 걸쳐 서서히 넘어가는 장면 전환(≈0.2)은 제외
    static constexpr float kOnsetRise = 0.20f;   // 평소 밝기(ref) 대비 평균 휘도 상승 (시작)
    static constexpr float kHoldRise  = 0.20f;   // 이어짐 판정: 평소 대비 이만큼 밝고
    static constexpr float kHoldArea  = 0.50f;   //             화면의 이 비율 이상이 밝으면 계속
    static constexpr int   kHoldMax   = 12;      // 이보다 오래 이어지면 장면으로 본다 (60fps 에서 0.2초) — 흰 배경 타이틀 카드 등을 오래 어둡게 하지 않기 위해
    static constexpr float kMinGain   = 0.04f;

    void configure(bool on) { m_on = on; reset(); }
    bool enabled() const { return m_on; }
    // 진단용: 마지막으로 검사한 프레임의 수치
    struct Stats { float mean = 0, white = 0, step = 0, ref = 0; };
    Stats last;
    void reset() { m_havePrev = false; m_ref = -1.0f; m_hold = 0; m_inFlash = false; m_prevMean = 0.0f; }

    // 프레임 하나를 검사하고, 그 프레임에 곱할 밝기 배율(1 = 그대로)을 돌려준다.
    // xrgb: true=XRGB8888(BGRA 바이트 순서), false=RGB565
    float process(const uint8_t* buf, int w, int h, size_t pitch, bool xrgb) {
        if (!m_on || !buf || w <= 0 || h <= 0) return 1.0f;
        if (w != m_w || h != m_h) { m_w = w; m_h = h; reset(); }

        int white = 0;
        double sum = 0.0;
        for (int gy = 0; gy < kGY; ++gy) {
            const int y = std::min(h - 1, (gy * h + h / 2) / kGY);
            const uint8_t* row = buf + static_cast<size_t>(y) * pitch;
            for (int gx = 0; gx < kGX; ++gx) {
                const int x = std::min(w - 1, (gx * w + w / 2) / kGX);
                int r, g, b;
                if (xrgb) {
                    const uint8_t* p = row + static_cast<size_t>(x) * 4;
                    b = p[0]; g = p[1]; r = p[2];
                } else {
                    const uint16_t p = *reinterpret_cast<const uint16_t*>(row + static_cast<size_t>(x) * 2);
                    r = ((p >> 11) & 0x1F) << 3;
                    g = ((p >> 5) & 0x3F) << 2;
                    b = (p & 0x1F) << 3;
                }
                const float l = float((r * 77 + g * 150 + b * 29) >> 8) / 255.0f;
                sum += l;
                if (l >= kBright) ++white;
            }
        }
        const float mean      = float(sum / (kGX * kGY));
        const float whiteFrac = float(white) / (kGX * kGY);
        const float step      = m_havePrev ? (mean - m_prevMean) : 0.0f;
        m_prevMean = mean;
        m_havePrev = true;

        last = { mean, whiteFrac, step, m_ref };
        const bool allWhite = whiteFrac >= kWhiteArea;
        const float rise    = mean - m_ref;
        bool flash = false;
        if (m_inFlash) {
            // 이어짐: 평소보다 확실히 밝고 화면 절반 이상이 밝은 동안 (kHoldMax 를 넘기면 장면이다)
            flash = rise >= kHoldRise && whiteFrac >= kHoldArea && m_hold < kHoldMax;
        } else {
            flash = allWhite && rise >= kOnsetRise && step >= kStep;
        }

        if (!flash) {
            m_inFlash = false;
            m_hold = 0;
            if (m_ref < 0.0f) m_ref = mean;
            else              m_ref += (mean - m_ref) * (1.0f / 12.0f);   // 평소 밝기 (번쩍이는 동안은 고정)
            return 1.0f;
        }
        m_inFlash = true;
        ++m_hold;
        return std::clamp(m_ref / std::max(mean, 0.001f), kMinGain, 1.0f);
    }

    // src 를 gain 배 어둡게 해 dst 로 복사한다 (같은 pitch/포맷). 화면에 올리는 복사본 전용.
    static void applyGain(const uint8_t* src, uint8_t* dst, int w, int h, size_t pitch, bool xrgb, float gain) {
        const int k = std::clamp(int(gain * 256.0f), 0, 256);
        for (int y = 0; y < h; ++y) {
            const uint8_t* s = src + static_cast<size_t>(y) * pitch;
            uint8_t* d = dst + static_cast<size_t>(y) * pitch;
            if (xrgb) {
                for (int x = 0; x < w; ++x) {
                    d[0] = uint8_t((s[0] * k) >> 8);
                    d[1] = uint8_t((s[1] * k) >> 8);
                    d[2] = uint8_t((s[2] * k) >> 8);
                    d[3] = s[3];
                    s += 4; d += 4;
                }
            } else {
                const uint16_t* sp = reinterpret_cast<const uint16_t*>(s);
                uint16_t* dp = reinterpret_cast<uint16_t*>(d);
                for (int x = 0; x < w; ++x) {
                    const uint16_t p = sp[x];
                    const int r = (((p >> 11) & 0x1F) * k) >> 8;
                    const int g = (((p >> 5) & 0x3F) * k) >> 8;
                    const int b = ((p & 0x1F) * k) >> 8;
                    dp[x] = uint16_t((r << 11) | (g << 5) | b);
                }
            }
        }
    }

private:
    bool  m_on = false;
    int   m_w = 0, m_h = 0;
    bool  m_havePrev = false;
    float m_prevMean = 0.0f;
    float m_ref = -1.0f;
    bool  m_inFlash = false;
    int   m_hold = 0;
};
