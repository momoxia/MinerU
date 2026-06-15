#!/usr/bin/env python3
"""MinerU 3.1.5 regression test: layout.pdf numbering ↔ content_list.id.

API mode does not expose layout.pdf, so this script replicates the
`draw_bbox.layout_bbox_list` expansion rule from `mineru/utils/draw_bbox.py`
against the API-returned middle.json. The expected per-page slot sequence
is then compared to the numeric IDs in content_list.json.

This proves the two generators (`draw_bbox.layout_bbox_list` for layout.pdf
numbering, `make_page_to_content_list` for content_list IDs) agree, which is
the headline guarantee of this fork.

Usage examples:
    python check_layout_alignment.py --health-only
    python check_layout_alignment.py --sample demo1.pdf --backend hybrid-auto-engine
    python check_layout_alignment.py --save-artifacts ./_artifacts/
"""

import argparse
import io
import json
import os
import sys
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import requests


# Block-type constants — kept in sync with mineru/utils/enum_class.py.
# Single-slot block types: each block consumes one layout slot.
SINGLE_SLOT_TYPES = {
    "text", "ref_text", "abstract",
    "title",
    "interline_equation",
    "list", "index",
    "seal",
}
# Composite block types: iterate block["blocks"], skip cross_page sub-blocks.
COMPOSITE_TYPES = {"image", "table", "chart", "code"}
CROSS_PAGE_FLAG = "cross_page"

# Map expected slot source → expected ContentType in content_list.json entry.
# Body sub-types collapse to the parent composite type (handled by
# para_to_standard_format_v2 when passed the parent block).
SLOT_TO_CONTENT_TYPE = {
    "text": {"text"},
    "ref_text": {"text"},
    "abstract": {"text"},
    "title": {"text"},
    "interline_equation": {"equation"},
    "list": {"text"},
    "index": {"text"},
    "seal": {"text", "image", "seal"},
    "image/image_body": {"image"},
    "image/image_caption": {"text"},
    "image/image_footnote": {"text"},
    "table/table_body": {"table"},
    "table/table_caption": {"text"},
    "table/table_footnote": {"text"},
    "chart/chart_body": {"chart"},
    "chart/chart_caption": {"text"},
    "chart/chart_footnote": {"text"},
    "code/code_body": {"code"},
    "code/code_caption": {"text"},
    "code/code_footnote": {"text"},
}

OFFICE_SUFFIXES = {".docx", ".pptx", ".xlsx"}

REPO_ROOT = Path(__file__).resolve().parents[2]

SAMPLES = {
    "demo1.pdf":      REPO_ROOT / "demo" / "pdfs" / "demo1.pdf",
    "demo2.pdf":      REPO_ROOT / "demo" / "pdfs" / "demo2.pdf",
    "demo3.pdf":      REPO_ROOT / "demo" / "pdfs" / "demo3.pdf",
    "small_ocr.pdf":  REPO_ROOT / "demo" / "pdfs" / "small_ocr.pdf",
    "test.pdf":       REPO_ROOT / "tests" / "unittest" / "pdfs" / "test.pdf",
    "docx_01.docx":   REPO_ROOT / "demo" / "office_docs" / "docx_01.docx",
    "pptx_01.pptx":   REPO_ROOT / "demo" / "office_docs" / "pptx_01.pptx",
    "xlsx_01.xlsx":   REPO_ROOT / "demo" / "office_docs" / "xlsx_01.xlsx",
}


@dataclass
class ExpectedSlot:
    slot: int
    src: str          # "text" | "image/image_body" | ...
    bbox: list        # raw middle.json bbox (informational)


@dataclass
class CaseResult:
    sample: str
    backend: str
    parse_method: str
    status: str = "pending"          # pending | pass | fail | error | skipped
    wall_seconds: float = 0.0
    num_pages: int = 0
    total_slots: int = 0
    content_list_count: int = 0
    md_chars: int = 0
    failures: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    error: Optional[str] = None


def expand_expected_per_page(pdf_info: list) -> tuple[list[list[ExpectedSlot]], set]:
    """Replicate `mineru/utils/draw_bbox.py:draw_layout_bbox` lines 224-248.

    Returns (per_page_slots, unknown_block_types).
    Slot numbering restarts at 1 on each page — matching `j + 1` in
    `draw_bbox_with_number`.
    """
    pages: list[list[ExpectedSlot]] = []
    unknown: set = set()
    for page in pdf_info:
        slots: list[ExpectedSlot] = []
        slot_no = 1
        for block in page.get("para_blocks", []):
            btype = block.get("type")
            if btype in SINGLE_SLOT_TYPES:
                slots.append(ExpectedSlot(
                    slot=slot_no, src=btype, bbox=block.get("bbox"),
                ))
                slot_no += 1
            elif btype in COMPOSITE_TYPES:
                for sub in block.get("blocks", []):
                    if sub.get(CROSS_PAGE_FLAG, False):
                        continue
                    sub_type = sub.get("type", "?")
                    slots.append(ExpectedSlot(
                        slot=slot_no,
                        src=f"{btype}/{sub_type}",
                        bbox=sub.get("bbox"),
                    ))
                    slot_no += 1
            else:
                if btype is not None:
                    unknown.add(btype)
        pages.append(slots)
    return pages, unknown


