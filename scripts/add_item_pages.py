# -*- coding: utf-8 -*-
"""우아트래시: 대형폐기물 품목별 페이지 — generate_pages.main() 끝에서 호출(매일 재생성).

/품목/index.html                  : 품목 전체 목록(구분별)
/품목/{품목}.html                 : 전국 지자체별 수수료 비교
/품목/{품목}/{시도}.html          : 시도 안 시군구별 비교 (3곳 이상)
/지역/{시도}/{시군구}/{품목}.html : 시군구별 품목 수수료 (지자체 10곳 이상 등록 품목)
지역(시군구) 페이지의 품목명에서 품목 페이지로 연결한다.
"""
import re
import shutil
import statistics
from collections import Counter, defaultdict
from urllib.parse import quote

import generate_pages as g

OUT = g.DOCS_DIR / "품목"
MIN_SG = 4       # 품목 페이지를 만드는 최소 지자체 수
MIN_SIDO_SG = 3  # 품목×시도 페이지 최소 시군구 수
LOCAL_MIN_SG = 10  # 시군구×품목 페이지를 만드는 품목의 최소 지자체 수
LOCAL = set()      # (시도, 시군구, 품목) — 시군구×품목 페이지가 있는 조합

CAT_NOTE = {
    "가전제품류": "냉장고·세탁기·TV·에어컨 같은 가전제품은 제조사·판매점의 폐가전 무상방문수거 서비스를 먼저 확인하세요. 무상수거 대상이면 수수료 없이 처리할 수 있습니다.",
    "가구류": "가구는 크기와 규격에 따라 수수료가 달라지고, 분해해서 배출하면 규격이 작아져 비용이 줄 수 있는 지자체도 있습니다. 신청 때 정확한 규격을 확인하세요.",
    "생활용품류": "생활용품은 품목·규격별로 스티커 금액이 정해져 있고, 종량제봉투에 들어가는 작은 물건은 대형폐기물 신청 없이 배출할 수 있습니다.",
    "기타": "목록에 없는 품목은 가장 비슷한 품목의 규격을 기준으로 정해지거나 지자체에 문의해야 하는 경우가 있습니다.",
}


def norm(s):
    return re.sub(r"\s+", "", s or "")


def fee_num(it):
    if it.get("유무료여부") == "무료":
        return 0
    try:
        return int(it.get("수수료") or 0)
    except (TypeError, ValueError):
        return 0


def won(n):
    return "무료" if n == 0 else f"{n:,}원"


def fee_range(items):
    v = sorted(fee_num(i) for i in items)
    return won(v[0]) if v[0] == v[-1] else f"{won(v[0])} ~ {won(v[-1])}"


def item_href(it, prefix):
    """prefix: docs 루트까지의 상대경로. 시군구×품목 페이지가 있으면 그쪽으로."""
    sido, sg, name = it["시도명"], it["시군구명"], norm(it["대형폐기물명"])
    if (sido, sg, name) in LOCAL:
        return f"{prefix}지역/{quote(sido)}/{quote(sg)}/{quote(name)}.html"
    return f"{prefix}지역/{quote(sido)}/{quote(sg)}.html"


def table(rows_html):
    return ('<div style="background:#fff;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.06);padding:20px;margin-bottom:16px;overflow-x:auto;">'
            '<table style="width:100%;border-collapse:collapse;font-size:.9rem;"><thead><tr style="border-bottom:2px solid var(--border);">'
            '<th style="text-align:left;padding:8px 4px;">지자체</th><th style="text-align:left;padding:8px 4px;">규격</th>'
            '<th style="text-align:right;padding:8px 4px;">수수료</th></tr></thead><tbody>' + rows_html + "</tbody></table></div>")


def chips(pairs):
    return ('<div style="display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 20px;">' + "".join(
        f'<a href="{u}" style="padding:6px 12px;border:1px solid var(--border);border-radius:999px;font-size:.85rem;text-decoration:none;">{t}</a>'
        for u, t in pairs) + "</div>")


def shell(title, desc, canonical, root, inner, keywords=""):
    body = f"""
<div style="max-width:1200px;margin:0 auto;padding:24px 20px 40px;display:flex;gap:24px;align-items:flex-start;">
  <div style="flex:1;min-width:0;">
  {inner}
  </div>
  {g.AD_SIDEBAR}
</div>
"""
    return g.page_shell(title, desc, canonical, root, body, keywords=keywords)


