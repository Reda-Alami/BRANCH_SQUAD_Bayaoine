# VeriClaim scientific report

Component-validated version, 11 December 2026. The integrated 60-claim Neo4j benchmark and team annotation approval are pending. The PDF must be updated after receiving the final results; no unmeasured global metrics are asserted.

## Build

Run `pdflatex -interaction=nonstopmode -halt-on-error VeriClaim_Report.tex` twice from this directory. A standard TeX Live installation with TikZ, xurl and Latin Modern is required.

`figures/` contains the supplied vector plots and selected original YOLO training/test graphics, plus three figures recreated from verified repository values. `evidence/` contains the small original training/test metadata files, not model weights or training images. Do not treat the archive as a replacement for the original project repository.

## Submission

Copy this report directory into `docs/report/` on the team's evaluation branch, commit the report files after inspection, and merge the reviewed integration branch into `BRANCH_SQUAD_Bayaoine` only after joint validation. Do not modify `main`. Preserve historical results and do not add credentials or private data.