def collect_actual_per_page(content_list: list, num_pages: int):
    """Group content_list entries by page_idx.

    Returns (numeric_per_page, dprefix_per_page) where each inner list
    preserves the order entries appear in content_list.json.
    """
    numeric: list[list[dict]] = [[] for _ in range(num_pages)]
    dprefix: list[list[dict]] = [[] for _ in range(num_pages)]
    for entry in content_list:
        pidx = entry.get("page_idx", 0)
        while pidx >= len(numeric):
            numeric.append([])
            dprefix.append([])
        cid = entry.get("id")
        if isinstance(cid, str) and cid.startswith("D"):
            dprefix[pidx].append(entry)
        else:
            numeric[pidx].append(entry)
    return numeric, dprefix


def compare_pages(expected_pages: list[list[ExpectedSlot]],
                  numeric_per_page: list[list[dict]]) -> list[str]:
    failures: list[str] = []
    if len(expected_pages) != len(numeric_per_page):
        failures.append(
            f"page count: middle.json has {len(expected_pages)}, "
            f"content_list spans {len(numeric_per_page)}"
        )
    n = min(len(expected_pages), len(numeric_per_page))
    for p in range(n):
        exp = expected_pages[p]
        act = numeric_per_page[p]
        if len(exp) != len(act):
            failures.append(
                f"page {p}: expected {len(exp)} slots from draw_bbox rule, "
                f"got {len(act)} numeric entries in content_list "
                f"(sources: {[s.src for s in exp]})"
            )
            continue
        for i, (e, a) in enumerate(zip(exp, act)):
            actual_id = a.get("id")
            if actual_id != e.slot:
                failures.append(
                    f"page {p} slot index {i}: expected id={e.slot} "
                    f"(src={e.src}), got id={actual_id} type={a.get('type')}"
                )
                break  # one detail per page is enough
            expected_types = SLOT_TO_CONTENT_TYPE.get(e.src)
            if expected_types is not None and a.get("type") not in expected_types:
                failures.append(
                    f"page {p} slot {e.slot}: src={e.src} should yield "
                    f"content type in {sorted(expected_types)}, got {a.get('type')}"
                )
                break
    return failures


def health_check(api_url: str, timeout: float = 5.0) -> dict:
    r = requests.get(f"{api_url.rstrip('/')}/health", timeout=timeout)
    r.raise_for_status()
    return r.json()


def submit_parse(api_url: str, sample_path: Path, backend: str,
                 parse_method: str, lang: str, timeout: float,
                 vlm_server_url: Optional[str] = None) -> bytes:
    url = f"{api_url.rstrip('/')}/file_parse"
    data = {
        "backend": backend,
        "parse_method": parse_method,
        "lang_list": lang,
        "return_md": "true",
        "return_content_list": "true",
        "return_middle_json": "true",
        "return_images": "false",
        "response_format_zip": "true",
    }
    # `*-http-client` backends need a server_url; harmless to send for others.
    if vlm_server_url and "-http-client" in backend:
        data["server_url"] = vlm_server_url
    with sample_path.open("rb") as fh:
        files = [("files", (sample_path.name, fh, "application/octet-stream"))]
        r = requests.post(url, data=data, files=files, timeout=timeout)
    if r.status_code != 200:
        ct = r.headers.get("content-type", "")
        body = r.json() if "json" in ct else r.text[:1500]
        raise RuntimeError(f"POST /file_parse → {r.status_code}: {body}")
    return r.content


def extract_zip(zip_bytes: bytes) -> dict[str, dict]:
    """Return {pdf_stem: {'md': str, 'middle_json': dict, 'content_list': list}}."""
    out: dict[str, dict] = {}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for name in zf.namelist():
            parts = Path(name).parts
            if len(parts) < 3:
                continue
            stem = parts[0]
            base = Path(name).name
            slot = out.setdefault(stem, {})
            if base == f"{stem}.md":
                slot["md"] = zf.read(name).decode("utf-8", errors="replace")
            elif base == f"{stem}_middle.json":
                slot["middle_json"] = json.loads(zf.read(name).decode("utf-8"))
            elif base == f"{stem}_content_list.json":
                slot["content_list"] = json.loads(zf.read(name).decode("utf-8"))
    return out


