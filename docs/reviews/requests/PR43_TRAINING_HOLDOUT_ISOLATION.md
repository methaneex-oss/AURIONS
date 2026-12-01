# Independent Review and Blind Fresh Test Request — Training Holdout Isolation

**Project Builder target:** `work/training-holdout-isolation-20261201`  
**Review target:** fetch the live PR head SHA and changed-file list immediately before review; this request does not freeze a historical source revision.  
**Pull request:** https://github.com/methaneex-oss/AURIONS/pull/43  
**Base:** `work/track1-model-foundation-closure-20261130`

## Scope

Review the admitted-dataset training path in:

- `ml/python/aurions_ml/training.py`
- `ml/python/tests/test_training_holdout_boundary.py`
- `ml/python/tests/test_admission_persistence.py`

## Independent Reviewer — required scrutiny

1. Confirm train and validation are the only splits opened before optimization and candidate checkpoint creation.
2. Confirm held-out artifact bytes are fetched, decoded, tokenized and evaluated only after the checkpoint has been written, read back, and lineage/quarantine-verified.
3. Confirm held-out data does not influence tokenizer fitting, optimization, validation gating, candidate creation, checkpoint payload, or activation eligibility.
4. Confirm the held-out evaluation is performed against the frozen checkpoint state and cannot mutate model weights or optimizer state.
5. Inspect exception paths, artifact digest checks, malformed/empty held-out inputs, and whether a failed post-freeze evaluation leaves only a quarantined candidate.
6. Identify any test gaps or claims that exceed the implementation.

## Blind Fresh Tester — required execution

From a fresh checkout of the exact PR head:

```bash
python -m pip install --upgrade pip
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.10.0
python -m pip install numpy==2.2.6 pytest==9.0.2
PYTHONPATH=ml/python python -m pytest -q ml/python/tests/test_provider_runtime.py
PYTHONPATH=ml/python python -m pytest -q ml/python/tests
```

Use the exact pinned CPU dependencies and Python version from `.github/workflows/workstream-validation.yml`; record the Python version and commands actually run.

Report exact commit SHA, environment, commands, test counts, failures, and logs. Do not rely on Project Builder's test assumptions or this request as a substitute for independent execution.

## Evidence boundary

No test execution or independent clearance is claimed by this request. The synthetic fixture corpus is test-only; it is not evidence of real-corpus competence. Production worker dispatch, target-device feasibility, and real licensed corpus admission remain separate gates. The candidate must remain quarantined and non-activatable.

No merge, baseline adoption, activation, or broader training acceptance is requested.
