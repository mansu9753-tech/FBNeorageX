"""AI(Gemini)가 만든 '기준 캐릭터 + 아이템 1개' 그림에서 아이템 레이어만 뽑아 아바타 PNG 로 만든다.
(Extract single-item layers from Gemini's 'base character + one item' images.)

입력  tools/ai_in/  base_m.png base_f.png  hair01..05  hat01(=test_cap) hat02..05
                    m_top01(=test_tee) m_top02..05  f_top01..05  m_bottom01..05  f_bottom01..05
출력  assets/avatars/<slot>/<id>.png  (256x320, 투명 배경)  +  catalog.json 갱신

사용: python tools/ai_extract.py [--out DIR] [--no-catalog]
"""
import os, sys, json, statistics
from PIL import Image, ImageChops, ImageFilter, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INP = os.path.join(ROOT, "tools", "ai_in")
W, H = 256, 320
THR = 28

# (slot, id, 파일, 기준(m/f), 한글, 영문, 레벨, 성별)
ITEMS = []
def add(slot, id_, f, base, ko, en, lv, g): ITEMS.append((slot, id_, f, base, ko, en, lv, g))

def load_names():
    p = os.path.join(ROOT, "tools", "ai_names.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}

def white_bg(im):
    im = im.convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    return Image.alpha_composite(bg, im).convert("RGB")

def skin_probe(im):
    """볼 부근 피부색 중앙값 (옷/모자에 가려지지 않는 자리)."""
    w, h = im.size
    px = im.load()
    vals = []
    for fx in (0.44, 0.45, 0.46, 0.54, 0.55, 0.56):
        for fy in (0.275, 0.285, 0.295):
            vals.append(px[int(fx * w), int(fy * h)])
    return tuple(int(statistics.median(v[i] for v in vals)) for i in range(3))

def shift_base(base, bskin, nskin):
    """기준 그림의 피부색을 새 그림의 피부색으로 옮긴다 (Gemini 가 피부색을 바꿔 그릴 때가 있다)."""
    d = tuple(nskin[i] - bskin[i] for i in range(3))
    if max(abs(x) for x in d) < 4:
        return base
    r, g, b = base.split()
    # 피부와 가까운 픽셀만
    dr = r.point(lambda v: 255 if abs(v - bskin[0]) < 26 else 0)
    dg = g.point(lambda v: 255 if abs(v - bskin[1]) < 26 else 0)
    db = b.point(lambda v: 255 if abs(v - bskin[2]) < 26 else 0)
    m = ImageChops.multiply(ImageChops.multiply(dr, dg), db)
    adj = Image.merge("RGB", [c.point(lambda v, k=k: max(0, min(255, v + d[k]))) for k, c in enumerate((r, g, b))])
    return Image.composite(adj, base, m)

def sil(im, box):
    g = im.convert("L").crop(box)
    return g.point(lambda v: 255 if v < 238 else 0)

def _tf(im, sc, dx, dy):
    w, h = im.size
    return im.transform(im.size, Image.AFFINE, (1 / sc, 0, w / 2 - (w / 2 + dx) / sc, 0, 1 / sc, h / 2 - (h / 2 + dy) / sc),
                        resample=Image.BILINEAR, fillcolor=(255, 255, 255))

def register(new, base, region):
    """new 를 base 에 겹치도록 (배율, 이동)을 찾는다. region 은 옷이 바뀌지 않는 영역(0~1 비율).
    Gemini 가 몇 픽셀씩 다르게 그리는 것을 바로잡는다. 검색은 1/4 크기에서, 적용은 원본 크기에서."""
    import numpy as np
    K = 4
    w, h = new.size
    sn_img = new.resize((w // K, h // K), Image.BILINEAR)
    sb_img = base.resize((w // K, h // K), Image.BILINEAR)
    sw, sh = sn_img.size
    box = (int(region[0] * sw), int(region[1] * sh), int(region[2] * sw), int(region[3] * sh))
    sb = np.asarray(sil(sb_img, box)) > 0
    def score(sc, dx, dy):
        sn = np.asarray(sil(_tf(sn_img, sc, dx, dy), box)) > 0
        return (sn & sb).sum() / max(1, (sn | sb).sum())
    best = (-1, 1.0, 0, 0)
    for sc in (0.92, 0.95, 0.98, 1.0, 1.02, 1.05, 1.08):
        for dy in range(-12, 13, 2):
            for dx in range(-12, 13, 2):
                v = score(sc, dx, dy)
                if v > best[0]: best = (v, sc, dx, dy)
    _, sc0, dx0, dy0 = best
    for sc in (sc0 - 0.01, sc0, sc0 + 0.01):
        for dy in (dy0 - 1, dy0, dy0 + 1):
            for dx in (dx0 - 1, dx0, dx0 + 1):
                v = score(sc, dx, dy)
                if v > best[0]: best = (v, sc, dx, dy)
    v, sc, dx, dy = best
    print("   정렬 iou=%.3f 배율=%.3f dx=%d dy=%d (원본 px)" % (v, sc, dx * K, dy * K))
    w, h = new.size
    return new.transform(new.size, Image.AFFINE, (1 / sc, 0, w / 2 - (w / 2 + dx * K) / sc, 0, 1 / sc, h / 2 - (h / 2 + dy * K) / sc),
                         resample=Image.BICUBIC, fillcolor=(255, 255, 255))

def extract(new_path, base_img, region=(0.1, 0.0, 0.9, 0.3), hole_fill=True, head_cut=0.0, open_px=0, largest=False, foot_cut=0.0):
    new = white_bg(Image.open(new_path))
    base = base_img.resize(new.size, Image.LANCZOS)
    new = register(new, base, region)
    base = shift_base(base, skin_probe(base), skin_probe(new))
    r, g, b = ImageChops.difference(new, base).split()
    d = ImageChops.lighter(ImageChops.lighter(r, g), b)
    m = d.point(lambda v: 255 if v > THR else 0).filter(ImageFilter.MedianFilter(5))
    m = m.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(7))
    if open_px:                           # 몸 윤곽이 몇 px 어긋나서 생긴 얇은 띠를 지운다 (옷은 두껍다)
        m = m.filter(ImageFilter.MinFilter(open_px)).filter(ImageFilter.MaxFilter(open_px))
    if largest:                           # 하의는 한 덩어리: 손·발 주변에 남은 윤곽 찌꺼기를 버린다
        import numpy as np
        from scipy import ndimage
        a = np.asarray(m) > 127
        lab, n = ndimage.label(a)
        if n > 1:
            sizes = ndimage.sum(a, lab, range(1, n + 1))
            m = Image.fromarray(((lab == (1 + int(np.argmax(sizes)))) * 255).astype("uint8"))
    if hole_fill:
        f = m.copy()
        ImageDraw.floodfill(f, (0, 0), 128)
        holes = f.point(lambda v: 255 if v == 0 else 0)
        holes = ImageChops.multiply(holes, d.point(lambda v: 255 if v > 10 else 0).filter(ImageFilter.MaxFilter(9)))  # 피부색 그대로인 구멍(몸통 안쪽)은 메우지 않는다
        m = ImageChops.lighter(m, holes)
    m = m.filter(ImageFilter.GaussianBlur(0.8))
    if foot_cut > 0:                      # 발은 몸의 것 (하의가 발 윤곽을 끌고 오지 않게)
        ImageDraw.Draw(m).rectangle((0, int(foot_cut * m.height), m.width, m.height), fill=0)
    if head_cut > 0:                      # 머리를 다르게 그린 그림: 얼굴 아래만 옷으로 인정
        ImageDraw.Draw(m).rectangle((0, 0, m.width, int(head_cut * m.height)), fill=0)
    layer = new.convert("RGBA")
    layer.putalpha(m)
    return layer

def body_layer(path):
    im = white_bg(Image.open(path))
    f = im.copy()
    for pt in ((0, 0), (im.width - 1, 0), (0, im.height - 1), (im.width - 1, im.height - 1)):
        ImageDraw.floodfill(f, pt, (255, 0, 255), thresh=22)
    px = f.load()
    a = Image.new("L", im.size, 255)
    ap = a.load()
    for y in range(im.height):
        for x in range(im.width):
            if px[x, y] == (255, 0, 255): ap[x, y] = 0
    a = a.filter(ImageFilter.GaussianBlur(0.8))
    out = im.convert("RGBA")
    out.putalpha(a)
    return out

def small(img):
    return img.resize((W, H), Image.LANCZOS)

def main():
    out_dir = os.path.join(ROOT, "assets", "avatars")
    if "--out" in sys.argv: out_dir = sys.argv[sys.argv.index("--out") + 1]
    names = load_names()
    base = {"m": white_bg(Image.open(os.path.join(INP, "base_m.png"))),
            "f": white_bg(Image.open(os.path.join(INP, "base_f.png")))}
    cat = []
    for g, bid, ko, en in (("m", "body_m", "남자", "MALE"), ("f", "body_f", "여자", "FEMALE")):
        os.makedirs(os.path.join(out_dir, "body"), exist_ok=True)
        small(body_layer(os.path.join(INP, "base_%s.png" % g))).save(os.path.join(out_dir, "body", bid + ".png"))
        cat.append(dict(slot="body", id=bid, ko=ko, en=en, level=1, gender=g))
    for slot, ko, en in (("hair", "없음", "NONE"), ("hat", "없음", "NONE")):   # 아무것도 안 쓰는 선택지 (맨 앞 = 기본값)
        os.makedirs(os.path.join(out_dir, slot), exist_ok=True)
        Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(os.path.join(out_dir, slot, "none.png"))
        cat.append(dict(slot=slot, id="none", ko=ko, en=en, level=1, gender=""))
    for slot, id_, fn, bg, ko, en, lv, gender in ITEMS:
        p = os.path.join(INP, fn)
        if not os.path.exists(p):
            print("없음:", fn); continue
        # 머리가 바뀌는 헤어/모자는 몸통~다리, 옷은 머리로 정렬한다
        if "--only" in sys.argv and not any(id_.startswith(x) for x in sys.argv[sys.argv.index("--only") + 1].split(",")):
            continue
        # 정렬 기준: 헤어/모자는 몸통~다리, 상의는 다리, 하의는 상체 (바뀌지 않는 부분)
        region = {"hair": (0.2, 0.55, 0.8, 0.98), "hat": (0.2, 0.55, 0.8, 0.98), "top": (0.3, 0.7, 0.7, 0.97),
                  "bottom": (0.2, 0.38, 0.8, 0.52)}[slot]
        # 남자 상/하의 일부는 Gemini 가 머리를 조금 다르게 다시 그렸다 → 머리 부분은 버린다
        head_cut = 0.345 if (gender == "m" and slot in ("top", "bottom") and id_ != "m_top01") else 0.0
        print(slot, id_)
        lay = extract(p, base[bg], region, head_cut=head_cut, open_px=(0 if slot in ("hair", "hat") else 17 if slot == "bottom" else 11), largest=(slot == "bottom"), foot_cut=(0.865 if (gender == "m" and slot == "bottom") else 0.0))
        os.makedirs(os.path.join(out_dir, slot), exist_ok=True)
        small(lay).save(os.path.join(out_dir, slot, id_ + ".png"))
        cat.append(dict(slot=slot, id=id_, ko=ko, en=en, level=lv, gender=gender))
        print("ok", slot, id_)
    if "--no-catalog" not in sys.argv:
        json.dump(cat, open(os.path.join(out_dir, "catalog.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

if __name__ == "__main__":
    names = load_names()
    LV = [1, 1, 1, 1, 1]   # 현재 있는 항목은 모두 처음부터 사용 가능. 이후 추가분부터 레벨 조건을 건다
    def nm(id_, n):
        v = names.get(id_, {})
        return v.get("ko", id_), v.get("en", id_)
    for i in range(1, 6):
        k, e = nm("hair%02d" % i, i); add("hair", "hair%02d" % i, "hair%02d.png" % i, "m", k, e, LV[i - 1], "")
    for i in range(1, 6):
        fn = "test_cap.png" if i == 1 else "hat%02d.png" % i
        k, e = nm("hat%02d" % i, i); add("hat", "hat%02d" % i, fn, "m", k, e, LV[i - 1], "")
    for g in ("m", "f"):
        for i in range(1, 6):
            fn = "test_tee.png" if (g == "m" and i == 1) else "%s_top%02d.png" % (g, i)
            k, e = nm("%s_top%02d" % (g, i), i); add("top", "%s_top%02d" % (g, i), fn, g, k, e, LV[i - 1], g)
            fn = "%s_bottom%02d.png" % (g, i)
            k, e = nm("%s_bottom%02d" % (g, i), i); add("bottom", "%s_bottom%02d" % (g, i), fn, g, k, e, LV[i - 1], g)
    main()
