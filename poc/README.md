# SEKR PoC Dataset

Network-automation–style knowledge samples for architecture validation and retrieval benchmarks.

## Layout

```
poc/
  dataset/           # Canonical knowledge records (JSON, one file per id)
  ground-truth/      # Expected answers for questions.yaml
  questions.yaml     # Retrieval / Q&A / relationship probes
  benchmark-config.yaml
  results/           # Benchmark run outputs (gitignored content ok)
```

## Dataset (8 records)

| ID | Type | Status | Tier | Role |
|----|------|--------|------|------|
| ADR-0042 | ADR | ACCEPTED | 1 | Transaction strategy (authoritative) |
| DES-0018 | DESIGN | ACCEPTED | 1 | CLI error classification |
| IMP-0024 | IMPLEMENTATION | IMPLEMENTED | 1 | Transaction executor |
| TST-0031 | TEST | VERIFIED | 1 | Rollback integration test |
| REQ-0107 | REQUIREMENT | ACCEPTED | 1 | Port ops must be transactional |
| DES-0022 | DESIGN | ACCEPTED | 1 | NC017 firewall intent payload |
| ADR-0010 | ADR | SUPERSEDED | 2 | Legacy direct-CLI (must not leak as Tier-1) |
| ADR-0099 | ADR | PROPOSED | 3 | Candidate pre-check ADR (no auto-promote) |

## Load into Canonical Store

```bash
python -m scripts.load_poc_dataset
# optional:
python -m scripts.load_poc_dataset --db /tmp/sekr_poc.db --publish
```

## Design checks encoded in questions

- Tier-1 only answers for production policy questions
- SUPERSEDED records not treated as authoritative
- PROPOSED candidates not auto-promoted
- Multi-hop: REQ → ADR → TEST