def run_case(api_url: str, sample_name: str, sample_path: Path,
             backend: str, parse_method: str, lang: str, timeout: float,
             save_dir: Optional[Path],
             vlm_server_url: Optional[str] = None) -> CaseResult:
    res = CaseResult(sample=sample_name, backend=backend, parse_method=parse_method)
    is_office = sample_path.suffix.lower() in OFFICE_SUFFIXES

    start = time.time()
    try:
        zip_bytes = submit_parse(api_url, sample_path, backend, parse_method, lang, timeout,
                                 vlm_server_url=vlm_server_url)
    except Exception as exc:
        res.status = "error"
        res.error = str(exc)[:600]
        res.wall_seconds = time.time() - start
        return res
    res.wall_seconds = time.time() - start

    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        tag = f"{sample_path.stem}__{backend}__{parse_method}.zip"
        (save_dir / tag).write_bytes(zip_bytes)

    extracted = extract_zip(zip_bytes)
    if not extracted:
        res.status = "error"
        res.error = "zip is empty or has unexpected layout"
        return res

    # Each request has a single file → one stem expected.
    for stem, data in extracted.items():
        md = data.get("md", "") or ""
        res.md_chars = len(md)
        middle_json = data.get("middle_json")
        content_list = data.get("content_list", []) or []
        res.content_list_count = len(content_list)

        if is_office:
            # Office docs: smoke only — no layout.pdf concept applies.
            if res.md_chars < 100:
                res.failures.append(f"office md too short: {res.md_chars} chars")
            if res.content_list_count < 1:
                res.failures.append("office content_list empty")
            res.status = "pass" if not res.failures else "fail"
            return res

        if middle_json is None:
            res.status = "error"
            res.error = "middle.json missing from zip"
            return res
        pdf_info = middle_json.get("pdf_info", [])
        res.num_pages = len(pdf_info)

        expected_pages, unknown = expand_expected_per_page(pdf_info)
        if unknown:
            res.warnings.append(f"unknown para_block types in middle.json: {sorted(unknown)}")
        numeric, dprefix = collect_actual_per_page(content_list, res.num_pages)
        failures = compare_pages(expected_pages, numeric)
        res.failures.extend(failures)
        res.total_slots = sum(len(p) for p in expected_pages)

        d_total = sum(len(p) for p in dprefix)
        if d_total:
            res.warnings.append(f"D-prefix entries: {d_total} (info)")
        if res.md_chars < 50:
            res.warnings.append(f"md is short: {res.md_chars} chars")

    res.status = "pass" if not res.failures else "fail"
    return res


def print_report(results: list[CaseResult], health: dict, src_version: Optional[str]) -> int:
    print()
    print(f"API version  : {health.get('version', '?')}   "
          f"protocol={health.get('protocol_version', '?')}")
    print(f"src version  : {src_version or '?'}")
    if src_version and src_version != health.get("version"):
        print(f"  WARN: source mineru/version.py ({src_version}) != live API ({health.get('version')})")
    print(f"concurrency  : max={health.get('max_concurrent_requests', '?')}  "
          f"window={health.get('processing_window_size', '?')}")
    print()
    header = (f"{'SAMPLE':<18}{'BACKEND':<22}{'METHOD':<8}"
              f"{'PAGES':<6}{'SLOTS':<7}{'WALL':<8}STATUS")
    print(header)
    print("-" * len(header))

    pass_n = fail_n = err_n = skip_n = 0
    for r in results:
        tag = {
            "pass": "PASS",
            "fail": "FAIL",
            "error": "ERR ",
            "skipped": "SKIP",
        }.get(r.status, r.status.upper())
        print(f"{r.sample:<18}{r.backend:<22}{r.parse_method:<8}"
              f"{r.num_pages:<6}{r.total_slots:<7}"
              f"{r.wall_seconds:<8.1f}{tag}")
        for w in r.warnings:
            print(f"    info: {w}")
        for f in r.failures[:5]:
            print(f"    fail: {f}")
        if r.error:
            print(f"    err : {r.error}")
        if r.status == "pass":   pass_n += 1
        elif r.status == "fail": fail_n += 1
        elif r.status == "error":err_n += 1
        elif r.status == "skipped": skip_n += 1
    print()
    print(f"TOTAL: {pass_n} pass · {fail_n} fail · {err_n} error · "
          f"{skip_n} skipped · {len(results)} cases")
    return fail_n + err_n


