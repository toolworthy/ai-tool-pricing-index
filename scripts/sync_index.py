#!/usr/bin/env python3
"""
Sync live, source-verified AI tool pricing data from ToolWorthy.ai public APIs
into machine-readable CSV/JSON datasets and Markdown tables.

Zero third-party dependencies (Python 3.10+ stdlib only).
"""

from __future__ import annotations

import csv
import datetime as dt
import html
import json
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CATEGORIES_DIR = ROOT / "categories"
AUDITS_DIR = ROOT / "audits"
AUDITS_JSON = DATA_DIR / "audits.json"

API_BASE = "https://www.toolworthy.ai/api/tools/get-tools-by-tag"
SITE_BASE = "https://www.toolworthy.ai"

CATEGORIES = [
    ("ai-code-generator", "AI Coding & Code Generators"),
    ("ai-agent", "AI Agents"),
    ("ai-chatbots", "AI Chatbots & Models"),
    ("ai-video-generator", "AI Video Generators"),
    ("ai-image-generator", "AI Image Generators"),
    ("ai-voice-generator", "AI Voice & Audio"),
    ("ai-writing-assistants", "AI Writing Assistants"),
    ("ai-workflow-generator", "AI Workflow & Automation"),
    ("ai-data-analysis", "AI Data Analysis"),
    ("ai-app-builder", "AI App & Website Builders"),
    ("ai-seo", "AI SEO & Marketing"),
    ("ai-sales-assistant", "AI Sales Assistants"),
]

CURRENCY_SYMBOLS = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CNY": "¥",
    "JPY": "¥",
}

INTERVAL_LABELS = {
    "month": "/mo",
    "year": "/yr",
    "week": "/wk",
    "day": "/day",
    "one_time": " one-time",
    "per_use": "/use",
}


def clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[: max(0, limit - 1)].rsplit(" ", 1)[0].rstrip(".,;:-")
    return f"{cut}…"


def md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def fetch_json(url: str, timeout: int = 18) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "ToolWorthyPricingIndexBot/1.0 (+https://github.com/toolworthy/ai-tool-pricing-index)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        proc = subprocess.run(
            ["curl", "-fsSL", "--max-time", str(timeout), url],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)


def format_price(tool: dict[str, Any]) -> tuple[str, str]:
    model = (tool.get("pricingModel") or "").upper()
    minor = tool.get("pricingFromAmountMinor")
    currency = (tool.get("pricingCurrency") or "USD").upper()
    interval = (tool.get("pricingInterval") or "").lower()
    custom_label = clean_text(tool.get("pricingIntervalCustomLabel"))

    if model == "FREE" and (minor is None or minor == 0):
        return "$0 (Free)", "0"
    if minor is None:
        return ("Free tier" if model == "FREEMIUM" else "See docs"), ""
    if minor == 0:
        return "$0 / Free tier", "0"

    sym = CURRENCY_SYMBOLS.get(currency, f"{currency} ")
    major = minor / 100.0
    major_str = f"{int(major)}" if major.is_integer() else f"{major:.2f}"
    amount_str = f"{sym}{major_str}"

    if interval == "custom" and custom_label:
        return truncate(f"{amount_str} {custom_label}", 36), major_str
    suffix = INTERVAL_LABELS.get(interval, "")
    return f"From {amount_str}{suffix}", major_str


