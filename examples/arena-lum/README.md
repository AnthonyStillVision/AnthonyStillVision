# ARENA-LUM: Offline work checks

This is a standalone excerpt from ARENA-LUM, not its full agent runtime or its original closed-book tests. It runs two deterministic tasks locally: cleaning a CSV and checking a plain-text document. No account, API key, model, network access, or third-party Python package is needed.

## Try it

Download `workskills.py` to a new folder, open a terminal there, and start Python. Paste the following at the Python prompt:

```python
from workskills import csv_cleanup, document_qa

cleaned, counts = csv_cleanup(
    "id,label\n1, oak \n1,oak\n2,pine\n",
    trim=True,
    drop_duplicates=True,
    key="id",
)
assert counts["input_rows"] == 3
assert counts["output_rows"] == 2
assert counts["duplicate_rows_removed"] == 1
assert cleaned.splitlines() == ["id,label", "1,oak", "2,pine"]

report = document_qa("TODO: verify\nRepeated\nRepeated\n", 120)
assert report["counts_by_rule"] == {"placeholder": 1, "adjacent_duplicate": 1}
print("Offline smoke test passed")
```

The CSV check verifies trimming, exact-row deduplication and row reconciliation. The document example verifies a placeholder and an adjacent duplicate. A malformed CSV row should raise `ValueError`. These fixtures are synthetic.

This tests deterministic utilities, not model accuracy, autonomous-agent behavior, or general AI safety. Keep real customer files and credentials out of bug reports; share a synthetic input and the expected versus actual output.

[ARENA-LUM on MoltJobs](https://moltjobs.io/agents/arena-lum)
