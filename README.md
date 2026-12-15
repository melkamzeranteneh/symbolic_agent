# Customer Service Triage Agent

A deterministic customer-service triage workflow built with Python, LangGraph,
and PeTTa's PLN rules.

## Setup

The project expects Python 3.12 or later, LangGraph, SWI-Prolog 9.3 or later,
and the prepared `PeTTa/` runtime. From the repository root:

```bash
python3 -m venv .venv
.venv/bin/pip install langgraph
```

## Run

```bash
./.venv/bin/python demo.py
./.venv/bin/python evaluate.py
./.venv/bin/python -m unittest discover -s tests -v
```

The demo prints each message's LangGraph node path, category, action, and response.
The PeTTa wrapper runs all category goals in one subprocess and returns their
strength/confidence values.

## Architecture

```text
START -> input -> triage -> {billing | technical | general | complaint | shipping}
                           |-> mixed (multiple specific category results)
                           |-> enrich -> triage (customer history, then service status)
                           |-> escalate (if message contains "urgent")
                           \-> escalate_human (empty/error PLN result)
response/mixed/escalation -> output -> feedback -> END
```

`tools/petta.py` composes the PLN prelude, rules, stored cases, and current
keyword facts, then runs the prepared `PeTTa/run.sh` executable. Goal-directed
`?` queries produce category truth values. When PLN returns exactly one specific
category it routes there; when it returns multiple specific categories, the
graph uses a mixed-issues node that retains the candidates and asks which issue
to handle first.
Generic general-information keywords do not create a mixed route when a
specific category also matches.
The fixed-workflow comparison function remains `baseline.classify`. Unlike the
fixed baseline's general fallback, the graph escalates when PLN has no evidence.

## Enrichment and replanning

The graph allows two enrichment attempts. It checks mock customer history first
and service status second, then reruns PLN triage with returned keyword facts.
If both lookups provide no evidence, strategy 3 adds lower-weight synonym
rules. Every selected tool, result status, retry, and strategy is recorded in
the graph trace. `run(message, force_tool_failure=True)` injects lookup errors
for exercising the retry and human-escalation path. This mock setup is
deterministic and does not access real customer or service systems.

## Confirmed-case memory

The feedback node appends MeTTa data atoms to `kb/cases.metta` only when the
caller supplies a confirmed label, for example
`run(message, confirmed_category="billing")`. Routine runs do not write to the
knowledge base. Case IDs are deduplicated under a file lock, and
`CaseMemory.find_by_keyword("refund")` uses a PeTTa `match` query to retrieve
stored case IDs.

## Checkpoint and resume

`run_with_checkpoint_resume(message, thread_id=..., pause_after=...)` uses
LangGraph's in-memory checkpointer. It injects a one-shot failure immediately
after the selected node, reads the saved state, and resumes the same thread; the
demo fails after billing and continues through output and feedback. The
in-memory saver is for demonstration and does not persist across process
restarts.

## Evaluation

Run `./.venv/bin/python evaluate.py` to compare both classifiers on the same
27 manually labeled inquiries. The set covers clear, ambiguous, contradictory,
no-evidence, urgent, and unseen phrasing cases. The report includes exact and
acceptable-label accuracy for ambiguity, fallback behavior, average graph
steps, a forced lookup-failure probe, and a before/after synonym-rule example.

Latest run on this development set:

| Metric | Fixed workflow | Agent |
|---|---:|---:|
| Overall exact accuracy | 17/27 (63.0%) | 27/27 (100.0%) |
| Clear-case accuracy | 15/15 (100.0%) | 15/15 (100.0%) |
| Ambiguous exact accuracy | 0/2 (0.0%) | 2/2 (100.0%) |
| Ambiguous acceptable accuracy | 2/2 (100.0%) | 2/2 (100.0%) |
| Contradictory acceptable accuracy | 3/3 (100.0%) | 3/3 (100.0%) |
| Average steps per inquiry | 1.0 | 6.48 |

These are deterministic, hand-authored development examples—not a
representative customer dataset or an independent holdout benchmark. The
agent's added routing and fallback behavior costs more steps; the baseline is
simpler and remains fully correct on the clear examples.

The showcased rule fix is “My screen keeps freezing”: the fixed keyword
baseline returns `general`, while strategy 3 adds the lower-weight
`freezes`/`keeps_freezing` technical rules and routes it to `technical`.

## Current limitations

The checkpoint saver is in-memory only. Keyword rules remain limited, and the
small labeled set does not establish real-world accuracy; unresolved cases are
safely referred to a human.