def build_deep_audits() -> list[dict[str, Any]]:
    """Generate machine-readable data/audits.csv and individual audits/*.md pages from data/audits.json."""
    if not AUDITS_JSON.exists():
        return []
    payload = json.loads(AUDITS_JSON.read_text(encoding="utf-8"))
    audits = payload.get("audits") or []
    AUDITS_DIR.mkdir(parents=True, exist_ok=True)

    flat_rows: list[dict[str, str]] = []
    for audit in audits:
        slug = audit["slug"]
        title = audit["title"]
        audited_at = audit.get("auditedAt", "")
        canon = audit["canonicalUrl"]
        yt = audit.get("youtubeUrl", "")
        winner = audit.get("winner", "")
        key_trap = audit.get("keyTrap", "")
        summary = audit.get("summary", "")
        tools = audit.get("tools") or []

        md = [
            f"# {title}",
            "",
            f"> **Audited**: `{audited_at}` · **Target Query**: `{audit.get('targetQuery', '')}` · **Canonical Live Matrix**: [ToolWorthy.ai Full Guide]({canon})",
            "",
            f"**Short Verdict ($0 Winner)**: {winner}",
            "",
            f"**Primary Billing / Risk Trap**: {key_trap}",
            "",
            summary,
            "",
            "## Verified True Month-to-Month Comparison Table",
            "",
            "| Tool | Official Domain | Free Limit | Verified True Monthly Price | Billing / Risk Watchout | Verdict |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for t in tools:
            md.append(
                f"| **{md_escape(t['name'])}** | `{md_escape(t['domain'])}` | {md_escape(t['freeLimit'])} | `{md_escape(t['trueMonthlyPrice'])}` | {md_escape(t['billingTrap'])} | `{md_escape(t['verdict'])}` |"
            )
            flat_rows.append(
                {
                    "audit_slug": slug,
                    "target_query": audit.get("targetQuery", ""),
                    "audited_at": audited_at,
                    "tool_name": t["name"],
                    "domain": t["domain"],
                    "free_limit": t["freeLimit"],
                    "true_monthly_price": t["trueMonthlyPrice"],
                    "billing_trap": t["billingTrap"],
                    "verdict": t["verdict"],
                    "canonical_url": canon,
                }
            )
        md.extend(["", "## Live Interactive Matrix & Video Walkthrough", ""])
        md.append(f"- **Full live interactive comparison & methodology**: [{canon}]({canon})")
        if yt:
            md.append(f"- **3-minute visual pricing audit (YouTube)**: [{yt}]({yt})")
        md.append(f"- **Side-by-side 1,500+ tool comparator (no login wall)**: [{SITE_BASE}/compare]({SITE_BASE}/compare)")
        md.append("")
        md.append("← Back to [AI Tool Pricing Index](../README.md) · Machine-readable dataset: [`../data/audits.csv`](../data/audits.csv)")
        md.append("")
        (AUDITS_DIR / f"{slug}.md").write_text("\n".join(md), encoding="utf-8")

    csv_fields = [
        "audit_slug",
        "target_query",
        "audited_at",
        "tool_name",
        "domain",
        "free_limit",
        "true_monthly_price",
        "billing_trap",
        "verdict",
        "canonical_url",
    ]
    with (DATA_DIR / "audits.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(flat_rows)
    return audits


def main() -> int:
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    by_slug: dict[str, dict[str, Any]] = {}
    by_category: dict[str, list[dict[str, Any]]] = {}

    for cat_slug, cat_label in CATEGORIES:
        url = f"{API_BASE}?tag={urllib.parse.quote(cat_slug)}&take=40&skip=0"
        try:
            raw_tools = fetch_json(url)
        except Exception as exc:
            print(f"[warn] failed to fetch {cat_slug}: {exc}")
            by_category[cat_slug] = []
            continue

        if not isinstance(raw_tools, list):
            by_category[cat_slug] = []
            continue

        cat_rows: list[dict[str, Any]] = []
        seen_in_cat: set[str] = set()
        for tool in raw_tools:
            slug = clean_text(tool.get("detailSlug"))
            name = clean_text(tool.get("productName"))
            if not slug or not name or slug in seen_in_cat:
                continue
            model = (tool.get("pricingModel") or "").upper()
            minor = tool.get("pricingFromAmountMinor")
            if not model and minor is None:
                continue

            seen_in_cat.add(slug)
            price_display, amount_major = format_price(tool)
            desc = clean_text(tool.get("productDescription") or tool.get("changelogSummary"))
            first_line = desc.split(".")[0].strip() if desc else ""
            record = {
                "slug": slug,
                "name": name,
                "variant": clean_text(tool.get("variantLabel")),
                "category_slug": cat_slug,
                "category_label": cat_label,
                "domain": clean_text(tool.get("registeredDomain")),
                "pricing_model": model or "PAID",
                "starting_price": price_display,
                "amount_major": amount_major,
                "currency": (tool.get("pricingCurrency") or "USD").upper() if amount_major else "",
                "interval": (tool.get("pricingInterval") or "").lower(),
                "custom_unit": clean_text(tool.get("pricingIntervalCustomLabel")),
                "pricing_url": clean_text(tool.get("pricingUrl")),
                "toolworthy_url": f"{SITE_BASE}/tool/{slug}",
                "summary": truncate(first_line or desc, 110),
                "last_modified": clean_text(tool.get("lastModifyAt"))[:10],
            }
            cat_rows.append(record)
            if slug not in by_slug:
                by_slug[slug] = record

        by_category[cat_slug] = cat_rows

    all_rows = sorted(by_slug.values(), key=lambda r: (r["category_label"], r["name"].lower()))

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CATEGORIES_DIR.mkdir(parents=True, exist_ok=True)

    csv_fields = [
        "slug",
        "name",
        "variant",
        "category_slug",
        "category_label",
        "domain",
        "pricing_model",
        "starting_price",
        "amount_major",
        "currency",
        "interval",
        "custom_unit",
        "pricing_url",
        "toolworthy_url",
        "summary",
        "last_modified",
    ]
    csv_path = DATA_DIR / "pricing.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(all_rows)

    json_path = DATA_DIR / "pricing.json"
    json_path.write_text(
        json.dumps(
            {
                "source": "https://www.toolworthy.ai",
                "updatedAt": today,
                "totalTools": len(all_rows),
                "categoriesCount": len(CATEGORIES),
                "tools": all_rows,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    for cat_slug, cat_label in CATEGORIES:
        rows = by_category.get(cat_slug, [])
        md_lines = [
            f"# {cat_label} — AI Pricing Index",
            "",
            f"> Last synced: `{today}` · Source: [ToolWorthy.ai ({cat_label})]({SITE_BASE}/category/{cat_slug}) · [Interactive 3-Tool Compare]({SITE_BASE}/compare)",
            "",
            "| Tool | Model | Verified Starting Price | Official Domain | Notes | Full Audit |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for r in rows:
            label = f"**{md_escape(r['name'])}**" + (f" (`{md_escape(r['variant'])}`)" if r["variant"] and r["variant"].lower() not in r["name"].lower() else "")
            md_lines.append(
                f"| {label} | `{r['pricing_model']}` | `{md_escape(r['starting_price'])}` | `{md_escape(r['domain'])}` | {md_escape(truncate(r['summary'], 78))} | [Pricing & Limits]({r['toolworthy_url']}) |"
            )
        md_lines.extend(
            [
                "",
                f"← Back to [Main Index](../README.md) · Explore all 1,500+ tools on [ToolWorthy.ai]({SITE_BASE})",
                "",
            ]
        )
        (CATEGORIES_DIR / f"{cat_slug}.md").write_text("\n".join(md_lines), encoding="utf-8")

    audits = build_deep_audits()

    # Build flagship README.md
    free_count = sum(1 for r in all_rows if r["pricing_model"] == "FREE")
    freemium_count = sum(1 for r in all_rows if r["pricing_model"] == "FREEMIUM")
    paid_count = sum(1 for r in all_rows if r["pricing_model"] == "PAID")

    readme: list[str] = [
        "# AI Tool Pricing Index (Open Dataset)",
        "",
        "[![Synced Weekly](https://img.shields.io/badge/Synced-Weekly_via_GitHub_Actions-2563eb)](.github/workflows/weekly-sync.yml) "
        f"[![Tools Indexed](https://img.shields.io/badge/Tools_Indexed-{len(all_rows)}-10b981)](data/pricing.csv) "
        f"[![Deep Audits](https://img.shields.io/badge/Deep_Audits-{len(audits)}-f59e0b)](data/audits.csv) "
        "[![Source](https://img.shields.io/badge/Source-ToolWorthy.ai-0f172a)](https://www.toolworthy.ai)",
        "",
        "An open-source, weekly-updated pricing index of leading AI tools — tracking **verified true month-to-month prices, free-tier limits, weekly/annual billing traps, and `$0` open-source / BYOK alternatives** across major developer, agent, video, voice, and productivity categories.",
        "",
        "Maintained by **[ToolWorthy.ai](https://www.toolworthy.ai)** — the independent AI tool buying desk auditing real pricing tiers, hidden billing limits, and `$0` alternatives across 1,500+ tools (zero pay-to-rank).",
        "",
        "## Quick Links",
        "",
        "- **Machine-readable datasets**: [`data/pricing.csv`](data/pricing.csv) · [`data/pricing.json`](data/pricing.json) · [`data/audits.csv`](data/audits.csv) · [`data/audits.json`](data/audits.json)",
        "- **Interactive 3-tool comparison**: [toolworthy.ai/compare](https://www.toolworthy.ai/compare) (no login wall)",
        "- **Daily AI release & pricing signals**: [toolworthy.ai/ai-news](https://www.toolworthy.ai/ai-news) ([RSS](https://www.toolworthy.ai/ai-news.rss))",
        "- **Deep buying guides & alternatives**: [toolworthy.ai/blog](https://www.toolworthy.ai/blog) ([RSS](https://www.toolworthy.ai/blog.rss))",
        "",
    ]
    if audits:
        readme.extend(
            [
                "## Deep Pricing & Billing-Trap Audits (2026)",
                "",
                "| Audit Topic | $0 Winner | Key Billing / Risk Trap Exposed | Open Markdown Sheet | Full Live Guide |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for a in audits:
            readme.append(
                f"| **{md_escape(a['title'])}** | {md_escape(a['winner'])} | {md_escape(truncate(a['keyTrap'], 105))} | [`audits/{a['slug']}.md`](audits/{a['slug']}.md) | [Live Matrix →]({a['canonicalUrl']}) |"
            )
        readme.append("")
    readme.extend(
        [
            "## Index Summary",
            "",
            f"- **Last synced**: `{today}`",
            f"- **Unique tools with structured pricing**: **{len(all_rows)}** (`FREE`: {free_count} · `FREEMIUM`: {freemium_count} · `PAID`: {paid_count})",
            f"- **Deep true-monthly billing audits**: **{len(audits)}** ([`data/audits.csv`](data/audits.csv))",
            f"- **Categories covered**: **{len(CATEGORIES)}**",
            "",
            "## Browse by Category",
            "",
            "| Category | Indexed Tools | Markdown Sheet | Live ToolWorthy Directory |",
            "| :--- | ---: | :--- | :--- |",
        ]
    )
    for cat_slug, cat_label in CATEGORIES:
        cnt = len(by_category.get(cat_slug, []))
        readme.append(
            f"| **{cat_label}** | {cnt} | [`categories/{cat_slug}.md`](categories/{cat_slug}.md) | [View & Filter →]({SITE_BASE}/category/{cat_slug}) |"
        )

    # Embed top 4 flagship category previews directly on README for immediate developer utility & search/LLM visibility
    for cat_slug, cat_label in CATEGORIES[:4]:
        rows = by_category.get(cat_slug, [])[:8]
        if not rows:
            continue
        readme.extend(
            [
                "",
                f"## {cat_label} (Top Snapshot)",
                "",
                "| Tool | Model | Verified Starting Price | Full Pricing & Limits |",
                "| :--- | :--- | :--- | :--- |",
            ]
        )
        for r in rows:
            readme.append(
                f"| **{md_escape(r['name'])}** (`{md_escape(r['domain'])}`) | `{r['pricing_model']}` | `{md_escape(r['starting_price'])}` | [Audit on ToolWorthy →]({r['toolworthy_url']}) |"
            )
        readme.append("")
        readme.append(f"→ See all **{len(by_category.get(cat_slug, []))}** tools in [`categories/{cat_slug}.md`](categories/{cat_slug}.md).")

    readme.extend(
        [
            "",
            "## Methodology & Zero Pay-to-Rank Policy",
            "",
            "1. **Source-verified**: Entry prices and billing models are normalized from official vendor pricing pages and docs tracked by [ToolWorthy.ai](https://www.toolworthy.ai/about).",
            "2. **Transparent diff history**: Weekly GitHub Action commits preserve historical pricing changes in Git history.",
            "3. **Corrections welcome**: If a vendor changed a free tier, credit limit, or starting price, open a GitHub Issue or submit an update at [toolworthy.ai/submit](https://www.toolworthy.ai/submit).",
            "",
            "## Citation & License",
            "",
            "- Sync scripts are MIT licensed. Dataset files (`data/pricing.csv`, `data/pricing.json`, `categories/*.md`) are free to use with attribution to **[ToolWorthy.ai](https://www.toolworthy.ai)**.",
            "",
        ]
    )

    (ROOT / "README.md").write_text("\n".join(readme), encoding="utf-8")
    print(f"Synced {len(all_rows)} unique tools across {len(CATEGORIES)} categories ({today}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
