"""Exercise review synchronization against small released GT archives."""

import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/sync_review_gt.py"
PREFIX = "window.REVIEW_DATA = "
PAGE_ID = "04_business/01_contract/example"


class SyncReviewGTTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.review_dir = self.root / "review"
        self.review_dir.mkdir()
        self.bundle = self.review_dir / "review_data.js"
        self.index = self.review_dir / "index.html"
        self.archive = self.root / "released.tar.gz"
        self.manifest_path = self.root / "latest.json"
        self.index.write_text(
            '<script src="review_data.js?v=old"></script>\n'
            '<script src="app.js?v=old"></script>\n', encoding="utf-8"
        )
        self.page = {
            "page_info": {"width": 300, "height": 400},
            "layout_dets": [
                {
                    "anno_id": 41, "category_type": "text_block",
                    "text": "Training refund paragraph",
                    "bbox": [10, 20, 100, 50],
                    "poly": [10, 22, 98, 20, 100, 48, 12, 50],
                    "quality": "manual_verified",
                },
                {
                    "anno_id": 6, "category_type": "equation_isolated",
                    "text": "obsolete equation text", "latex": r"A = \frac{P r}{1-(1+r)^{-n}}",
                    "bbox": [10, 60, 100, 90],
                    "poly": [10, 60, 100, 60, 100, 90, 10, 90],
                },
                {
                    "anno_id": 8, "category_type": "table", "text": "",
                    "html": "<table><tr><td>Balance</td></tr></table>",
                },
            ],
        }
        self.data = {
            "meta": {
                "case_count": 1, "source_case_count": 1,
                "total_items": 4, "items_with_bbox": 4,
                "items_unmatched": 0, "items_low_similarity": 1,
                "type_counts": {"title": 1, "text_block": 1, "equation_isolated": 1, "table": 1},
                "category_counts": {"04_business": 1},
                "build_token": "old", "public_review_app_cache_token": "old",
                "public_annotation_version": "puredocbench-review-v1",
                "public_annotation_version_label": "PureDocBench Review v1",
            },
            "cases": [{
                "index": 0, "page_id": PAGE_ID, "gt_rel": PAGE_ID + ".json",
                "category": "04_business", "subcategory": "01_contract",
                "html_rel": PAGE_ID + ".html", "image": "assets/images/" + PAGE_ID + ".png",
                "width": 200, "height": 200,
                "items_total": 4, "items_with_bbox": 4,
                "items_unmatched": 0, "items_low_similarity": 1,
                "annotations": [
                    {"anno_id": 41, "category_type": "title", "text": "Insurance heading",
                     "bbox": [1, 1, 20, 10], "manual_fix_token": "old-repair", "review_note": "Old note"},
                    {"anno_id": 6, "category_type": "equation_isolated", "text": "", "bbox": [10, 60, 100, 90]},
                    {"anno_id": 99, "category_type": "text_block", "text": "Deleted annotation", "bbox": [1, 100, 20, 110]},
                    {"anno_id": 8, "category_type": "table", "text": self.page["layout_dets"][2]["html"],
                     "bbox": None, "poly": None, "quality": "ok", "manual_fix_token": "old-repair",
                     "review_note": "Stale unchanged-row note", "score": 1, "method": "old-method"},
                ],
            }],
        }
        self.write_bundle()
        self.write_release()

    def write_bundle(self):
        self.bundle.write_text(PREFIX + json.dumps(self.data) + ";\n", encoding="utf-8")

    def write_release(self, entries=None):
        if entries is None:
            entries = [("gt/" + PAGE_ID + ".json", self.page)]
        with tarfile.open(self.archive, "w:gz") as archive:
            for name, page in entries:
                content = json.dumps(page).encode("utf-8")
                member = tarfile.TarInfo(name)
                member.size = len(content)
                archive.addfile(member, io.BytesIO(content))
        rows = [row for _, page in entries for row in page["layout_dets"]]
        boxed = sum(bool(row.get("bbox")) for row in rows)
        self.manifest = {
            "latest_gt_version": "2026-10-07",
            "sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
            "case_count": len(entries), "annotation_count": len(rows),
            "items_with_bbox": boxed, "items_without_bbox": len(rows) - boxed,
        }
        self.write_manifest()

    def write_manifest(self):
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")

    def run_sync(self, *extra):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.archive), str(self.manifest_path),
             "--review-dir", str(self.review_dir), *extra],
            capture_output=True, text=True, timeout=15,
        )

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def snapshot(self):
        return self.bundle.read_bytes(), self.index.read_bytes()

    def load_bundle(self):
        return json.loads(self.bundle.read_text(encoding="utf-8")[len(PREFIX):].strip().removesuffix(";"))

    def assert_rejected_without_writes(self, *extra):
        before = self.snapshot()
        result = self.run_sync(*extra)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_rebuild_uses_released_ids_geometry_and_content(self):
        self.assert_success(self.run_sync())
        data = self.load_bundle()
        case = data["cases"][0]
        self.assertEqual([row["anno_id"] for row in case["annotations"]], [41, 6, 8])
        self.assertEqual([row["index"] for row in case["annotations"]], [0, 1, 2])
        self.assertEqual((case["width"], case["height"]), (300, 400))
        self.assertEqual(case["image"], self.data["cases"][0]["image"])
        text, equation, table = case["annotations"]
        self.assertEqual(text["category_type"], "text_block")
        self.assertEqual(text["text"], "Training refund paragraph")
        self.assertEqual(text["bbox"], [10, 20, 100, 50])
        self.assertEqual(text["poly"], self.page["layout_dets"][0]["poly"])
        self.assertEqual(text["quality"], "manual_verified")
        self.assertEqual(equation["text"], self.page["layout_dets"][1]["latex"])
        self.assertEqual(table["text"], self.page["layout_dets"][2]["html"])
        self.assertEqual(table["quality"], "unmatched")
        for row in case["annotations"]:
            for stale in ("manual_fix_token", "review_note", "score", "method"):
                self.assertNotIn(stale, row)
        self.assertEqual((case["items_total"], case["items_with_bbox"], case["items_unmatched"]), (3, 2, 1))
        self.assertEqual(data["meta"]["total_items"], 3)
        self.assertEqual(data["meta"]["items_with_bbox"], 2)
        self.assertEqual(data["meta"]["items_unmatched"], 1)
        self.assertEqual(data["meta"]["type_counts"], {"text_block": 1, "equation_isolated": 1, "table": 1})
        self.assertEqual(data["meta"]["gt_revision"], "2026-10-07")
        self.assertEqual(data["meta"]["gt_archive_sha256"], self.manifest["sha256"])
        self.assertNotEqual(data["meta"]["build_token"], "old")
        self.assertEqual(data["meta"]["public_annotation_version"], "puredocbench-review-v1")
        self.assertIn("review_data.js?v=" + data["meta"]["public_review_app_cache_token"], self.index.read_text())

    def test_check_is_read_only_and_sync_is_idempotent(self):
        self.assert_rejected_without_writes("--check")
        self.assert_success(self.run_sync())
        synchronized = self.snapshot()
        self.assert_success(self.run_sync("--check"))
        self.assertEqual(self.snapshot(), synchronized)
        self.assert_success(self.run_sync())
        self.assertEqual(self.snapshot(), synchronized)
        self.index.write_text(self.index.read_text().replace("review_data.js?v=", "review_data.js?v=stale_"))
        self.assert_rejected_without_writes("--check")

    def test_changed_archive_isolates_drafts_even_with_same_release_label(self):
        self.assert_success(self.run_sync())
        previous_token = self.load_bundle()["meta"]["build_token"]
        self.page["layout_dets"][0]["text"] = "Revised training refund paragraph"
        self.write_release()
        self.assert_success(self.run_sync())
        current = self.load_bundle()["meta"]
        self.assertEqual(current["gt_revision"], "2026-10-07")
        self.assertNotEqual(current["build_token"], previous_token)

    def test_bad_checksum_is_rejected_before_writing(self):
        self.manifest["sha256"] = "0" * 64
        self.write_manifest()
        self.assert_rejected_without_writes()

    def test_incorrect_manifest_counts_are_rejected_before_writing(self):
        original = self.manifest.copy()
        for field in ("case_count", "annotation_count", "items_with_bbox", "items_without_bbox"):
            with self.subTest(field=field):
                self.manifest = original.copy()
                self.manifest[field] += 1
                self.write_manifest()
                self.assert_rejected_without_writes()

    def test_duplicate_review_page_identity_is_rejected(self):
        for duplicate_field in ("page_id", "gt_rel"):
            with self.subTest(field=duplicate_field):
                self.data["cases"] = self.data["cases"][:1]
                second = copy.deepcopy(self.data["cases"][0])
                second.update(index=1, page_id=PAGE_ID + "_second", gt_rel=PAGE_ID + "_second.json")
                second[duplicate_field] = self.data["cases"][0][duplicate_field]
                self.data["cases"].append(second)
                self.data["meta"]["case_count"] = 2
                self.write_bundle()
                entries = [("gt/" + case["gt_rel"], self.page) for case in self.data["cases"]]
                # A unique archive lets the duplicate review identity trigger validation.
                entries[1] = ("gt/" + PAGE_ID + "_second.json", self.page)
                self.write_release(entries)
                self.assert_rejected_without_writes()

    def test_duplicate_annotation_id_cannot_alias_in_browser(self):
        duplicate = copy.deepcopy(self.page["layout_dets"][0])
        duplicate["anno_id"] = "41"
        self.page["layout_dets"].append(duplicate)
        self.write_release()
        self.assert_rejected_without_writes()

    def test_missing_or_duplicate_archive_pages_are_rejected(self):
        for entries in (
            [("gt/another_page.json", self.page)],
            [("gt/" + PAGE_ID + ".json", self.page)] * 2,
        ):
            with self.subTest(names=[name for name, _ in entries]):
                self.write_release(entries)
                self.assert_rejected_without_writes()

    def test_malformed_bbox_is_rejected_before_writing(self):
        for bbox in ([0, 0, 0, 10], [0, 0, 10], [0, "bad", 10, 10], [0, 0, float("inf"), 10]):
            with self.subTest(bbox=bbox):
                self.page["layout_dets"][0]["bbox"] = bbox
                self.write_release()
                self.assert_rejected_without_writes()


if __name__ == "__main__":
    unittest.main()