def rows_for(items, with_sido):
    out = []
    for it in sorted(items, key=lambda x: (x["시도명"], x["시군구명"], fee_num(x))):
        label = f'{g.SIDO_SHORT.get(it["시도명"], it["시도명"])} {it["시군구명"]}' if with_sido else it["시군구명"]
        link = f'<a href="{item_href(it, "../")}">{label}</a>'
        out.append(f'<tr><td style="padding:6px 4px;">{link}</td><td style="padding:6px 4px;">{it.get("대형폐기물규격") or "-"}</td>'
                   f'<td style="text-align:right;font-weight:700;color:var(--primary);padding:6px 4px;">{g.fee_display(it)}</td></tr>')
    return "".join(out)


def rows_for_sido(items):
    out = []
    for it in sorted(items, key=lambda x: (x["시군구명"], fee_num(x))):
        link = f'<a href="{item_href(it, "../../")}">{it["시군구명"]}</a>'
        out.append(f'<tr><td style="padding:6px 4px;">{link}</td><td style="padding:6px 4px;">{it.get("대형폐기물규격") or "-"}</td>'
                   f'<td style="text-align:right;font-weight:700;color:var(--primary);padding:6px 4px;">{g.fee_display(it)}</td></tr>')
    return "".join(out)


def summary(name, items, scope):
    sgs = {(i["시도명"], i["시군구명"]) for i in items}
    paid = [fee_num(i) for i in items if fee_num(i) > 0]
    free = sum(1 for i in items if fee_num(i) == 0)
    parts = [f"{scope} {name} 대형폐기물 수수료는 {len(sgs)}개 지자체, {len(items)}개 규격이 등록돼 있습니다."]
    if paid:
        parts.append(f"유료 규격의 수수료는 최저 {won(min(paid))}에서 최고 {won(max(paid))}까지이고, 중간값은 {won(int(statistics.median(paid)))}입니다.")
    if free:
        parts.append(f"무료로 등록된 규격은 {free}건입니다.")
    specs = Counter(i.get("대형폐기물규격") for i in items if i.get("대형폐기물규격"))
    if specs:
        parts.append("자주 쓰이는 규격은 " + ", ".join(k for k, _ in specs.most_common(3)) + " 등입니다.")
    return " ".join(parts)


def item_page(name, cat, items, sido_pages):
    scope = "전국"
    by_sido = defaultdict(list)
    for i in items:
        by_sido[i["시도명"]].append(i)
    cheapest = min(((fee_num(i), i["시도명"], i["시군구명"]) for i in items if fee_num(i) > 0), default=None)
    dearest = max(((fee_num(i), i["시도명"], i["시군구명"]) for i in items), default=None)
    text = summary(name, items, scope)
    if cheapest and dearest and cheapest != dearest:
        text += f" 최저가는 {cheapest[1]} {cheapest[2]}({won(cheapest[0])}), 최고가는 {dearest[1]} {dearest[2]}({won(dearest[0])})입니다."
    sections = []
    for sido in sorted(by_sido, key=lambda s: -len(by_sido[s])):
        lst = by_sido[sido]
        more = f' <a href="{quote(name)}/{quote(sido)}.html" style="font-size:.8rem;">전체 보기 →</a>' if sido in sido_pages else ""
        sections.append(f'<h2 style="font-size:1.05rem;margin:16px 0 8px;">{sido} {name} 수수료 ({len({i["시군구명"] for i in lst})}곳){more}</h2>'
                        + table(rows_for(lst[:60], False)))
    inner = f"""<nav style="font-size:.8rem;color:var(--text-muted);margin-bottom:16px;"><a href="../index.html">홈</a> &rsaquo; <a href="index.html">품목별</a> &rsaquo; <span>{name}</span></nav>
  <h1 style="font-size:1.5rem;margin-bottom:6px;">{name} 대형폐기물 수수료 · 지자체별 비교</h1>
  <p style="line-height:1.8;margin:12px 0 20px;">{text}</p>
  {g.AD_BANNER}
  <p style="font-size:.9rem;line-height:1.7;">{CAT_NOTE.get(cat, '')} 실제 금액은 지자체와 규격에 따라 달라지므로 신청 전 해당 지자체 안내를 확인하세요.</p>
  {''.join(sections)}"""
    title = f"{name} 대형폐기물 수수료 {g.TODAY[:4]} - 지자체별 스티커 가격 비교 | 우아트래시"
    desc = f"{name} 대형폐기물 배출 수수료를 전국 {len({(i['시도명'], i['시군구명']) for i in items})}개 지자체별로 비교하세요. {text}"[:155]
    return shell(title, desc, f"{g.BASE_URL}/품목/{quote(name)}.html", "../", inner,
                 f"{name} 폐기물 스티커 가격, {name} 버리는 법, {name} 대형폐기물 수수료, {name} 폐기 비용")


