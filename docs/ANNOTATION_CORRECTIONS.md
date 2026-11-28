# PureDocBench GT Annotation Corrections

This page defines the correction workflow for PureDocBench GT annotations.

## Stable Public Identifiers

- GT archive alias: `puredocbench-gt-latest`
- Review UI version: `puredocbench-review-v1`
- Exact GT revision: [Hugging Face `gt/latest.json`](https://huggingface.co/datasets/zhihengli-casia/puredocbench/blob/main/gt/latest.json)

Dates are retained in revision metadata and the changelog for provenance, but
they are not part of public URLs, directory examples, or display labels.

## Review App

The review app is a static HTML app for inspecting the GT annotations visually:

- Public review app: [Open GT Review App](https://zhihengli-casia.github.io/PureDocBench/review/)
- Repository file: [`review/index.html`](../review/index.html)
- GitHub issue template: [New GT annotation correction issue](https://github.com/zhihengli-casia/PureDocBench/issues/new?template=annotation_error.yml)

The GitHub repository does not include the full image release. For visual review, download the Hugging Face release, open the public review app, click `Load Images`, and select the extracted `images/clean` folder. The app uses `review_data.js` as a compact inspection view of the GT annotations.

Local launch:

```bash
mkdir -p review/assets
ln -s /path/to/puredocbench/images/clean review/assets/images
python3 -m http.server 8767 --directory review
```

Open:

```text
http://127.0.0.1:8767/index.html
```

Static app URL:

```text
https://zhihengli-casia.github.io/PureDocBench/review/
```

## Correction Flow

1. Open the review app with the current public release version.
2. Find the case with a visible annotation problem.
3. For an existing bbox error, drag or resize the box in the app.
4. For missing annotations, wrong type, duplicate boxes, or reading-order issues, write a case-level correction note.
5. Mark uncertain or problematic items as `Problem` or `Unsure`.
6. Click `Export Correction Patch`.
7. Submit the exported JSON in a GitHub issue or pull request.

The GitHub issue form accepts either English or Chinese. If you cannot export a patch, describe the problem and attach a screenshot.

Accepted corrections are verified against the clean image and source HTML before the next GT release.

## Patch Format

The review app exports this schema:

```json
{
  "schema_version": "puredocbench-annotation-correction-patch-v1",
  "base_annotation_version": "puredocbench-review-v1",
  "summary": {
    "case_count": 1,
    "bbox_update_count": 1,
    "annotation_flag_count": 0,
    "case_note_count": 0,
    "added_annotations": 0,
    "removed_annotations": 0
  },
  "cases": [
    {
      "case_id": "01_academic/01_journal_paper/example",
      "changes": [
        {
          "op": "update_bbox",
          "anno_id": 6,
          "index": 6,
          "type": "text_block",
          "old_bbox": [192, 520, 2294, 726],
          "new_bbox": [197, 519, 2290, 918],
          "note": "Summary block was truncated."
        }
      ]
    }
  ]
}
```

For missing or duplicate annotations, use the case-level correction note. Maintainers will convert accepted notes into explicit `add_annotation`, `delete_annotation`, `update_type`, `update_text`, or `update_reading_order` changes in the next release log.

Exports also include `base_gt_revision` and `base_gt_archive_sha256` to identify the exact released GT underlying the correction. Maintainers should verify both fields before applying a patch. Exports made by earlier app versions require checking against their original GT before porting a correction to the current release.

## Refresh the review app after a GT release

Download `gt/puredocbench_gt_latest.tar.gz` and `gt/latest.json` from the same Hugging Face commit revision. From the repository root, run:

```bash
python3 scripts/sync_review_gt.py /path/to/puredocbench_gt_latest.tar.gz /path/to/latest.json
python3 scripts/sync_review_gt.py /path/to/puredocbench_gt_latest.tar.gz /path/to/latest.json --check
```

The script checks the archive SHA-256, page list, unique page and annotation IDs, bounding boxes, and release counts before updating any files. It rebuilds the displayed annotations from the released GT, including LaTeX for equations, and updates the data cache key. Matching-quality fields come from the release; boxed annotations without this metadata are shown as `unassessed`.

Commit the regenerated `review/review_data.js` and `review/index.html`. Hover over the stable release label in the app to see the GT revision and SHA-256. Browser drafts are keyed by the archive digest: earlier drafts remain in their original storage and are kept separate from corrections to the current GT. The synchronization approach was contributed by [yucheng-du in issue #11](https://github.com/zhihengli-casia/PureDocBench/issues/11).

## Maintainer Release Flow

Accepted corrections are recorded with their original GT revision, before/after geometry, and source verification. The [2026-11-28 release record](gt_corrections/2026-11-28_issue12.json) contains the eight corrections reported in [issue #12](https://github.com/zhihengli-casia/PureDocBench/issues/12), verified against the original clean images and HTML. Exact release metadata and historical archives are linked from the [GT release notes](https://huggingface.co/datasets/zhihengli-casia/puredocbench/blob/main/gt/README.md).

1. Review correction patches visually.
2. Apply accepted patches to `review_data.json`.
3. Update `review_data.js`, `index.html` cache tags, and `GT_REPAIR_LOG.md`.
4. Generate cover/outline previews for changed cases.
5. Run validation.
6. Package the HF release:

```bash
python scripts/package_hf_gt_release.py \
  --review-dir review \
  --out-root dist/hf_gt \
  --write-latest
```

7. Upload the generated package to Hugging Face:

```bash
huggingface-cli upload zhihengli-casia/puredocbench \
  dist/hf_gt/puredocbench-gt-v1 \
  gt/versions/puredocbench-gt-v1 \
  --repo-type dataset \
  --commit-message "Add GT puredocbench-gt-v1"

huggingface-cli upload zhihengli-casia/puredocbench \
  dist/hf_gt/latest \
  gt/latest \
  --repo-type dataset \
  --commit-message "Update latest GT manifest"
```

8. After publishing the GT archive and its `gt/latest.json`, refresh and commit the public review app using the commands above.
