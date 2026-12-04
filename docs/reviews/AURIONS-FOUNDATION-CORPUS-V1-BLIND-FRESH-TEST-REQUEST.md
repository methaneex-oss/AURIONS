# Blind Fresh Tester Request — AURIONS Foundation Corpus v1 Infrastructure

**Role requested:** Blind Fresh Tester  
**Repository:** `methaneex-oss/AURIONS`  
**Exact implementation under test:** `9009d612dd8b227247a32e7ddb6932f16e138d91`  
**Comparison/base reference:** `b1dc97bc010867d2645560350ee95459fe41ed4a`  
**Scope:** Runtime behavior of the Foundation Corpus v1 record validator, JSONL/Parquet serializers, admission-bound exporters and related existing admission/training regressions.

## 1. Blindness and independence

Before beginning, freshly retrieve and read:
- `docs/governance/PROJECT-DIRECTORSHIP-AND-TEAM-OPERATING-STANDARD.md`
- `docs/governance/BUILDER-OPERATING-PROTOCOL.md`
- `docs/governance/CANONICAL-PROJECT-ROLE-NAMES.md`

Record the exact document revisions read and confirm the **Blind Fresh Tester** role. Do not read the Project Builder self-review, implementation checkpoint, prior test reports, or CI conclusions until your independent test plan, execution evidence and initial verdict have been preserved.

Inspect the implementation and derive an independent behavioral test plan before reading the builder-authored test file. Preserve that plan, then inspect existing tests only to identify additional coverage—not as a substitute for your own tests. Do not assume a builder-authored test is sufficient. Do not change source code, tests, branches or workflow configuration during the blind test.

## 2. Exact revision

Checkout and test exactly:

`9009d612dd8b227247a32e7ddb6932f16e138d91`

The implementation is on `impl/experience-continuity`. Do not test a later moving branch head and attribute the result to this SHA. Record the full commit SHA used for every test execution.

## 3. Behavioral test plan

### A. Record schema and validator

Verify:
- A valid English knowledge, instruction, reasoning, experience and feedback record can be validated where its required fields are present.
- Unknown fields, missing required fields, unsupported record types, non-English v1 records, invalid IDs, oversized text and invalid domain tags are rejected.
- Source artifact URI must bind to the exact source-content SHA-256.
- MD-16 source-origin object must have the canonical acquisition method, origin reference and timezone-qualified timestamp fields.
- Malformed timestamps, missing timezone, invalid licence digest, invalid authorization UUID, invalid authorization-record digest, missing owner-decision reference and malformed transformation lineage are rejected.
- Sensitivity values other than public level zero are rejected.
- Invalid quality states, NaN/infinite/out-of-range scores and approved records without review references are rejected.
- Train/validation/held-out labels accept only the documented values.

Validate the published JSON Schema as Draft 2020-12 and check it against positive and negative records. Test that schema field sets do not drift from the runtime validator.

### B. JSONL

Verify:
- Deterministic canonical serialization and successful round-trip.
- Invalid UTF-8, malformed JSON, duplicate JSON object keys, duplicate record IDs, blank lines, unknown fields and oversized lines fail closed.
- Invalid input does not replace an existing destination file.
- Output digest, byte count and split counts match the actual file.
- Iterator behavior does not silently skip malformed records.

### C. Parquet

Install the optional test dependency `pyarrow==21.0.0` and run the actual Parquet path; do not treat a missing-dependency error as Parquet verification.

Verify:
- JSONL and Parquet preserve equivalent record values.
- Multi-batch writing works when optional fields are null in the first batch and populated in later batches.
- Nested source-origin, rights and transformation-lineage values round-trip.
- Schema-version metadata is present and required by the reader.
- Duplicate record IDs and invalid records are rejected.
- Empty datasets are rejected.
- Failed writes do not replace an existing destination.
- Bounded batch-size validation is enforced.
- The optional dependency remains lazy; JSONL operation must still work without PyArrow.

### D. Admission-bound export

Use controlled fixtures and the existing admission API. Verify admitted export rejects:
- An admission result for any training purpose other than `foundation_pretraining`.
- Empty or duplicate source admission records.
- A record whose source is absent from the admission result.
- Mismatched source content digest or artifact reference.
- Mismatched exact MD-16 source-origin object.
- Mismatched licence/terms reference or digest.
- Mismatched authorization ID/digest or owner decision reference.
- Mismatched transformation lineage.
- Pending or rejected quality review.
- Non-public sensitivity.
- Missing split assignment or any empty required split.
- The same source identity or identical source-content digest across different splits.
- Duplicate record IDs.

Confirm failure leaves no promoted destination artifact and does not create or alter an admission manifest.

### E. Existing admission and training regressions

Run the relevant existing tests for:
- Sealed-manifest admission.
- Owner/source authorization, purpose and scope.
- Licence/terms digest binding.
- Approval, expiry and revocation behavior.
- Private-data authorization behavior for non-foundation purposes.
- Foundation-pretraining public-only behavior.
- Artifact digest verification.
- Training checkpoint lineage and quarantined-candidate status.
- Existing provider/model/inference tests affected by the workflow changes.

Do not run real-corpus training or activate a model. Only the repository's controlled synthetic fixtures are permitted.

### F. Failure and resource behavior

Test malformed and adversarial inputs:
- Wrong Python types, booleans in integer fields, nested arrays/objects where strings are required.
- Very long strings and tags.
- Duplicate IDs late in a stream.
- Invalid record late in a stream after valid records have already been written to a temporary file.
- Failure during Parquet multi-batch writing.
- Existing destination preservation after failures.
- Repeated iterator reads and empty files.
- Timestamp offsets and malformed timezone values.