def sido_page(name, cat, sido, items):
    sgs = {i["시군구명"] for i in items}
    text = summary(name, items, sido)
    inner = f"""<nav style="font-size:.8rem;color:var(--text-muted);margin-bottom:16px;"><a href="../../index.html">홈</a> &rsaquo; <a href="../index.html">품목별</a> &rsaquo; <a href="../{quote(name)}.html">{name}</a> &rsaquo; <span>{sido}</span></nav>
  <h1 style="font-size:1.5rem;margin-bottom:6px;">{sido} {name} 대형폐기물 수수료</h1>
  <p style="line-height:1.8;margin:12px 0 20px;">{text}</p>
  {g.AD_BANNER}
  {table(rows_for_sido(items))}
  <p style="font-size:.9rem;line-height:1.7;">{CAT_NOTE.get(cat, '')}</p>
  <p style="margin-top:16px;"><a href="../{quote(name)}.html">전국 {name} 수수료 비교 →</a> · <a href="../../지역/{quote(sido)}.html">{sido} 전체 품목 보기 →</a></p>"""
    title = f"{sido} {name} 대형폐기물 수수료 {g.TODAY[:4]} - 시군구별 | 우아트래시"
    desc = f"{sido} {len(sgs)}개 시군구의 {name} 대형폐기물 스티커 가격 비교. {text}"[:155]
    return shell(title, desc, f"{g.BASE_URL}/품목/{quote(name)}/{quote(sido)}.html", "../../", inner,
                 f"{sido} {name} 폐기물, {sido} {name} 버리는 법, {sido} {name} 대형폐기물 스티커")


def median_paid(items):
    v = [fee_num(i) for i in items if fee_num(i) > 0]
    return int(statistics.median(v)) if v else 0


def compare(label, mine, other):
    if not mine or not other:
        return ""
    if mine == other:
        return f"{label} 중간값({won(other)})과 같습니다."
    diff = abs(mine - other)
    return f"{label} 중간값({won(other)})보다 {diff:,}원 {'높습니다' if mine > other else '낮습니다'}."


