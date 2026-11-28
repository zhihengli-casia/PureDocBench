#!/usr/bin/env python3
"""Rebuild the review app from a released GT archive and its latest.json.

Based on the synchronization approach contributed by yucheng-du in issue #11.
The released GT is the source of annotation content and matching metadata.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import tarfile


PREFIX = "window.REVIEW_DATA = "


def read_archive(path):
    pages = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            if not member.isfile() or not member.name.startswith("gt/") or not member.name.endswith(".json"):
                continue
            name = member.name.removeprefix("gt/")
            if name in pages:
                raise ValueError(f"Duplicate annotation file: {name}")
            with archive.extractfile(member) as handle:
                pages[name] = json.load(handle)
    return pages


def display_text(annotation):
    if annotation["category_type"] == "equation_isolated":
        return annotation.get("latex") or annotation.get("text") or ""
    return annotation.get("text") or annotation.get("html") or ""


def valid_bbox(bbox):
    return (
        isinstance(bbox, list)
        and len(bbox) == 4
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in bbox)
        and bbox[2] > bbox[0]
        and bbox[3] > bbox[1]
    )


def review_annotation(index, item):
    text = display_text(item)
    bbox = item.get("bbox")
    if bbox is not None and not valid_bbox(bbox):
        raise ValueError(f"Invalid bbox for annotation {item['anno_id']}: {bbox}")
    quality = item.get("quality") or item.get("match_quality") or "unassessed"
    result = {
        "index": index,
        "anno_id": item["anno_id"],
        "category_type": item["category_type"],
        "text": text,
        "preview": " ".join(text.split())[:220],
        "bbox": bbox,
        "poly": item.get("poly"),
        "quality": quality if bbox is not None else "unmatched",
    }
    # Never inherit review notes, fixes, or matching scores from the old bundle.
    for key in ("method", "score", "match_quality", "match_score", "match_method", "similarity_score"):
        if item.get(key) is not None:
            result[key] = item[key]
    return result


def update(data, pages, release, digest):
    cases = data["cases"]
    for key in ("gt_rel", "page_id"):
        if len({case[key] for case in cases}) != len(cases):
            raise ValueError(f"Duplicate review {key}")
    if len(cases) != release["case_count"] or {case["gt_rel"] for case in cases} != set(pages):
        raise ValueError("Release and review page sets differ")
    all_types = Counter()
    total = n_box = n_low = 0
    for index, case in enumerate(cases):
        if case["gt_rel"] != case["page_id"] + ".json":
            raise ValueError(f"Review page ID differs from GT path: {case['page_id']}")
        page = pages[case["gt_rel"]]
        info = page["page_info"]
        annotations = page["layout_dets"]
        # Browser keys stringify anno_id, so integer 1 and string "1" collide.
        ids = [item["anno_id"] for item in annotations]
        if any(not isinstance(value, (int, str)) or isinstance(value, bool) or value == "" for value in ids):
            raise ValueError(f"Invalid anno_id in {case['gt_rel']}")
        if len({str(value) for value in ids}) != len(ids):
            raise ValueError(f"Duplicate release anno_id in {case['gt_rel']}")
        rows = [review_annotation(i, item) for i, item in enumerate(annotations)]
        boxed = sum(row["bbox"] is not None for row in rows)
        low = sum(row["quality"] == "low_similarity" for row in rows)
        case.update(index=index, width=info["width"], height=info["height"], annotations=rows,
                    items_total=len(rows), items_with_bbox=boxed,
                    items_unmatched=len(rows) - boxed, items_low_similarity=low)
        total += len(rows)
        n_box += boxed
        n_low += low
        all_types.update(row["category_type"] for row in rows)
    if (total, n_box) != (release["annotation_count"], release["items_with_bbox"]):
        raise ValueError("Counts differ from release manifest")
    if "items_without_bbox" in release and total - n_box != release["items_without_bbox"]:
        raise ValueError("Unboxed count differs from release manifest")
    data["meta"].update(
        case_count=len(cases), total_items=total, items_with_bbox=n_box,
        items_unmatched=total - n_box, items_low_similarity=n_low,
        type_counts=dict(sorted(all_types.items())),
        gt_revision=release["latest_gt_version"], gt_archive_sha256=digest,
        build_token="puredocbench-review-v1-" + digest,
        public_review_app_cache_token="gt_" + digest[:16],
    )
    return data


def save(path, content):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="gt/puredocbench_gt_latest.tar.gz")
    parser.add_argument("release", type=Path, help="gt/latest.json from the same dataset revision")
    parser.add_argument("--review-dir", type=Path, default=Path(__file__).resolve().parents[1] / "review")
    parser.add_argument("--check", action="store_true", help="Fail if the review bundle needs regeneration; write nothing")
    args = parser.parse_args()
    release = json.loads(args.release.read_text(encoding="utf-8"))
    hasher = sha256()
    with args.archive.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    digest = hasher.hexdigest()
    if digest != release["sha256"]:
        raise ValueError("GT archive checksum differs from the release metadata")
    bundle = args.review_dir / "review_data.js"
    index = args.review_dir / "index.html"
    current = bundle.read_text(encoding="utf-8").strip()
    if not current.startswith(PREFIX):
        raise ValueError("Unrecognized review bundle")
    data = json.loads(current[len(PREFIX):].removesuffix(";"))
    updated = update(data, read_archive(args.archive), release, digest)
    html, count = re.subn(r"(?<=review_data\.js\?v=)[A-Za-z0-9_-]+",
                          updated["meta"]["public_review_app_cache_token"], index.read_text(encoding="utf-8"))
    if count != 1:
        raise ValueError("Expected one review_data.js cache key in index.html")
    outputs = {
        bundle: (PREFIX + json.dumps(updated, ensure_ascii=False, separators=(",", ":")) + ";\n").encode("utf-8"),
        index: html.encode("utf-8"),
    }
    if args.check:
        if any(path.read_bytes() != content for path, content in outputs.items()):
            raise ValueError("Review bundle is out of date; rerun without --check")
    else:
        for path, content in outputs.items():
            save(path, content)
    print(f"{len(updated['cases'])} pages, {updated['meta']['total_items']} annotations, GT {release['latest_gt_version']}")


if __name__ == "__main__":
    main()