Identify any hangs, unbounded memory use, incorrect exception leakage or partial-file promotion.

## 4. Execution commands

Use the repository's documented test environment and exact revision. The CI-equivalent dataset dependencies include:

```sh
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.10.0
python -m pip install numpy==2.2.6 pytest==9.0.2 jsonschema[format]==4.26.0 pyarrow==21.0.0
PYTHONPATH=ml/python python -m pytest -q ml/python/tests/test_dataset_records.py
PYTHONPATH=ml/python python -m pytest -q ml/python/tests/test_admission.py ml/python/tests/test_admission_persistence.py
PYTHONPATH=ml/python python -m pytest -q ml/python/tests
```

Also run the existing C++ Core matrix or at minimum configure/build/CTest where the environment permits. Record exact commands, environment/tool versions, exit codes, test counts and failures. If any dependency cannot be installed or any test cannot run, report BLOCKED for that coverage rather than PASS.

## 5. Required report

Create a distinct Blind Fresh Tester report under `docs/reviews/` with:
- Exact commit SHA tested.
- Fresh governance revisions read.
- Independent test plan and environment.
- Exact commands and test counts.
- PASS/FAIL/BLOCKED result for each section.
- Reproducible failure evidence and affected paths.
- Coverage gaps and tests not run.
- Overall verdict: PASS, PASS WITH DOCUMENTED NON-BLOCKING LIMITATIONS, FAIL or BLOCKED.

Do not modify code or repair failures. Preserve the blind report before reading the Project Builder's report or comparing it with builder test evidence.

## 6. Scope boundary

This task tests dataset infrastructure only. It does not authorize or verify:
- Source discovery/acquisition.
- Legal interpretation or approval of real licences.
- PII/sensitive-content scanning.
- Real-corpus admission or training.
- Model capability claims or activation.
- Android/Termux deployment.
- Autonomous cognitive learning.

A passing test result must not be represented as proof that AURIONS Foundation Corpus v1 is populated or complete.


---

## Addendum — follow-on source/candidate blind test assignment

This addendum supersedes the earlier exact-head requirement for the follow-on slice. Test exact revision \`b42a1dbfd7e4f112d1ff6d95381b95d0ce77b4a3\`.

Candidate artifact: [workflow 47406936047](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936047), artifact ID \`15879778939\`. Fresh-run the pinned OASST1 staging and unified candidate-package workflows, then download and inspect the artifact.

Verify source/licence evidence digests and tampering failures; deterministic conversions; raw contributor/user/model/message/tree ID and synthetic-message exclusion; OASST tree-disjoint splits; global candidate ID uniqueness; phone detector behavior on formatted phone numbers and arithmetic; candidate split counts; all quality reports; and AdmissionResult binding cannot create authorization or bypass sealed-manifest admission.

The artifact reports 12,118 candidates (10,007/268/1,843), 23 within-corpus near-duplicate pairs, one phone-like flag and 1,850 short records. The separate cross-split report detects zero exact/near pairs but marks coverage incomplete because short records are excluded. Independently verify these results and inspect the actual flagged records.

Read governance and Blind Fresh Tester rules. Preserve an independent test plan before reading Builder self-review, source reports or CI conclusions. Do not modify source code. Save exact commands, hashes, artifact references, outputs and verdict in a separate review artifact.

Latest CI: candidate [47406936047](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936047) SUCCESS; baseline [47406936084](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936084) SUCCESS (140 passed / 18 subtests; provider 19 / 18); C++ Core [47406936229](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936229) SUCCESS (CTest 13/13).

No source approval, dataset admission, real-corpus training, model activation or merge is authorized by this test request.


---

## Addendum — renderer blind-test scope at current exact head

Test exact revision \`bdc8631e625b885c2e1483598d88ac3884e69955\`. Add \`training_text_renderer.py\` and \`test_training_text_renderer.py\` to the independent test scope.

Verify deterministic bytes and SHA-256; approved/public/original-source enforcement; type-specific instruction/reasoning/experience/feedback requirements; held-out reasoning without gold labels; metadata omission; all-three-splits requirements; global duplicate IDs; source-ref/content-digest split isolation; and no promotion of invalid records. Verify that the renderer only prepares artifacts and cannot create admission, authorization or seals. Confirm the later manifest must bind each rendered artifact into derived-artifact and source transformation lineage.

Exact-head CI: baseline [47407907441](https://github.com/methaneex-oss/AURIONS/actions/runs/47407907441) SUCCESS (150 Python tests, 18 subtests; provider 19 tests, 18 subtests); C++ Core [47407907351](https://github.com/methaneex-oss/AURIONS/actions/runs/47407907351) SUCCESS (13/13 CTest).


---

## Addendum — content-addressed renderer storage blind tests

At exact revision \`3c9ba4fb817c780054e4b5ba8a1175810638d520\`, independently test \`store_rendered_training_splits\`: missing/extra splits, altered content digest, incorrect split identity, zero records, artifact-store round-trip, returned SHA-256 and byte size. Confirm it does not register a manifest or bypass source lineage/admission.

Exact-head CI: baseline [47408730575](https://github.com/methaneex-oss/AURIONS/actions/runs/47408730575) SUCCESS (151 passed / 18 subtests; provider 19 / 18); C++ Core [47408730621](https://github.com/methaneex-oss/AURIONS/actions/runs/47408730621) SUCCESS (CTest 13/13).
