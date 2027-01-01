#!/usr/bin/env python3
"""站点产物校验（只读，不写文件）。

用法：python3 tools/verify.py

与 `build.py --check` 互补：那边校验**源数据与模板**（文案齐不齐、占位符对不对得上），
这边校验**生成结果是否自洽**：

1. `sites/<site>/<lang>/<page>` 与 content/sites.json + 页面登记表完全对应（不多不少）；
2. 每个页面的 hreflang 自洽：16 种语言 + x-default，且都指向**本站点的同一页**；
3. canonical 用本站点 host；页面里没有残留 `{{占位符}}`，也没有旧实现的 `?lang=` 链接；
4. 协议页只出现在声明了 protocol 的站点（法律文本所有 App 共用一份，不复制到各子域）；
5. vercel.json 里每个站点都有 Host 重写与根路径 301。

改模板、加语言、加站点后各跑一次。退出码非 0 表示有问题。
"""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "tools" / "content"
SITES_DIR = ROOT / "sites"
INDEXNOW_KEY_FILE = ROOT / "tools" / "indexnow-key.txt"
YANDEX_VERIFICATION_FILE = ROOT / "tools" / "yandex_aecf751203567a9a.html"
NAVER_VERIFICATION_FILES = {
    "root": "navera478cab4109917326bd2ce483b98bfe0.html",
    "tools": "naver14957b6e5cf01fec6c946f2e1ea389de.html",
    "food": "naver8e00ffd617f18c734c2638430708c0ed.html",
    "skin": "naver7cc379b62a3aa2d30d0a92315f2d86db.html",
    "scholan": "naverba6167b98da84b8384161e7a5fb11c11.html",
}
PROTOCOL_PAGES = ("privacy", "term", "delete-account")
# 页面登记（与 build.py 的 PAGES 对应）：页面名 -> [(产物文件, URL 路径)]。
# 两者刻意分开：营销页的 URL 是 `<lang>/`，产物文件却是 `<lang>/index.html`。
PAGES: dict[str, list[tuple[str, str]]] = {
    "brand": [("index.html", "")],
    "marketing": [("index.html", "")],
    "support": [("support.html", "support.html")],
    "doveli-marketing": [("index.html", "")],
    "picwell-marketing": [("index.html", "")],
    "luceon-marketing": [("index.html", "")],
    "doveli-support": [("support.html", "support.html")],
    "picwell-support": [("support.html", "support.html")],
    "luceon-support": [("support.html", "support.html")],
    "coeia-marketing": [("index.html", "")],
    "coeia-support": [("support.html", "support.html")],
    "tools": [("index.html", "")],
}


class MetadataParser(HTMLParser):
    """Inspect actual head fields, rather than matching arbitrary text in the page body."""
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.h1_count = 0

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "meta":
            self.meta[values.get("name") or values.get("property")] = values.get("content", "")
        if tag == "h1":
            self.h1_count += 1


