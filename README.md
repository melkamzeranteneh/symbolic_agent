# Customer Service Triage Agent

A deterministic customer-service triage workflow built with Python, LangGraph,
and PeTTa's PLN rules.

## Setup

The project expects Python 3.12 or later, LangGraph, SWI-Prolog 9.3 or later,
and the prepared `PeTTa/` runtime. From the repository root:

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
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

Run one inquiry directly from the repository root:

```bash
./.venv/bin/python - <<'PY'
from graph import run

state, path = run("I was charged twice this month")
print("Path:", " -> ".join(path))
print("Category:", state["category"])
print("Action:", state["action"])
print("Response:", state["response"])
PY
```

Exercise a persisted pause and resume:

```bash
./.venv/bin/python - <<'PY'
from uuid import uuid4

from graph import run_with_checkpoint_resume

state, paused, resumed = run_with_checkpoint_resume(
    "I was charged twice this month",
    thread_id=f"quickstart-{uuid4().hex}",
    pause_after="billing",
)
print("Paused after:", " -> ".join(paused))
print("Resumed through:", " -> ".join(resumed))
print("Response:", state["response"])
PY
```

## Architecture

```mermaid
flowchart TD
    subgraph workflow["LangGraph workflow"]
        start([START]) --> input
        input --> triage
        triage -->|billing| billing
        triage -->|technical| technical
        triage -->|general| general
        triage -->|complaint| complaint
        triage -->|shipping| shipping
        triage -->|multiple specific categories| mixed
        triage -->|needs more evidence| enrich
        enrich --> triage
        triage -->|urgent| escalate
        triage -->|no evidence or tool error| escalate_human
        billing --> output
        technical --> output
        general --> output
        complaint --> output
        shipping --> output
        mixed --> output
        escalate --> output
        escalate_human --> output
        output --> feedback
        feedback --> finish([END])
    end
    workflow -. durable state .-> atomspace[(MeTTa AtomSpace<br/>kb/checkpoints.metta)]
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
Message intake uses NLTK's Treebank tokenizer and Porter stemmer to emit a
normalized PLN fact for each word token; matching known multiword rules also
emits a phrase fact. For example, `charge`, `charged`, and `charges` all map to
the single `charg` atom, and `freezing` maps to `freez`. These are Porter stems,
not necessarily complete dictionary lemmas. The rules assign truth values to
the normalized atoms, so inflected forms share the same rule and STV. No
corpus or language model download is needed. If both lookups provide no
evidence, the workflow escalates rather than guessing. Every selected tool,
result status, retry, and strategy is recorded in the graph trace.
`run(message, force_tool_failure=True)` injects lookup errors for exercising
the retry and human-escalation path. This mock setup is deterministic and does
not access real customer or service systems. Stemming does not infer semantic
synonyms such as `money back` and `refund`.

## Confirmed-case memory

The feedback node appends MeTTa data atoms to `kb/cases.metta` only when the
caller supplies a confirmed label, for example
`run(message, confirmed_category="billing")`. Routine runs do not write to the
knowledge base. It stores only normalized tokens that match configured rules,
not every word in the request. Case IDs are deduplicated under a file lock, and
`CaseMemory.find_by_keyword("charged")` normalizes the query to `charg` before
using a PeTTa `match` query to retrieve stored case IDs.

## Checkpoint and resume

`AtomSpaceCheckpointSaver` stores LangGraph checkpoints and pending writes as
MeTTa facts in `kb/checkpoints.metta`; it uses no SQLite database. Checkpoint
payloads are split into linked graph facts, integrity-checked when read, and
written atomically under a file lock. A new saver instance (including one in a
new process) can reconstruct the thread and resume it. The generated checkpoint
file and lock file are ignored by Git because they can contain conversation
state.

`run_with_checkpoint_resume(message, thread_id=..., pause_after=...)` exercises
pause and recovery with a fresh saver instance. For a run that was interrupted
outside that helper, call `resume_checkpointed_run(thread_id=...)` after
restarting the process. Use a new thread ID for each independent run.

```python
from graph import resume_checkpointed_run

state, resumed_nodes = resume_checkpointed_run(thread_id="customer-session-42")
```

## Evaluation

Run `./.venv/bin/python evaluate.py` to compare both classifiers on the same
27 manually labeled inquiries. The set covers clear, ambiguous, contradictory,
no-evidence, urgent, and unseen phrasing cases. The report includes exact and
acceptable-label accuracy for ambiguity, fallback behavior, average graph
steps, a forced lookup-failure probe, and a before/after normalization example.

Latest run on this development set:

| Metric | Fixed workflow | Agent |
|---|---:|---:|
| Overall exact accuracy | 17/27 (63.0%) | 27/27 (100.0%) |
| Clear-case accuracy | 15/15 (100.0%) | 15/15 (100.0%) |
| Ambiguous exact accuracy | 0/2 (0.0%) | 2/2 (100.0%) |
| Ambiguous acceptable accuracy | 2/2 (100.0%) | 2/2 (100.0%) |
| Contradictory acceptable accuracy | 3/3 (100.0%) | 3/3 (100.0%) |
| Urgent escalation | 2/2 (100.0%) | 2/2 (100.0%) |
| No-evidence behavior | general fallback 3/3 | human escalation 3/3 |
| Average steps per inquiry | 1.0 | 6.19 |

These are deterministic, hand-authored development examples—not a
representative customer dataset or an independent holdout benchmark. The
agent's added routing and fallback behavior costs more steps; the baseline is
simpler and remains fully correct on the clear examples.

The showcased normalization fix is “My screen keeps freezing”: exact baseline
matching returns `general`, while the agent tokenizer normalizes `freezing` to
the technical base keyword `freeze`.

## Current limitations

Keyword rules remain limited, and the small labeled set does not establish
real-world accuracy; unresolved cases are safely referred to a human.
