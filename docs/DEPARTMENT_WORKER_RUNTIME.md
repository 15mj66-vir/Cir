# Department Worker Runtime

`DepartmentWorker` is a bounded, synchronous worker for one department. It claims one task from the file-backed `SQLiteTaskQueue`, invokes the injected handler with the stable task ID and JSON payload, validates any returned mapping as finite JSON, then acknowledges the lease. Handler exceptions are recorded as a generic exception type (not the exception message) and the lease is rejected for retry.

`DepartmentDispatcher` holds an explicit mapping of department IDs to handlers. Each registered department gets a distinct worker identity and queue claims are filtered by that department. An unknown department cannot be dispatched. `run_cycle` processes each registered department sequentially and applies a per-department task cap.

Example:

```python
from pathlib import Path

from akhand_arth.department_workers import DepartmentDispatcher
from akhand_arth.sqlite_task_queue import SQLiteTaskQueue

queue = SQLiteTaskQueue(Path("./data/department_tasks.sqlite"))

def market_intelligence(task_id, payload):
    # Replace with a bounded, idempotent research handler.
    # Use task_id as the idempotency key for any external side effect.
    return {"task_id": task_id, "stance": "abstain", "evidence_refs": []}

def quant_research(task_id, payload):
    return {"task_id": task_id, "status": "analysis_required"}

dispatcher = DepartmentDispatcher(
    queue,
    {
        "market-intelligence": market_intelligence,
        "quant-research": quant_research,
    },
)
results = dispatcher.run_cycle(max_tasks_per_department=10)
```

## Delivery and safety properties

- Delivery is **at-least-once**, not exactly-once. A handler may run again after a crash or lease expiry. Handlers must be idempotent by task ID.
- Processing is synchronous and sequential per worker. This implementation does not create background threads, an unbounded loop, or a scheduler.
- A run is bounded by `max_tasks`; callers control when a cycle starts.
- The queue lease token fences stale acknowledgements. A handler that outlives its lease cannot overwrite a later worker's task state.
- Error messages are not written to the task record; only a generic exception class is stored.
- The runtime does not connect to an LLM, broker, exchange, or trading execution service. It does not create proposals or bypass Risk Guardian or human approval.
- SQLite remains a single-host queue. Use a real distributed broker and explicit idempotency/outbox design before multi-host scale.
