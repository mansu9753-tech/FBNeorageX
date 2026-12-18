#!/usr/bin/env python3
# make_avatars.py — 아바타 부품 그림을 코드로 그린다 (모든 부품이 같은 몸 위에 맞도록 같은 좌표를 쓴다).
#
#   python tools/make_avatars.py            → assets/avatars/ 전체 다시 생성 (catalog.json 포함)
#   python tools/make_avatars.py --preview  → tools/avatar_preview.png 만 만든다
#
# 부품을 늘리려면 아래 HAIRS / HATS / TOPS / BOTTOMS 목록에 한 줄을 더하고 그리는 함수를 하나 추가하면 된다.
# 칸 순서(그리는 순서): body → bottom → top → face → hair → hat.  캔버스 256x320, 투명 배경.
import json, math, os, sys
from PIL import Image, ImageDraw, ImageChops, ImageFilter

W, H, S = 256, 320, 3                 # S 배 크게 그린 뒤 줄여서 선을 부드럽게 한다
CX = 128
OUT = (74, 46, 38, 255)               # 윤곽선
SKIN = (246, 208, 176, 255)
SKIN_SH = (228, 180, 146, 255)
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'avatars')

# ── 바탕 도구 ────────────────────────────────────────────────
def canvas():
    return Image.new('RGBA', (W * S, H * S), (0, 0, 0, 0))

def blank():
    return Image.new('L', (W * S, H * S), 0)

def sp(pts):
    return [(x * S, y * S) for x, y in pts]

def chaikin(pts, n=2, closed=True):
    for _ in range(n):
        out = []
        m = len(pts)
        for i in range(m if closed else m - 1):
            a, b = pts[i], pts[(i + 1) % m]
            out.append((a[0] * .75 + b[0] * .25, a[1] * .75 + b[1] * .25))
            out.append((a[0] * .25 + b[0] * .75, a[1] * .25 + b[1] * .75))
        pts = out
    return pts

def poly(pts, smooth=0):
    if smooth: pts = chaikin(pts, smooth)
    m = blank(); ImageDraw.Draw(m).polygon(sp(pts), fill=255); return m