def local_page(sido, sg, name, cat, items, sido_items, nat_items, other_items):
    root = "../../../"
    short = g.SIDO_SHORT.get(sido, sido)
    med = median_paid(items)
    text = f"{sido} {sg}의 {name} 대형폐기물 수수료는 {len(items)}개 규격이 등록돼 있으며 {fee_range(items)}입니다."
    c1 = compare(f"같은 {sido}의", med, median_paid(sido_items))
    c2 = compare("전국", med, median_paid(nat_items))
    if med and (c1 or c2):
        text += f" 이 지역 규격의 중간값은 {won(med)}으로, "
        text += " ".join(x for x in (c1, c2) if x)
    rows = "".join(f'<tr><td style="padding:6px 4px;">{name}</td><td style="padding:6px 4px;">{i.get("대형폐기물규격") or "-"}</td>'
                   f'<td style="text-align:right;font-weight:700;color:var(--primary);padding:6px 4px;">{g.fee_display(i)}</td></tr>'
                   for i in sorted(items, key=fee_num))
    tbl = table(rows).replace(">지자체<", ">품목<")
    org = items[0].get("관리기관명", "")
    ref = items[0].get("데이터기준일자", "")
    sale = ""
    if (g.SALEPLACE_DIR / sido / f"{sg}.html").exists():
        sale = f'<p style="margin:12px 0;"><a href="{root}판매소/{quote(sido)}/{quote(sg)}.html">🏪 {sg} 스티커·종량제봉투 판매소 찾기 →</a></p>'
    by_sg = defaultdict(list)
    for i in sido_items:
        if i["시군구명"] != sg:
            by_sg[i["시군구명"]].append(i)
    near = ""
    if by_sg:
        near_rows = "".join(f'<tr><td style="padding:6px 4px;"><a href="{item_href(l[0], root)}">{n}</a></td><td style="text-align:right;padding:6px 4px;">{fee_range(l)}</td></tr>'
                            for n, l in sorted(by_sg.items()))
        near = (f'<h2 style="font-size:1.05rem;margin:22px 0 8px;">{sido} 다른 지역 {name} 수수료</h2>'
                '<div style="background:#fff;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.06);padding:16px;overflow-x:auto;">'
                f'<table style="width:100%;border-collapse:collapse;font-size:.9rem;">{near_rows}</table></div>')
    more = ""
    if other_items:
        more = (f'<h2 style="font-size:1.05rem;margin:22px 0 8px;">{sg} 다른 품목 수수료</h2>'
                + chips([(f"{quote(n)}.html", f"{n} {r}") for n, r in other_items]))
    inner = f"""<nav style="font-size:.8rem;color:var(--text-muted);margin-bottom:16px;"><a href="{root}index.html">홈</a> &rsaquo; <a href="../../{quote(sido)}.html">{sido}</a> &rsaquo; <a href="../{quote(sg)}.html">{sg}</a> &rsaquo; <span>{name}</span></nav>
  <h1 style="font-size:1.5rem;margin-bottom:6px;">{sg} {name} 대형폐기물 수수료</h1>
  <p style="line-height:1.8;margin:12px 0 20px;">{text}</p>
  {g.AD_BANNER}
  {tbl}
  <p style="font-size:.85rem;color:var(--text-muted);">관리기관: {org}{' · 데이터 기준일 ' + ref if ref else ''}</p>
  {sale}
  <p style="font-size:.9rem;line-height:1.7;">{CAT_NOTE.get(cat, '')} 배출 전에는 {sg}의 신청 방법(온라인·전화·판매소 스티커)을 확인하고, 신고한 규격과 실제 물건이 다르면 수거되지 않을 수 있습니다.</p>
  {near}
  {more}
  <p style="margin-top:16px;"><a href="{root}품목/{quote(name)}.html">전국 {name} 수수료 비교 →</a> · <a href="../{quote(sg)}.html">{sg} 전체 품목 보기 →</a></p>"""
    title = f"{short} {sg} {name} 폐기물 스티커 가격 {g.TODAY[:4]} | 우아트래시"
    desc = f"{sido} {sg} {name} 대형폐기물 배출 수수료. {text}"[:155]
    return shell(title, desc, f"{g.BASE_URL}/지역/{quote(sido)}/{quote(sg)}/{quote(name)}.html", root, inner,
                 f"{sg} {name} 폐기물 스티커, {sg} {name} 버리는 법, {sg} {name} 대형폐기물 가격")


def build_local(hubs):
    """시군구×품목 페이지 생성"""
    combos = defaultdict(list)
    by_sido_name = defaultdict(list)
    nat = {}
    for name, (cat, items) in hubs.items():
        if len({(i["시도명"], i["시군구명"]) for i in items}) < LOCAL_MIN_SG:
            continue
        nat[name] = (cat, items)
        for i in items:
            combos[(i["시도명"], i["시군구명"], name)].append(i)
            by_sido_name[(i["시도명"], name)].append(i)
    LOCAL.clear()
    LOCAL.update(combos)
    popular = {n: len({(i["시도명"], i["시군구명"]) for i in v[1]}) for n, v in nat.items()}
    by_sg = defaultdict(list)
    for (sido, sg, name) in combos:
        by_sg[(sido, sg)].append(name)
    urls = []
    for (sido, sg), names in by_sg.items():
        names.sort(key=lambda n: (-popular[n], n))
        out = g.REGION_DIR / sido / sg
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        for idx, name in enumerate(names):
            others = [(names[(idx + k) % len(names)]) for k in range(1, min(16, len(names) - 1) + 1)]
            other_items = [(n, fee_range(combos[(sido, sg, n)])) for n in others]
            html = local_page(sido, sg, name, nat[name][0], combos[(sido, sg, name)], by_sido_name[(sido, name)], nat[name][1], other_items)
            (out / f"{name}.html").write_text(html, encoding="utf-8")
            urls.append(f"{g.BASE_URL}/지역/{quote(sido)}/{quote(sg)}/{quote(name)}.html")
    return urls