def parse_matrix(matrix_str: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for item in matrix_str.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            b, m = item.split(":", 1)
        else:
            b, m = item, "auto"
        out.append((b.strip(), m.strip()))
    return out


def read_src_version() -> Optional[str]:
    p = REPO_ROOT / "mineru" / "version.py"
    if not p.exists():
        return None
    for line in p.read_text().splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip("\"'")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-url",
                    default=os.getenv("MINERU_API_URL", "http://localhost:8010"))
    ap.add_argument("--sample", action="append", default=None,
                    help="Sample basename from registry (repeatable); default: all registry samples")
    ap.add_argument("--extra-file", action="append", default=None,
                    help="Absolute or relative path to an ad-hoc file (repeatable). "
                         "Suffix decides whether it's treated as PDF or office.")
    ap.add_argument("--matrix",
                    default="hybrid-auto-engine:auto,pipeline:auto",
                    help='Comma list of "backend:method" pairs')
    ap.add_argument("--office-backend", default="hybrid-auto-engine",
                    help="Backend used for office docs (single run)")
    ap.add_argument("--vlm-server-url",
                    default=os.getenv("MINERU_VLM_SERVER_URL"),
                    help='server_url for *-http-client backends '
                         '(env: MINERU_VLM_SERVER_URL)')
    ap.add_argument("--lang", default="ch",
                    help="lang_list value (default ch)")
    ap.add_argument("--timeout", type=float, default=1800.0,
                    help="Per-request timeout seconds (default 1800)")
    ap.add_argument("--save-artifacts", default=None,
                    help="Directory to dump returned zips")
    ap.add_argument("--health-only", action="store_true",
                    help="Just hit /health and exit")
    ap.add_argument("--skip-office", action="store_true",
                    help="Skip office docs (no layout assertion possible)")
    ap.add_argument("--only-office", action="store_true",
                    help="Only run office docs (smoke only)")
    args = ap.parse_args()

    print(f"health-checking {args.api_url} …")
    try:
        health = health_check(args.api_url)
    except Exception as exc:
        print(f"  ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
    print(f"  status={health.get('status')}  version={health.get('version')}  "
          f"queued={health.get('queued_tasks', 0)}  processing={health.get('processing_tasks', 0)}")
    if args.health_only:
        return

    src_ver = read_src_version()

    # `--sample` selects from the built-in registry; default to all if neither
    # `--sample` nor `--extra-file` is given.
    if args.sample or args.extra_file:
        requested = list(args.sample or [])
    else:
        requested = list(SAMPLES.keys())
    matrix = parse_matrix(args.matrix)
    save_dir = Path(args.save_artifacts).resolve() if args.save_artifacts else None

    cases: list[tuple[str, Path, str, str]] = []
    for sample_name in requested:
        if sample_name not in SAMPLES:
            print(f"  WARN: unknown sample {sample_name!r}, skipping")
            continue
        sample_path = SAMPLES[sample_name]
        if not sample_path.exists():
            print(f"  WARN: missing file {sample_path}, skipping")
            continue
        is_office = sample_path.suffix.lower() in OFFICE_SUFFIXES
        if args.skip_office and is_office:
            continue
        if args.only_office and not is_office:
            continue
        if is_office:
            cases.append((sample_name, sample_path, args.office_backend, "auto"))
        else:
            for backend, method in matrix:
                cases.append((sample_name, sample_path, backend, method))

    for extra in args.extra_file or []:
        extra_path = Path(extra).expanduser().resolve()
        if not extra_path.exists():
            print(f"  WARN: extra-file {extra_path} not found, skipping")
            continue
        is_office = extra_path.suffix.lower() in OFFICE_SUFFIXES
        if args.skip_office and is_office:
            continue
        if args.only_office and not is_office:
            continue
        display_name = extra_path.name
        if is_office:
            cases.append((display_name, extra_path, args.office_backend, "auto"))
        else:
            for backend, method in matrix:
                cases.append((display_name, extra_path, backend, method))

    if not cases:
        print("no cases to run")
        sys.exit(0)

    print(f"\nrunning {len(cases)} cases …")
    if save_dir:
        print(f"artifacts → {save_dir}")
    print()

    results: list[CaseResult] = []
    for idx, (sample_name, sample_path, backend, method) in enumerate(cases, 1):
        print(f"  [{idx}/{len(cases)}] {sample_name}  {backend}/{method} …", flush=True)
        r = run_case(
            api_url=args.api_url,
            sample_name=sample_name,
            sample_path=sample_path,
            backend=backend,
            parse_method=method,
            lang=args.lang,
            timeout=args.timeout,
            save_dir=save_dir,
            vlm_server_url=args.vlm_server_url,
        )
        results.append(r)
        tag = r.status.upper()
        print(f"      {tag}  ({r.wall_seconds:.1f}s, {r.num_pages} pages, "
              f"{r.total_slots} slots, content_list={r.content_list_count}, "
              f"md={r.md_chars} chars)")
        if r.error:
            print(f"      err: {r.error}")
        if r.failures:
            for f in r.failures[:2]:
                print(f"      fail: {f}")

    rc = print_report(results, health, src_ver)
    sys.exit(0 if rc == 0 else 1)


if __name__ == "__main__":
    main()