def ell(cx, cy, rx, ry):
    m = blank(); ImageDraw.Draw(m).ellipse([(cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S], fill=255); return m

def rect(x0, y0, x1, y1):
    m = blank(); ImageDraw.Draw(m).rectangle([x0 * S, y0 * S, x1 * S, y1 * S], fill=255); return m

def line(pts, w, color=255, m=None):
    m = m or blank()
    d = ImageDraw.Draw(m)
    d.line(sp(pts), fill=color, width=max(1, int(w * S)), joint='curve')
    r = w * S / 2
    for x, y in sp(pts):
        d.ellipse([x - r, y - r, x + r, y + r], fill=color)
    return m

def U(*ms):
    r = ms[0]
    for m in ms[1:]: r = ImageChops.lighter(r, m)
    return r

def I(a, b): return ImageChops.darker(a, b)
def sub(a, b): return ImageChops.subtract(a, b)

def grow(m, px):                      # px 만큼 부풀린다
    k = int(px * S) * 2 + 1
    return m.filter(ImageFilter.MaxFilter(k)) if k > 1 else m

def mirror(m):
    return m.transpose(Image.FLIP_LEFT_RIGHT)

def sym(pts):                         # 오른쪽 절반 (dx, y) → 좌우 대칭 닫힌 다각형
    r = [(CX + dx, y) for dx, y in pts]
    l = [(CX - dx, y) for dx, y in reversed(pts)]
    return r + l

def ink(img, mask, fill, outline=OUT, ow=1.6):
    """mask 모양을 윤곽선과 함께 img 에 칠한다."""
    if ow > 0:
        img.paste(Image.new('RGBA', img.size, outline), mask=grow(mask, ow))
    img.paste(Image.new('RGBA', img.size, fill), mask=mask)

def shade(img, mask, color, alpha=255):
    """mask 안쪽에만 무늬를 얹는다 (이미 칠한 곳 위)."""
    if alpha != 255:
        mask = mask.point(lambda v: v * alpha // 255)
    img.paste(Image.new('RGBA', img.size, color), mask=mask)

# ── 비율 보정 ────────────────────────────────────────────────
# 부품은 모두 같은 "원본 좌표"로 그린 뒤, 마지막에 세로로 늘리고 줄여 비율을 맞춘다 (모든 부품에 같은 변환이라 겹쳐도 어긋나지 않는다).
#   머리 구간은 비율을 그대로 둔 채 조금만 줄이고(눈·입이 찌그러지지 않게 가로도 같이),
#   몸통은 짧게, 다리는 길게 → 머리만 큰 SD 체형에 몸통·다리는 평균 비율.
ZONES = [  # (원본 y 시작, 끝, 세로 배율)
    (0, 156, 0.93),
    (156, 246, 0.78),
    (246, 330, 1.45),
]

def y_fwd(y):
    out = 0.0
    for a, b, k in ZONES:
        if y <= a: break
        out += (min(y, b) - a) * k
    return out

def y_inv(v):
    acc = 0.0
    for a, b, k in ZONES:
        seg = (b - a) * k
        if v <= acc + seg: return a + (v - acc) / k
        acc += seg
    return ZONES[-1][1] + (v - acc) / ZONES[-1][2]

def x_scale(y):                       # 원본 y 에서의 가로 배율
    pts = [(0, 0.93), (156, 0.93), (166, 1.0), (232, 1.0), (266, 0.86), (400, 0.86)]
    for (y0, k0), (y1, k1) in zip(pts, pts[1:]):
        if y <= y1: return k0 + (k1 - k0) * max(0.0, (y - y0) / (y1 - y0))
    return pts[-1][1]

def warp(img):
    strip = 2                          # 최종 그림 기준 2 픽셀씩 끊어서 변환
    mesh = []
    for oy in range(0, H, strip):
        y0, y1 = y_inv(oy), y_inv(oy + strip)
        k0, k1 = x_scale(y0), x_scale(y1)
        xl0, xr0 = CX - CX / k0, CX + (W - CX) / k0
        xl1, xr1 = CX - CX / k1, CX + (W - CX) / k1
        mesh.append(((0, oy * S, W * S, (oy + strip) * S),
                     (xl0 * S, y0 * S, xl1 * S, y1 * S, xr1 * S, y1 * S, xr0 * S, y0 * S)))
    return img.transform(img.size, Image.MESH, mesh, Image.BICUBIC)

def done(img):
    return warp(img).resize((W, H), Image.LANCZOS)

# ── 몸 모양 (성별마다 다르다) ────────────────────────────────
def torso(g):
    if g == 'm':
        half = [(0, 156), (20, 158), (46, 166), (52, 177), (51, 192), (47, 210), (44, 227), (45, 246)]
    else:   # 어깨는 좁고, 가슴이 나오고, 허리가 들어가고, 골반이 넓다
        half = [(0, 156), (18, 158), (36, 165), (41, 174), (43, 184), (48, 194), (45, 204), (35, 211),
                (27, 217), (28, 226), (37, 236), (47, 247), (46, 252)]
    return poly(sym(half), smooth=1)

def waist_y(g): return 227 if g == 'm' else 216
def crotch_y(g): return 246 if g == 'm' else 250

def arm(g, side):
    sx, hx = (51, 63) if g == 'm' else (42, 52)
    w1, w2 = (21, 16) if g == 'm' else (15, 11)
    hy = 240 if g == 'm' else 234
    s = 1 if side > 0 else -1
    m = line([(CX + s * sx, 174), (CX + s * hx, hy - 8)], w1)
    m = U(m, line([(CX + s * (sx + hx) / 2, 200), (CX + s * hx, hy - 8)], (w1 + w2) / 2))
    return m, (CX + s * hx, hy)

def arms(g):
    ml, hl = arm(g, -1); mr, hr = arm(g, 1)
    return U(ml, mr)

def hands(g):
    _, hl = arm(g, -1); _, hr = arm(g, 1)
    r = 9 if g == 'm' else 7
    return U(ell(*hl, r, r + 1), ell(*hr, r, r + 1))

def legs(g):
    if g == 'm':
        r = [(5, 240), (41, 240), (37, 272), (33, 304), (10, 304), (9, 272)]
    else:
        r = [(3, 246), (48, 246), (42, 274), (33, 304), (11, 304), (10, 274)]
    right = poly([(CX + x, y) for x, y in r], smooth=1)
    return U(right, mirror(right))

def feet():
    return U(ell(CX - 21, 309, 17, 7.5), ell(CX + 21, 309, 17, 7.5))

def head():
    return U(ell(CX, 92, 46, 52), ell(CX - 46, 98, 7, 10), ell(CX + 46, 98, 7, 10))

def neck(g):
    w = 14 if g == 'm' else 11
    return rect(CX - w, 138, CX + w, 164)

def ymask(y0, y1): return rect(0, y0, W, y1)

# ── 몸 ──────────────────────────────────────────────────────
def draw_body(g):
    im = canvas()
    for m in (feet(), legs(g)):
        ink(im, m, SKIN)
    ink(im, arms(g), SKIN)
    ink(im, hands(g), SKIN)
    ink(im, torso(g), SKIN)
    ink(im, neck(g), SKIN, ow=1.4)
    # 속옷 (옷을 안 입어도 민망하지 않게)
    cy = crotch_y(g)
    pants = U(I(torso(g), ymask(cy - 14, cy + 2)), I(legs(g), ymask(cy - 14, cy + 14)))
    if g == 'm':
        ink(im, pants, (140, 150, 168, 255))
    else:
        ink(im, pants, (250, 232, 240, 255))
        bust = I(torso(g), ymask(184, 205))
        ink(im, bust, (250, 232, 240, 255))
        # 가슴 윤곽
        for s in (-1, 1):
            shade(im, I(ell(CX + s * 17, 199, 15, 9), torso(g)), SKIN_SH, 70)
    # 그늘 한 줄 (목 아래)
    shade(im, I(ell(CX, 156, 22, 9), torso(g)), SKIN_SH, 110)
    # 머리
    ink(im, head(), SKIN)
    shade(im, I(ell(CX, 142, 40, 10), head()), SKIN_SH, 90)         # 턱 아래 그늘
    for s in (-1, 1):
        shade(im, ell(CX + s * 46, 98, 3.2, 5.5), SKIN_SH)            # 귓속
    return done(im)

# ── 얼굴 ─────────────────────────────────────────────────────
def draw_face(g):
    im = canvas()
    for s in (-1, 1):
        ex = CX + s * 19
        if g == 'f':
            ink(im, ell(ex, 98, 10, 13), (255, 255, 255, 255), ow=1.2)
            ink(im, ell(ex, 100, 7.5, 10.5), (88, 58, 140, 255), ow=0)
            shade(im, ell(ex, 101, 4, 6.5), (24, 18, 40, 255))
            shade(im, ell(ex - 2.5, 95, 2.6, 2.8), (255, 255, 255, 255))
            shade(im, ell(ex + 2.5, 105, 1.4, 1.4), (255, 255, 255, 255))
            line([(ex - s * 10, 91), (ex - s * 3, 85), (ex + s * 8, 86)], 2.2, color=255, m=None)
            lash = blank(); line([(ex - s * 11, 93), (ex - s * 4, 85.5), (ex + s * 8, 86.5)], 2.6, m=lash)
            shade(im, lash, OUT)
            shade(im, line([(ex + s * 8, 86.5), (ex + s * 13, 83)], 2.0), OUT)
            br = line([(ex - s * 9, 77), (ex, 74), (ex + s * 9, 76)], 1.8)
            shade(im, br, (110, 70, 50, 255))
            shade(im, ell(ex + s * 3, 117, 8, 4.5), (255, 150, 150, 255), 120)   # 볼터치
        else:
            ink(im, ell(ex, 99, 8.5, 9), (255, 255, 255, 255), ow=1.2)
            shade(im, ell(ex, 100, 5.4, 6.4), (40, 30, 30, 255))
            shade(im, ell(ex - 1.8, 97.5, 1.9, 2.2), (255, 255, 255, 255))
            lid = line([(ex - s * 9, 92.5), (ex, 90), (ex + s * 9, 92.5)], 2.4)
            shade(im, lid, OUT)
            br = line([(ex - s * 11, 82), (ex + s * 1, 79.5), (ex + s * 11, 80.5)], 3.6)
            shade(im, br, (70, 46, 38, 255))
    # 코
    shade(im, line([(CX - 1, 106), (CX - 3, 114), (CX + 2, 115)], 1.6), (190, 130, 104, 255))
    # 입
    if g == 'f':
        shade(im, poly([(CX - 8, 125), (CX, 128.5), (CX + 8, 125), (CX, 131)], smooth=1), (214, 84, 98, 255))
    else:
        shade(im, line([(CX - 9, 126), (CX, 129), (CX + 9, 126)], 2.0), (150, 70, 62, 255))
        shade(im, line([(CX - 17, 130), (CX - 12, 136)], 1.2), SKIN_SH, 0)
    return done(im)

# ── 머리카락 (남녀 공용: 머리 모양이 같다) ──────────────────────
HAIRS = [
    ('none',   '없음 (대머리)',  'BALD'),
    ('hair01', '검은 단발',     'BLACK SHORT'),
    ('hair02', '금발 스파이크', 'BLOND SPIKY'),
    ('hair03', '갈색 긴 생머리', 'BROWN LONG'),
    ('hair04', '빨강 보브컷',   'RED BOB'),
    ('hair05', '분홍 양갈래',   'PINK TWINTAILS'),
]

def hair_base(fringe):
    """머리 윗부분을 덮는 모양. fringe: 앞머리 아래 끝 y 목록 (왼쪽→오른쪽)."""
    top = grow(ell(CX, 92, 46, 52), 4)
    n = len(fringe)
    pts = [(CX - 56, 60)]
    for i, y in enumerate(fringe):
        pts.append((CX - 52 + 104 * i / (n - 1), y))
    pts += [(CX + 56, 60), (CX + 56, 0), (CX - 56, 0)]
    return I(top, poly(pts))

def draw_hair(idx):
    im = canvas()
    if idx == 1:
        col = (44, 40, 52, 255); hi = (84, 80, 98, 255)
        base = hair_base([100, 84, 88, 80, 86, 80, 88, 84, 100])
        ink(im, base, col)
        shade(im, I(base, U(ell(CX - 16, 62, 22, 8), ell(CX + 14, 58, 14, 5))), hi, 130)
    elif idx == 2:
        col = (252, 206, 72, 255); hi = (255, 236, 150, 255)
        base = hair_base([98, 80, 86, 76, 84, 76, 86, 80, 98])
        spikes = poly([(CX - 54, 70), (CX - 66, 38), (CX - 36, 52), (CX - 34, 14), (CX - 14, 42), (CX, 6), (CX + 14, 42),
                       (CX + 34, 14), (CX + 36, 52), (CX + 66, 38), (CX + 54, 70), (CX, 80)])
        full = U(base, I(spikes, ymask(0, 76)))
        ink(im, full, col)
        shade(im, I(full, U(ell(CX - 18, 50, 16, 6), ell(CX + 22, 56, 10, 4))), hi, 140)
    elif idx == 3:
        col = (122, 78, 48, 255); hi = (166, 116, 78, 255)
        base = hair_base([112, 84, 82, 74, 88, 74, 82, 84, 112])
        side = U(rect(CX - 58, 70, CX - 40, 196), rect(CX + 40, 70, CX + 58, 196))
        side = U(I(side, poly([(CX - 60, 60), (CX - 38, 90), (CX - 40, 196), (CX - 52, 206), (CX - 62, 196)] )),
                 I(side, poly([(CX + 60, 60), (CX + 38, 90), (CX + 40, 196), (CX + 52, 206), (CX + 62, 196)])))
        full = U(base, I(grow(side, 1), ymask(60, 210)))
        ink(im, full, col)
        shade(im, I(full, U(ell(CX - 14, 52, 20, 6), line([(CX - 52, 120), (CX - 50, 180)], 3), line([(CX + 52, 120), (CX + 50, 180)], 3))), hi, 130)
    elif idx == 4:
        col = (212, 58, 58, 255); hi = (244, 112, 100, 255)
        base = hair_base([108, 82, 86, 74, 86, 74, 86, 82, 108])
        ring = sub(grow(ell(CX, 94, 46, 52), 9), ell(CX, 104, 41, 47))
        bob = I(ring, ymask(66, 142))
        full = U(base, bob)
        ink(im, full, col)
        shade(im, I(full, U(ell(CX - 14, 52, 20, 6), line([(CX - 54, 104), (CX - 54, 130)], 3), line([(CX + 54, 104), (CX + 54, 130)], 3))), hi, 130)
    elif idx == 5:
        col = (244, 148, 190, 255); hi = (255, 196, 224, 255)
        base = hair_base([104, 82, 86, 74, 86, 74, 86, 82, 104])
        tails = U(poly([(CX - 54, 70), (CX - 76, 100), (CX - 82, 168), (CX - 66, 176), (CX - 58, 120)], smooth=1),
                  poly([(CX + 54, 70), (CX + 76, 100), (CX + 82, 168), (CX + 66, 176), (CX + 58, 120)], smooth=1))
        full = U(base, tails)
        ink(im, full, col)
        shade(im, I(full, U(ell(CX - 14, 52, 20, 6), line([(CX - 72, 118), (CX - 74, 158)], 3), line([(CX + 72, 118), (CX + 74, 158)], 3))), hi, 130)
        for s in (-1, 1):
            ink(im, ell(CX + s * 58, 86, 7, 7), (230, 60, 110, 255), ow=1.2)
    return done(im)

# ── 모자 (머리카락 위에 쓴다) ─────────────────────────────────
HATS = [
    ('none',  '없음',        'NONE'),
    ('hat01', '빨간 야구모자', 'RED CAP'),
    ('hat02', '파란 비니',    'BLUE BEANIE'),
    ('hat03', '버킷햇',      'BUCKET HAT'),
    ('hat04', '밀짚모자',    'STRAW HAT'),
    ('hat05', '황금 왕관',    'GOLD CROWN'),
]

def dome(top_y, rx, bottom_y):
    return I(grow(ell(CX, 90, rx, 52 + (90 - 52 - top_y)), 0), ymask(0, bottom_y))

def draw_hat(idx):
    im = canvas()
    if idx == 1:
        col = (222, 52, 56, 255); dk = (170, 34, 40, 255)
        d = I(ell(CX, 84, 52, 52), ymask(0, 78))
        ink(im, d, col)
        shade(im, I(d, ell(CX - 18, 50, 22, 9)), (248, 110, 110, 255), 140)
        ink(im, ell(CX, 79, 53, 6), dk, ow=1.4)
        brim = poly([(CX - 38, 79), (CX + 38, 79), (CX + 56, 90), (CX + 30, 96), (CX - 30, 96), (CX - 56, 90)], smooth=1)
        ink(im, brim, dk)
        ink(im, ell(CX, 62, 5, 5), (255, 255, 255, 255), ow=1.0)
        shade(im, ell(CX, 36, 3.6, 3.6), (255, 255, 255, 255), 0)
    elif idx == 2:
        col = (58, 118, 220, 255)
        d = I(ell(CX, 86, 51, 58), ymask(0, 76))
        ink(im, d, col)
        shade(im, I(d, ell(CX - 18, 44, 20, 8)), (128, 176, 250, 255), 130)
        band = rect(CX - 56, 66, CX + 56, 80)
        band = I(band, grow(ell(CX, 86, 50, 56), 4))
        ink(im, band, (36, 86, 180, 255))
        for i in range(-5, 6):
            shade(im, rect(CX + i * 9 - 1, 67, CX + i * 9 + 1, 79), (22, 60, 140, 255), 160)
        ink(im, ell(CX, 24, 11, 11), (240, 240, 250, 255))
        for k in range(8):
            a = k * math.pi / 4
            shade(im, ell(CX + 5 * math.cos(a), 24 + 5 * math.sin(a), 2.6, 2.6), (200, 200, 220, 255))
    elif idx == 3:
        col = (126, 168, 104, 255); dk = (96, 136, 78, 255)
        d = I(ell(CX, 78, 40, 40), ymask(0, 76))
        ink(im, d, col)
        shade(im, I(d, ell(CX - 14, 52, 14, 6)), (176, 214, 150, 255), 130)
        ink(im, poly([(CX - 40, 74), (CX + 40, 74), (CX + 72, 90), (CX + 40, 98), (CX - 40, 98), (CX - 72, 90)], smooth=2), dk)
        shade(im, rect(CX - 40, 70, CX + 40, 78), (70, 100, 56, 255), 120)
    elif idx == 4:
        col = (244, 214, 120, 255); dk = (226, 184, 80, 255)
        d = I(ell(CX, 80, 40, 42), ymask(0, 76))
        ink(im, d, col)
        for i in range(-3, 4):
            shade(im, line([(CX + i * 11, 44), (CX + i * 11, 74)], 1.2), dk, 150)
        ink(im, ell(CX, 78, 76, 15), dk)
        shade(im, I(ell(CX, 77, 70, 11), ymask(70, 90)), col)
        shade(im, rect(CX - 40, 64, CX + 40, 74), (220, 70, 70, 255))
        shade(im, I(ell(CX, 78, 76, 15), ymask(0, 0)), col)
    elif idx == 5:
        col = (255, 208, 56, 255)
        pts = [(CX - 40, 70), (CX - 44, 30), (CX - 22, 48), (CX, 20), (CX + 22, 48), (CX + 44, 30), (CX + 40, 70)]
        c = poly(pts)
        ink(im, c, col)
        shade(im, rect(CX - 40, 62, CX + 40, 70), (230, 160, 20, 255))
        shade(im, I(c, ell(CX - 22, 46, 10, 6)), (255, 238, 150, 255), 160)
        for x, y, cc in ((CX - 44, 30, (230, 60, 80, 255)), (CX, 20, (60, 130, 240, 255)), (CX + 44, 30, (230, 60, 80, 255))):
            ink(im, ell(x, y, 4.2, 4.2), cc, ow=1.0)
        ink(im, ell(CX, 56, 4.2, 4.2), (80, 200, 120, 255), ow=1.0)
    return done(im)

# ── 상의 ─────────────────────────────────────────────────────
def top_region(g, slv, hem, armhole=False):
    t = I(torso(g), ymask(0, hem))
    if slv:
        a = I(arms(g), ymask(0, slv))
        if slv >= 230:
            pass
        t = U(t, a)
    if armhole:
        for s in (-1, 1):
            t = sub(t, ell(CX + s * (50 if g == 'm' else 41), 186, 15, 26))
        t = sub(t, ell(CX, 154, 20, 12))
    else:
        t = sub(t, ell(CX, 156, 15 if g == 'm' else 13, 11))
    return grow(t, 1.2)

TOPS = {
    'm': [('m_top01', '흰 티셔츠', 'WHITE TEE'), ('m_top02', '파란 후드', 'BLUE HOODIE'), ('m_top03', '검은 가죽재킷', 'BLACK JACKET'),
          ('m_top04', '빨간 민소매', 'RED TANK'), ('m_top05', '정장 셔츠', 'DRESS SHIRT')],
    'f': [('f_top01', '흰 티셔츠', 'WHITE TEE'), ('f_top02', '분홍 후드', 'PINK HOODIE'), ('f_top03', '검은 가죽재킷', 'BLACK JACKET'),
          ('f_top04', '노란 크롭탑', 'YELLOW CROP TOP'), ('f_top05', '리본 블라우스', 'RIBBON BLOUSE')],
}

def draw_top(g, k):
    im = canvas()
    cx = CX
    if k == 1:
        reg = top_region(g, 202, 238 if g == 'm' else 232)
        ink(im, reg, (252, 252, 252, 255))
        shade(im, I(reg, U(rect(0, 226, W, 236), rect(0, 0, 0, 0))), (222, 224, 232, 255), 160)
        shade(im, line([(cx - 14, 158), (cx, 168), (cx + 14, 158)], 2.2), (200, 204, 214, 255))
    elif k == 2:
        col = (66, 128, 224, 255) if g == 'm' else (244, 142, 182, 255)
        dk = (44, 92, 180, 255) if g == 'm' else (214, 100, 144, 255)
        hem = 244 if g == 'm' else 236
        reg = top_region(g, 230, hem)
        ink(im, U(ell(cx, 156, 24, 13), I(reg, ymask(0, 0))), dk)
        ink(im, reg, col)
        ink(im, I(ell(cx, 158, 24, 14), ymask(0, 168)), dk, ow=1.2)
        shade(im, sub(ell(cx, 158, 12, 9), ymask(0, 156)), SKIN)
        shade(im, rect(cx - 36, hem - 14, cx + 36, hem), dk, 255) if False else None
        ink(im, poly([(cx - 30, 210 if g == 'm' else 204), (cx + 30, 210 if g == 'm' else 204), (cx + 34, hem - 4), (cx - 34, hem - 4)], smooth=1), dk, ow=0.8)
        shade(im, line([(cx - 8, 170), (cx - 10, 192)], 1.8), (240, 240, 250, 255))
        shade(im, line([(cx + 8, 170), (cx + 10, 192)], 1.8), (240, 240, 250, 255))
        shade(im, rect(cx - 56, 216, cx - 40, 228), dk, 0)
    elif k == 3:
        col = (44, 44, 52, 255); hi = (96, 96, 112, 255)
        hem = 244 if g == 'm' else 238
        reg = top_region(g, 232, hem)
        ink(im, reg, col)
        shade(im, line([(cx, 160), (cx, hem)], 2.2), (190, 190, 200, 255))
        ink(im, poly([(cx - 4, 158), (cx - 26, 160), (cx - 12, 186)]), (70, 70, 84, 255), ow=1.0)
        ink(im, poly([(cx + 4, 158), (cx + 26, 160), (cx + 12, 186)]), (70, 70, 84, 255), ow=1.0)
        shade(im, I(reg, ell(cx - 24, 176, 14, 24)), hi, 110)
        shade(im, rect(cx - 52, hem - 6, cx + 52, hem), (30, 30, 36, 255), 160)
    elif k == 4:
        if g == 'm':
            reg = top_region(g, 0, 242, armhole=True)
            ink(im, reg, (222, 58, 58, 255))
            shade(im, I(reg, rect(0, 222, W, 244)), (186, 36, 40, 255), 150)
            shade(im, I(reg, ell(cx - 12, 190, 7, 16)), (248, 128, 120, 255), 120)
        else:
            reg = top_region(g, 190, 208)
            ink(im, reg, (255, 214, 64, 255))
            shade(im, I(reg, rect(0, 198, W, 208)), (236, 170, 30, 255), 160)
    elif k == 5:
        reg = top_region(g, 232, 242 if g == 'm' else 234)
        ink(im, reg, (248, 248, 252, 255))
        shade(im, I(reg, rect(0, 232, W, 244)), (210, 214, 226, 255), 150)
        shade(im, line([(cx, 168), (cx, 240)], 1.4), (206, 210, 224, 255))
        ink(im, poly([(cx - 3, 158), (cx - 22, 160), (cx - 9, 175)]), (255, 255, 255, 255), ow=1.0)
        ink(im, poly([(cx + 3, 158), (cx + 22, 160), (cx + 9, 175)]), (255, 255, 255, 255), ow=1.0)
        if g == 'm':
            ink(im, poly([(cx - 5, 170), (cx + 5, 170), (cx + 4, 178), (cx + 8, 224), (cx, 232), (cx - 8, 224), (cx - 4, 178)]), (200, 40, 56, 255), ow=1.0)
        else:
            ink(im, poly([(cx, 170), (cx - 18, 160), (cx - 18, 178)]), (214, 60, 100, 255), ow=1.0)
            ink(im, poly([(cx, 170), (cx + 18, 160), (cx + 18, 178)]), (214, 60, 100, 255), ow=1.0)
            ink(im, ell(cx, 170, 5, 5), (170, 36, 76, 255), ow=1.0)
    return done(im)

# ── 하의 ─────────────────────────────────────────────────────
BOTTOMS = {
    'm': [('m_bottom01', '반바지', 'SHORTS'), ('m_bottom02', '청바지', 'JEANS'), ('m_bottom03', '카고 바지', 'CARGO PANTS'),
          ('m_bottom04', '회색 츄리닝', 'SWEATPANTS'), ('m_bottom05', '정장 바지', 'SUIT PANTS')],
    'f': [('f_bottom01', '반바지', 'SHORTS'), ('f_bottom02', '청바지', 'JEANS'), ('f_bottom03', '미니스커트', 'MINI SKIRT'),
          ('f_bottom04', '롱스커트', 'LONG SKIRT'), ('f_bottom05', '검은 레깅스', 'LEGGINGS')],
}

def bottom_region(g, hem):
    wy = waist_y(g) - (0 if g == 'm' else 2)
    t = I(torso(g), ymask(wy, 400))
    l = I(legs(g), ymask(0, hem))
    return grow(I(U(t, l), ymask(0, hem)), 1.2), wy

def draw_bottom(g, k):
    im = canvas()
    cx = CX
    if k == 1:
        col = (86, 170, 120, 255) if g == 'f' else (236, 156, 60, 255)
        reg, wy = bottom_region(g, 278)
        ink(im, reg, col)
        shade(im, I(reg, rect(0, wy, W, wy + 8)), (60, 130, 90, 255) if g == 'f' else (200, 120, 40, 255), 170)
        shade(im, line([(cx, 252), (cx, 278)], 1.6), (0, 0, 0, 255), 60)
    elif k == 2:
        col = (70, 108, 176, 255); dk = (46, 78, 138, 255)
        reg, wy = bottom_region(g, 302)
        ink(im, reg, col)
        shade(im, I(reg, rect(0, wy, W, wy + 9)), dk, 190)
        shade(im, line([(cx, wy + 9), (cx, 262)], 1.6), dk)
        for s in (-1, 1):
            shade(im, line([(cx + s * 28, wy + 12), (cx + s * 22, wy + 24), (cx + s * 12, wy + 18)], 1.4), (240, 210, 130, 255))
            shade(im, line([(cx + s * 24, 262), (cx + s * 22, 300)], 1.2), dk, 130)
        ink(im, rect(cx - 5, wy, cx + 5, wy + 9), (240, 210, 130, 255), ow=0.8)
    elif k == 3:
        if g == 'm':
            col = (160, 144, 92, 255); dk = (122, 108, 66, 255)
            reg, wy = bottom_region(g, 302)
            ink(im, reg, col)
            shade(im, I(reg, rect(0, wy, W, wy + 9)), dk, 190)
            for s in (-1, 1):
                ink(im, rect(cx + s * 28 - 9, 262, cx + s * 28 + 9, 282), dk, ow=0.8)
                shade(im, rect(cx + s * 28 - 9, 262, cx + s * 28 + 9, 267), col, 255)
            shade(im, I(reg, rect(0, 296, W, 302)), dk, 190)
        else:
            col = (238, 106, 140, 255); dk = (200, 70, 108, 255)
            wy = 216
            sk = poly([(cx - 29, wy), (cx + 29, wy), (cx + 58, 276), (cx + 44, 282), (cx + 30, 276), (cx + 14, 284), (cx, 276),
                       (cx - 14, 284), (cx - 30, 276), (cx - 44, 282), (cx - 58, 276)], smooth=1)
            ink(im, sk, col)
            shade(im, I(sk, rect(0, wy, W, wy + 8)), dk, 200)
            shade(im, I(sk, ell(cx - 20, 250, 7, 24)), (255, 156, 180, 255), 130)
    elif k == 4:
        if g == 'm':
            col = (150, 154, 164, 255); dk = (92, 96, 108, 255)
            reg, wy = bottom_region(g, 302)
            ink(im, reg, col)
            shade(im, I(reg, rect(0, wy, W, wy + 9)), dk, 200)
            for s in (-1, 1):
                shade(im, line([(cx + s * 38, 252), (cx + s * 32, 296)], 2.4), (250, 250, 250, 255))
            shade(im, I(reg, rect(0, 292, W, 302)), dk, 160)
        else:
            col = (118, 90, 178, 255); dk = (84, 60, 140, 255)
            wy = 216
            sk = poly([(cx - 29, wy), (cx + 29, wy), (cx + 66, 298), (cx + 40, 304), (cx, 298), (cx - 40, 304), (cx - 66, 298)], smooth=1)
            ink(im, sk, col)
            shade(im, I(sk, rect(0, wy, W, wy + 8)), dk, 200)
            for x in (-30, -12, 8, 28):
                shade(im, line([(cx + x * .6, 232), (cx + x * 1.4, 296)], 1.4), dk, 150)
    elif k == 5:
        if g == 'm':
            col = (52, 54, 70, 255); dk = (32, 34, 48, 255)
            reg, wy = bottom_region(g, 304)
            ink(im, reg, col)
            shade(im, I(reg, rect(0, wy, W, wy + 9)), dk, 220)
            ink(im, rect(cx - 5, wy, cx + 5, wy + 9), (210, 190, 120, 255), ow=0.8)
            for s in (-1, 1):
                shade(im, line([(cx + s * 22, 258), (cx + s * 21, 302)], 1.4), (86, 88, 108, 255))
        else:
            col = (50, 46, 62, 255); hi = (104, 98, 124, 255)
            reg, wy = bottom_region(g, 304)
            ink(im, reg, col)
            shade(im, I(reg, rect(0, wy, W, wy + 8)), (28, 26, 38, 255), 200)
            for s in (-1, 1):
                shade(im, I(reg, ell(cx + s * 24, 268, 5, 26)), hi, 110)
    return done(im)

# ── 목록과 파일 쓰기 ─────────────────────────────────────────
LEVELS = [1, 1, 5, 10, 20]            # 목록 순서대로 몇 레벨부터 쓸 수 있는가 (catalog.json 에서 나중에 고쳐도 된다)

def build_all():
    items, out = [], {}
    def add(slot, id_, ko, en, level, gender, img):
        items.append({'slot': slot, 'id': id_, 'ko': ko, 'en': en, 'level': level, 'gender': gender})
        out[(slot, id_)] = img
    add('body', 'body_m', '남자', 'MALE', 1, 'm', draw_body('m'))
    add('body', 'body_f', '여자', 'FEMALE', 1, 'f', draw_body('f'))
    for g in 'mf':
        for i, (id_, ko, en) in enumerate(BOTTOMS[g]):
            add('bottom', id_, ko, en, LEVELS[i], g, draw_bottom(g, i + 1))
    for g in 'mf':
        for i, (id_, ko, en) in enumerate(TOPS[g]):
            add('top', id_, ko, en, LEVELS[i], g, draw_top(g, i + 1))
    add('face', 'm_face01', '남자 얼굴', 'MALE FACE', 1, 'm', draw_face('m'))
    add('face', 'f_face01', '여자 얼굴', 'FEMALE FACE', 1, 'f', draw_face('f'))
    for i, (id_, ko, en) in enumerate(HAIRS):
        add('hair', id_, ko, en, 1 if i == 0 else LEVELS[i - 1], '', Image.new('RGBA', (W, H), (0, 0, 0, 0)) if i == 0 else draw_hair(i))
    for i, (id_, ko, en) in enumerate(HATS):
        add('hat', id_, ko, en, 1 if i == 0 else LEVELS[i - 1], '', Image.new('RGBA', (W, H), (0, 0, 0, 0)) if i == 0 else draw_hat(i))
    return items, out

ORDER = ['body', 'bottom', 'top', 'face', 'hair', 'hat']

def preview(out, path):
    combos = [('m', 'm_top01', 'm_bottom01', 'hair01', 'none'), ('m', 'm_top02', 'm_bottom02', 'hair02', 'hat01'),
              ('m', 'm_top03', 'm_bottom03', 'hair03', 'hat02'), ('m', 'm_top04', 'm_bottom04', 'none', 'hat03'),
              ('m', 'm_top05', 'm_bottom05', 'hair04', 'hat05'),
              ('f', 'f_top01', 'f_bottom01', 'hair03', 'none'), ('f', 'f_top02', 'f_bottom02', 'hair05', 'hat02'),
              ('f', 'f_top03', 'f_bottom03', 'hair04', 'hat01'), ('f', 'f_top04', 'f_bottom04', 'none', 'hat04'),
              ('f', 'f_top05', 'f_bottom05', 'hair01', 'hat05')]
    sheet = Image.new('RGBA', (W * 5, H * 2 + H), (214, 226, 240, 255))
    for n, (g, t, b, h, ht) in enumerate(combos):
        ch = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        for slot, id_ in (('body', 'body_' + g), ('bottom', b), ('top', t), ('face', g + '_face01'), ('hair', h), ('hat', ht)):
            ch.alpha_composite(out[(slot, id_)])
        sheet.alpha_composite(ch, ((n % 5) * W, (n // 5) * H))
    nude = [out[('body', 'body_m')], out[('body', 'body_f')]]
    for i, im in enumerate(nude):
        c = Image.new('RGBA', (W, H), (0, 0, 0, 0)); c.alpha_composite(im); c.alpha_composite(out[('face', ('m' if i == 0 else 'f') + '_face01')])
        sheet.alpha_composite(c, (i * W, 2 * H))
    sheet.save(path)

def main():
    items, out = build_all()
    if '--preview' in sys.argv:
        preview(out, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'avatar_preview.png'))
        print('preview ok'); return
    for (slot, id_), im in out.items():
        d = os.path.join(ROOT, slot); os.makedirs(d, exist_ok=True)
        im.save(os.path.join(d, id_ + '.png'))
    with open(os.path.join(ROOT, 'catalog.json'), 'w', encoding='utf-8') as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    preview(out, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'avatar_preview.png'))
    print('items', len(items))

if __name__ == '__main__':
    main()