def outputs_for(page: str) -> list[tuple[str, str]]:
    if page == "app-links":
        registry = json.loads((CONTENT / "app-links-registry.json").read_text(encoding="utf-8"))
        return [(f"{key}/inapp.html", f"{key}/inapp.html") for key in registry]
    if page == "guides":
        guides = json.loads((CONTENT / "guides.json").read_text(encoding="utf-8"))
        slugs = set()
        for loc in guides.values():
            slugs.update(loc.keys())
        return ([("guides/index.html", "guides/")] +
                [(f"guides/{slug}.html", f"guides/{slug}.html") for slug in sorted(slugs)])
    if page == "music":
        return [("music/index.html", "music/")]
    if page == "music-share":
        return [("music/share/index.html", "music/share/")]
    if page == "image":
        return [("image/index.html", "image/")]
    if page == "image-share":
        return [("image/share/index.html", "image/share/")]
    if page == "food":
        return [("food/index.html", "food/")]
    if page == "food-history":
        return [("food/history/index.html", "food/history/")]
    if page == "food-result":
        return [("food/result/index.html", "food/result/")]
    if page == "food-guides":
        source = json.loads((CONTENT / "food-guides.json").read_text(encoding="utf-8"))
        return ([('food/guides/index.html', 'food/guides/')] +
                [(f'food/guides/{slug}/index.html', f'food/guides/{slug}/') for slug in source["slugs"]])
    if page == "food-share":
        return [("food/share/index.html", "food/share/")]
    if page == "skin":
        return [("skin/index.html", "skin/")]
    if page == "skin-history":
        return [("skin/history/index.html", "skin/history/")]
    if page == "skin-result":
        return [("skin/result/index.html", "skin/result/")]
    if page == "skin-guides":
        slugs = ("read-ingredient-list", "understand-key-actives", "build-a-routine")
        return ([('skin/guides/index.html', 'skin/guides/')] +
                [(f'skin/guides/{slug}/index.html', f'skin/guides/{slug}/') for slug in slugs])
    if page == "skin-share":
        return [("skin/share/index.html", "skin/share/")]
    if page in ("refund", "acceptable-use"):
        return [(f"{page}.html", f"{page}.html")]
    if page == "webpricing":
        return [("pricing.html", "pricing.html")]
    if page in ("login", "webaccount"):
        return [("account.html" if page == "webaccount" else "login.html", "account.html" if page == "webaccount" else "login.html")]
        return [("login.html", "login.html")]
    if page in ("pricing", "account"):
        return [(f"{page}.html", f"{page}.html")]
    if page == "protocol":
        return [(f"protocol/{name}.html", f"protocol/{name}.html") for name in PROTOCOL_PAGES]
    return PAGES[page]


def site_codes_for_tools(sites: dict) -> list[str]:
    spec = sites.get("tools", {})
    return spec.get("langs", list(json.loads((CONTENT / "languages.json").read_text(encoding="utf-8"))["languages"]))


