# External annotation of the test split: record before the test run

Recorded 2026-11-27 20:42 (US Eastern), before the system was frozen and before the one test run
(`docs/eval/final_check_method.md` section 1, step 3).

- Annotator: Codex (OpenAI), one pass, working in a folder that held only the pack
  (`<external annotation folder>/`). The pack was written by
  `scratch/final/final_check.py pack --split test`, run by the project owner.
- Answers file: `answers.csv` in that folder.
- SHA-256 of `answers.csv`: `889082b5fd00dbf03accf5b11ba9ffa4a4016c193eb4c577195e597910dfc612`
- Format self-check by the annotator (counts only): 508 rows, 380 items, 77 items marked not sure, 0 rows fixed.
- Not imported, and not read by the developers. Import only after the manifest of the test run is committed; at
  import, check that the SHA-256 above still matches.

Commit this file before the test run.
