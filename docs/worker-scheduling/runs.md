# Gate log

One row per multi-worker `implement-spec` run in a repo with Muzzle gates ([ticket-routing](../../skills/engineering/ticket-routing/SKILL.md#heavy-gates)), from `muzzle report --since <run start> --by repo`. Use it to tune the weights in [rollout](rollout.md). dsh is public: no repo names, paths, ticket numbers or titles.

| Date | Workers | Rule: runs, wait p50/p90 s, run p50/p90 s | Muzzle 75 / 125 | Fallback or bypass | Notes |
| --- | ---: | --- | --- | --- | --- |
