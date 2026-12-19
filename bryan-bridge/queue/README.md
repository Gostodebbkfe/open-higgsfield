# Task queue

Pending task records will be stored as one JSON file per task in this directory, using a stable task ID as the filename.

The queue is currently documentation only; no task files or polling worker have been created.

A task must include:
- a unique `task_id`;
- creation timestamp;
- a concise instruction;
- an explicit target branch;
- an operation type;
- an approval requirement.

Do not put secrets or credentials in task records. A worker must not execute a task whose target branch is missing or whose required approval is absent.
