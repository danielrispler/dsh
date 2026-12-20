# Worker scheduling

An implementation run schedules work on tickets and the local checks needed to verify them.

## Language

**Frontier**:
The tickets whose dependencies and tracker state make them eligible for an implementer. A ticket can stay on the frontier while the machine is busy.
_Avoid_: Running tickets

**Worker launch**:
The start of an implementer’s attempt on a ticket. A worker can read and edit without reserving capacity for a future check.
_Avoid_: Gate admission

**Heavy gate**:
A required build or check whose local resource use warrants scheduling alongside other expensive commands.
_Avoid_: Heavy worker

**Gate weight**:
The number of slots requested for a heavy gate based on its expected local workload. Model tier and effort describe a separate decision.
_Avoid_: Model weight

**Heavy slot**:
A unit of the shared budget for concurrent heavy gates. A gate may need several slots at once.
_Avoid_: Worker count, CPU core
