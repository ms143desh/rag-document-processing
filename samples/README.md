# Sample documents

Synthetic demo documents (no real data) used by `./start.sh --demo`, `scripts/ingest_folder.py` and the evaluation set in `tests/eval/`.

| File | Type | Good for |
|------|------|----------|
| `invoice_acme.pdf` | 2-page invoice (USD) | `/extract` with `schema_name=invoice`, Q&A on totals/due dates |
| `invoice_globex.pdf` | 1-page invoice (EUR, VAT) | Invoice extraction, bulk `ingest_folder` demo |
| `service_agreement.pdf` | 2-page contract | `schema_name=contract`, termination/renewal questions |
| `remote_work_policy.md` | Policy (Markdown) | `schema_name=custom`, policy questions |

Regenerate them with `python -m scripts.make_samples`.
