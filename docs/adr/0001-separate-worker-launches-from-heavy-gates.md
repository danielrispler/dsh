# Separate worker launches from heavy gates

[Issue #68](https://github.com/danielrispler/dsh/issues/68) showed how workers launched together can reach expensive checks together. Cap worker launches in dsh with a fixed number (two for v1) and send heavy gates through optional [Muzzle gate wrappers](https://github.com/mu-crew/muzzle/blob/98ca8a9d99b63a3312e3b0cb685c8981f7c3a429/docs/harnesses/README.md#L249-L267), which share one command budget across participating repositories and sessions. Editing takes no heavy slots. Commands that bypass the wrappers stay unscheduled.

Repositories opt in through `setup-dsh` and own their gate entry points and internal parallelism limits. They remain usable without Muzzle. Keep existing permission checks intact, exclude automatic approval hooks and use admission and queuing without automatic suspension.

Weight commands by expected local work alone. Model tier and effort still guide routing. Muzzle owns measurement and weight recommendations, so dsh needs no second queue or learning system.

A dsh admission CLI that defers launches on load or memory pressure, and orchestrator-owned verification, were considered and deferred: measurements on a 10-core Mac showed no memory pressure, and two concurrent checks at weight 3 ran without waiting ([rollout](../worker-scheduling/rollout.md#deferred-to-v2)).