def index_page(hubs):
    by_cat = defaultdict(list)
    for name, (cat, items) in hubs.items():
        by_cat[cat].append((name, len({(i["시도명"], i["시군구명"]) for i in items})))
    secs = []
    for cat in sorted(by_cat):
        lst = sorted(by_cat[cat], key=lambda x: (-x[1], x[0]))
        secs.append(f'<h2 style="font-size:1.1rem;margin:20px 0 6px;">{cat} ({len(lst)}개 품목)</h2>'
                    + chips([(f"{quote(n)}.html", f"{n} ({c}곳)") for n, c in lst]))
    inner = f"""<nav style="font-size:.8rem;color:var(--text-muted);margin-bottom:16px;"><a href="../index.html">홈</a> &rsaquo; <span>품목별</span></nav>
  <h1 style="font-size:1.5rem;margin-bottom:6px;">대형폐기물 품목별 수수료 비교</h1>
  <p style="line-height:1.8;margin:12px 0 20px;">냉장고·침대·소파 같은 대형폐기물 {len(hubs)}개 품목을 지자체 4곳 이상이 등록한 순서로 모았습니다. 품목을 고르면 전국 지자체별 스티커 가격을 비교할 수 있습니다.</p>
  {g.AD_BANNER}
  {''.join(secs)}"""
    return shell(f"대형폐기물 품목별 수수료 비교 {g.TODAY[:4]} | 우아트래시",
                 f"냉장고·침대·소파 등 대형폐기물 {len(hubs)}개 품목의 지자체별 배출 수수료를 비교하세요.", f"{g.BASE_URL}/품목/index.html", "../", inner)


def run():
    records = g.load_records()
    groups = defaultdict(list)
    for r in records:
        groups[norm(r["대형폐기물명"])].append(r)
    hubs = {}
    for name, items in groups.items():
        if not name or len({(i["시도명"], i["시군구명"]) for i in items}) < MIN_SG:
            continue
        cat = Counter(i.get("대형폐기물구분명") for i in items).most_common(1)[0][0] or "기타"
        hubs[name] = (cat, items)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    local_urls = build_local(hubs)  # 품목 페이지의 링크가 LOCAL 을 쓰므로 먼저
    urls, n = [f"{g.BASE_URL}/품목/index.html"], 1
    (OUT / "index.html").write_text(index_page(hubs), encoding="utf-8")
    for name, (cat, items) in hubs.items():
        by_sido = defaultdict(list)
        for i in items:
            by_sido[i["시도명"]].append(i)
        sido_pages = {s for s, lst in by_sido.items() if len({i["시군구명"] for i in lst}) >= MIN_SIDO_SG}
        (OUT / f"{name}.html").write_text(item_page(name, cat, items, sido_pages), encoding="utf-8")
        urls.append(f"{g.BASE_URL}/품목/{quote(name)}.html")
        n += 1
        for s in sido_pages:
            (OUT / name).mkdir(exist_ok=True)
            (OUT / name / f"{s}.html").write_text(sido_page(name, cat, s, by_sido[s]), encoding="utf-8")
            urls.append(f"{g.BASE_URL}/품목/{quote(name)}/{quote(s)}.html")
            n += 1
    # 시군구 페이지의 품목명 → 시군구×품목 페이지(없으면 전국 품목 페이지) 링크
    for p in g.REGION_DIR.glob("*/*.html"):
        t = p.read_text(encoding="utf-8")
        if "data-item-link" in t:
            continue
        sido, sg = p.parent.name, p.stem

        def sub(m):
            nm = m.group(1)
            key = norm(nm)
            if (sido, sg, key) in LOCAL:
                return f'<td><a data-item-link href="{quote(sg)}/{quote(key)}.html">{nm}</a></td>'
            return f'<td><a data-item-link href="../../품목/{quote(key)}.html">{nm}</a></td>' if key in hubs else m.group(0)
        t2 = re.sub(r"<td>([^<]+)</td>(?=\s*<td>)", sub, t)
        if t2 != t:
            p.write_text(t2, encoding="utf-8")
    urls += local_urls
    n += len(local_urls)
    sm = g.DOCS_DIR / "sitemap.xml"
    s = sm.read_text(encoding="utf-8")
    add = "\n".join(f"  <url><loc>{u}</loc><changefreq>monthly</changefreq><priority>0.6</priority></url>" for u in urls)
    sm.write_text(s.replace("</urlset>", add + "\n</urlset>"), encoding="utf-8")
    print(f"품목별 페이지 {n}개 생성")
    return n