def main() -> int:
    languages = json.loads((CONTENT / "languages.json").read_text(encoding="utf-8"))
    codes = list(languages["languages"])
    default = languages["default"]
    sites = json.loads((CONTENT / "sites.json").read_text(encoding="utf-8"))
    vercel = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))

    problems: list[str] = []
    indexnow_key = INDEXNOW_KEY_FILE.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[A-Za-z0-9-]{8,128}", indexnow_key):
        problems.append("tools/indexnow-key.txt 不是有效的 IndexNow key")
    for site in sites:
        key_file = SITES_DIR / site / f"{indexnow_key}.txt"
        if not key_file.exists():
            problems.append(f"IndexNow 验证文件缺失：{key_file.relative_to(ROOT)}")
        elif key_file.read_text(encoding="utf-8").strip() != indexnow_key:
            problems.append(f"IndexNow 验证文件内容错误：{key_file.relative_to(ROOT)}")
        yandex_file = SITES_DIR / site / YANDEX_VERIFICATION_FILE.name
        if not yandex_file.exists():
            problems.append(f"Yandex 验证文件缺失：{yandex_file.relative_to(ROOT)}")
        elif yandex_file.read_bytes() != YANDEX_VERIFICATION_FILE.read_bytes():
            problems.append(f"Yandex 验证文件内容错误：{yandex_file.relative_to(ROOT)}")
        if site in NAVER_VERIFICATION_FILES:
            naver_file = SITES_DIR / site / NAVER_VERIFICATION_FILES[site]
            naver_content = f"naver-site-verification: {NAVER_VERIFICATION_FILES[site]}"
            if not naver_file.exists():
                problems.append(f"Naver 验证文件缺失：{naver_file.relative_to(ROOT)}")
            elif naver_file.read_text(encoding="utf-8") != naver_content:
                problems.append(f"Naver 验证文件内容错误：{naver_file.relative_to(ROOT)}")

    # 1) 产物与声明一一对应
    expected: set[Path] = set()
    expected.update(SITES_DIR / site / YANDEX_VERIFICATION_FILE.name for site in sites)
    expected.update(SITES_DIR / site / filename for site, filename in NAVER_VERIFICATION_FILES.items())
    declared_extras: list[Path] = []
    for site, spec in sites.items():
        site_codes = spec.get("langs", codes)
        for page in spec["pages"]:
            # guides 只对 guides.json 里实际有译文的语言期待产物
            if page == "guides":
                gj = json.loads((CONTENT / "guides.json").read_text(encoding="utf-8"))
                for code, articles in gj.items():
                    if code not in site_codes:
                        continue
                    expected.add(SITES_DIR / site / code / "guides" / "index.html")
                    for slug in articles:
                        expected.add(SITES_DIR / site / code / "guides" / f"{slug}.html")
                continue
            page_langs = site_codes
            for lang in page_langs:
                for file_rel, _ in outputs_for(page):
                    expected.add(SITES_DIR / site / lang / file_rel)
        # 手写产物（不按语言分目录、不来自模板）：例如通用链接的回落页，以及
        # `.well-known/apple-app-site-association`。它们同样必须在 sites.json 里声明，
        # 否则"产物必须被声明"这条检查就形同虚设。
        for file_rel in spec.get("extra", []):
            declared_extras.append(SITES_DIR / site / file_rel)
    # .html 的手写产物参与"多余/缺失"全量比对；其余（无扩展名的 AASA 等）只查存在，
    # 因为它们不在 `rglob("*.html")` 的范围里，混进同一个集合会误报"缺失"。
    expected.update(path for path in declared_extras if path.suffix == ".html")
    actual = set(SITES_DIR.rglob("*.html"))
    for path in sorted(expected - actual):
        problems.append(f"声明了但产物缺失：{path.relative_to(ROOT)}")
    for path in sorted(actual - expected):
        problems.append(f"产物多余（sites.json 未声明）：{path.relative_to(ROOT)}")
    for path in declared_extras:
        if not path.exists():
            problems.append(f"声明的手写产物缺失：{path.relative_to(ROOT)}")

    # 指南：每篇的语言集合不同，单独校验（存在性 + hreflang 覆盖）
    gj = json.loads((CONTENT / "guides.json").read_text(encoding="utf-8"))
    for code, articles in gj.items():
        if code not in site_codes_for_tools(sites):
            continue
        for slug in articles:
            have = [c for c in gj if slug in gj[c]]
            f = SITES_DIR / "tools" / code / "guides" / f"{slug}.html"
            if not f.exists():
                problems.append(f"指南缺少产物：{f.relative_to(ROOT)}")
                continue
            text = f.read_text(encoding="utf-8")
            got = sorted(re.findall(r'<link rel="alternate" hreflang="([^"]+)"', text))
            want = sorted([languages["languages"][c]["hreflang"] for c in have] + ["x-default"])
            if got != want:
                problems.append(f"{code}/guides/{slug}.html: hreflang 不符（应为 {want}）")

    # 2/3) 逐页检查 hreflang / canonical / 占位符 / 旧链接
    for site, spec in sites.items():
        base = f'https://{spec["host"]}'
        site_codes = spec.get("langs", codes)
        site_default = default if default in site_codes else site_codes[0]
        for page in spec["pages"]:
            # guides 目前只有英文：期待集合与产物范围都收窄到 en
            if page == "guides":
                continue      # 指南逐篇语言集合不同，用下面的专用校验
            page_codes = site_codes
            want_hreflang = sorted([languages["languages"][c]["hreflang"] for c in page_codes] + ["x-default"])
            for file_rel, url_rel in outputs_for(page):
                for lang in page_codes:
                    f = SITES_DIR / site / lang / file_rel
                    if not f.exists():
                        continue
                    text = f.read_text(encoding="utf-8")
                    where = f"{site}/{lang}/{file_rel}"

                    if "{{" in text:
                        problems.append(f"{where}: 残留未替换的占位符")
                    if "?lang=" in text:
                        problems.append(f"{where}: 残留旧实现的 ?lang= 链接")
                    if "/webpricing" in text:
                        problems.append(f"{where}: 残留不存在的 /webpricing 链接，应指向 /pricing.html")

                    html_tag = re.search(r'<html lang="([^"]+)" dir="([^"]+)"', text)
                    if not html_tag:
                        problems.append(f"{where}: 缺 <html lang/dir>")
                    else:
                        if html_tag.group(1) != languages["languages"][lang]["hreflang"]:
                            problems.append(f"{where}: html lang={html_tag.group(1)}，应为 {languages['languages'][lang]['hreflang']}")
                        if html_tag.group(2) != languages["languages"][lang]["dir"]:
                            problems.append(f"{where}: html dir={html_tag.group(2)}，应为 {languages['languages'][lang]['dir']}")

                    alternates = re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', text)
                    got = sorted(code for code, _ in alternates)
                    if got != want_hreflang:
                        problems.append(f"{where}: hreflang 集合不符（缺 {set(want_hreflang) - set(got)}，多 {set(got) - set(want_hreflang)}）")
                    for code, href in alternates:
                        # x-default 不是语言码，按规定指向**该站点的默认语言**的同一页。
                        target_lang = site_default if code == "x-default" else code
                        want = f"{base}/{target_lang}/{url_rel}" if url_rel else f"{base}/{target_lang}/"
                        if href != want:
                            problems.append(f"{where}: hreflang {code} 指向 {href}，应为 {want}")

                    canonical = re.search(r'<link rel="canonical" href="([^"]+)"', text)
                    want_canonical = f"{base}/{lang}/{url_rel}" if url_rel else f"{base}/{lang}/"
                    if not canonical or canonical.group(1) != want_canonical:
                        problems.append(f"{where}: canonical 为 {canonical.group(1) if canonical else '缺失'}，应为 {want_canonical}")

    # 3.5) food PWA：每种语言都要有 manifest + service worker
    for site, spec in sites.items():
        if site != "food":
            continue
        for lang in spec.get("langs", codes):
            for rel in ("food/manifest.webmanifest", "food/sw.js"):
                f = SITES_DIR / site / lang / rel
                if not f.exists():
                    problems.append(f"PWA 产物缺失：{f.relative_to(ROOT)}")

    # 4) 协议页只在声明了它的站点
    for site, spec in sites.items():
        if "protocol" in spec["pages"]:
            continue
        for lang in spec.get("langs", codes):
            if (SITES_DIR / site / lang / "protocol").exists():
                problems.append(f"{site}: 未声明 protocol，但产物里有协议页")

    # 5) vercel.json 覆盖每个站点
    rewrites = json.dumps(vercel.get("rewrites", []), ensure_ascii=False)
    redirects = json.dumps(vercel.get("redirects", []), ensure_ascii=False)
    for site, spec in sites.items():
        if spec["host"] not in rewrites:
            problems.append(f"vercel.json 缺 {spec['host']} 的 Host 重写")
        if spec["host"] not in redirects:
            problems.append(f"vercel.json 缺 {spec['host']} 的根路径 301")

    # A product host must negotiate languages before the global English fallback.
    for host in ("luceon.aiglossa.com", "picwell.aiglossa.com", "doveli.aiglossa.com", "coeia.aiglossa.com", "coeia.staging.aiglossa.com"):
        rules = [r for r in vercel["redirects"] if r["source"] == "/" and
                 any(h.get("type") == "host" and h.get("value") == host for h in r.get("has", []))]
        actual_order = [r["destination"] for r in rules]
        required_order = [f"/{c}/" for c in ("zh-Hant", "zh-Hans", "ja", "ko", "es", "pt", "fr", "de", "it", "ru", "ar", "th", "vi", "id", "tr", "en")]
        if actual_order != required_order:
            problems.append(f"{host}: root language order or fallback incorrect")
        for value, expected in (("zh-CN", "/zh-Hans/"), ("zh-TW", "/zh-Hant/"), ("en-US", "/en/")):
            for rule in vercel["redirects"]:
                if rule["source"] != "/":
                    continue
                conditions = rule.get("has", [])
                if all((h["value"] == host if h["type"] == "host" else bool(re.match(h["value"], value))) for h in conditions):
                    if rule["destination"] != expected:
                        problems.append(f"{host}: {value} redirects incorrectly")
                    break
    if "doveli.staging." in json.dumps(vercel):
        problems.append("Doveli only has a production host")
    launched = sites["doveli"]["launched"]
    if (SITES_DIR / "doveli/sitemap.xml").read_text().count("<loc>") != (2 * len(codes) if launched else 0):
        problems.append("Doveli sitemap differs from release status")
    # Product media and legal links must be valid on every language page.
    for product, code in ((p, c) for p in ("coeia", "doveli", "picwell", "luceon") for c in codes):
        for filename in ("index.html", "support.html"):
            path = SITES_DIR / product / code / filename
            if not path.exists():
                continue
            html = path.read_text()
            if "Scholan" in html:
                problems.append(f"{path}: copied Scholan branding")
            parsed = MetadataParser()
            parsed.feed(html)
            for key in ("description", "robots", "og:title", "og:description", "og:site_name", "og:locale",
                        "og:url", "og:image", "og:image:width", "og:image:height", "og:image:alt",
                        "twitter:card", "twitter:title", "twitter:description", "twitter:image", "twitter:image:alt"):
                if not parsed.meta.get(key):
                    problems.append(f"{path}: missing SEO metadata {key}")
            if product in ("luceon", "picwell", "doveli") and ("noindex" in parsed.meta.get("robots", "")) == sites[product]["launched"]:
                problems.append(f"{path}: incorrect release indexing")
            if parsed.h1_count != 1:
                problems.append(f"{path}: expected one main heading")
            for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
                try:
                    structured = json.loads(raw)
                    if structured.get("@context") != "https://schema.org":
                        problems.append(f"{path}: invalid structured data context")
                except ValueError:
                    problems.append(f"{path}: invalid JSON-LD")
            for ref in re.findall(r'(?:src|href)="(\.\./assets/[^"?]+)', html):
                if not (path.parent / ref).is_file():
                    problems.append(f"{path}: missing product asset {ref}")

    # 产品路径必须与 AASA 一一对应，防止多个 App 争抢行为入口。
    registry = json.loads((ROOT / "tools/content/app-links-registry.json").read_text())
    aasa = json.loads((SITES_DIR / "root/.well-known/apple-app-site-association").read_text())
    expected_links = [{"appIDs": [entry["app_id"]], "components": [{"/": f"/{app}/inapp"}]}
                      for app, entry in registry.items()]
    if aasa.get("applinks", {}).get("details") != expected_links:
        problems.append("AASA 与产品链接注册表不一致")
    # 特定产品入口必须先于 host 的通用重写，否则 staging 会直接返回 404。
    for host in ("aiglossa.com", "staging.aiglossa.com"):
        host_rules = [rule for rule in vercel.get("rewrites", [])
                      if {"type": "host", "value": host} in rule.get("has", [])]
        sources = [rule.get("source") for rule in host_rules]
        entry = "/:app(" + "|".join(registry) + ")/inapp"
        if entry not in sources or "/:path*" not in sources or sources.index(entry) > sources.index("/:path*"):
            problems.append(f"{host}: 产品入口必须在通用重写之前")
    for app, entry in registry.items():
        for lang in sites["root"].get("langs", codes):
            page = SITES_DIR / "root" / lang / app / "inapp.html"
            if page.exists():
                html = page.read_text()
                if entry["store_url"] not in html or 'content="noindex"' not in html:
                    problems.append(f"{page}: 下载地址或 noindex 缺失")

    if problems:
        for problem in problems:
            print("✗ " + problem, file=sys.stderr)
        print(f"\n共 {len(problems)} 个问题", file=sys.stderr)
        return 1

    print("✓ 校验通过")
    print("  站点 × 页面：" + "、".join(f"{k}[{'/'.join(v['pages'])}]" for k, v in sites.items()))
    print(f"  语言 {len(codes)} 种（默认 {default}，根路径 301 到 /{default}/）")
    print(f"  产物 HTML {len(actual)} 个：hreflang 集合、canonical、vercel.json 均自洽")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
