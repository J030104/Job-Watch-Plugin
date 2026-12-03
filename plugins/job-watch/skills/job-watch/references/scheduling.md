# Optional host scheduling

A skill is not a scheduler. A Notion preference field or calendar event does
not create a recurring search. Do not offer a server, cron job, new API key or
paid automation service as an implicit requirement.

When the user explicitly requests future runs, inspect the host's actual
scheduling tool and its current limits. It must support the selected destination
write and public-search tools in future executions, not merely send a reminder.
If that cannot be established, record Requested/Unavailable as appropriate and
explain the missing capability; offer manual refresh or a reminder only as an
explicitly chosen alternative. Do not silently substitute either.

Use the user's IANA timezone, local date/time and recurrence. Do not infer it
from workspace timezone. Resolve ambiguous times/windows. Honor the tool's
maximum frequency (the current ChatGPT automation interface supports at most
once per hour), task limits, connection requirements and timing modes. Recheck
these limits in the executing host rather than assuming they are universal.
Named times use exact scheduling; broad dayparts use supported flexible timing.

When a supported request is authorized, create exactly one schedule whose
prompt refers to that user's home/rule record and directs each run to fetch
the latest rules, inspect unfinished intents, use bounded official-source
verification, preserve user fields and record partial failures. Do not embed a
stale fixed personal policy as the only rules. Do not include credentials.

Only a confirmed scheduler result supports Active. Save its returned reference,
timezone and cadence in the user's rules. For changes, find the exact saved
task and update it; do not make duplicates. Paused tasks stay paused unless the
user requests resumption. Editing rule content alone does not change cadence.
Never activate a schedule during template creation or installation unless the user explicitly authorizes a dedicated bounded scheduling acceptance test.

Single-writer limitations and uncertain-write recovery from refresh.md apply.
An unattended run with unresolved predecessor state stops without new job
writes. Installation/creation success does not prove future connector access;
verify a bounded scheduled invocation only when that test is authorized.



## Hosted scheduling boundary and acceptance tests

Codex CLI installation does not itself expose ChatGPT Scheduled management. Discover the actual create/list/run/pause tools in the executing context. Page automation attachment only links an already-existing hosted task; it does not provision or execute one. A Site-only scheduler or local Codex heartbeat/cron is not a ChatGPT Scheduled substitute.

For an explicitly authorized scheduling test, create exactly one dedicated task against the new private test dashboard, using the selected timezone and a bounded future occurrence/recurrence supported by the host. Its prompt must reload the latest private preferences and inventory, honor unfinished-run guards, preserve manual fields, use actual source tools and save private run evidence. Do not embed a stale personal policy or depend on an inaccessible local checkout. Retain the actual scheduler ID; verify listing, target, schedule, real execution and readback. Pause/disable this dedicated task after verification unless ongoing activation is separately authorized. Never alter other schedules.

A supported web/desktop context can provide hosted scheduling when the same skill and connections are available there. A local plugin cache is not evidence of cloud plugin availability. If those tools or public-source provenance cannot be verified, report the exact blocker and leave scheduling inactive.

An eligible active/paused cloud task can sometimes be shared as a separate copy, but only on an explicit sharing request and after inspecting native support. Share generic instructions only; never share a personal task title, private dashboard IDs, profile, results or credentials. Recipients use their own permissions. Do not create a share link as a workaround for unavailable provisioning.

See the official [scheduled-task guide](https://learn.chatgpt.com/docs/automations?surface=app) and [task-sharing documentation](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt#share-a-scheduled-task). Recheck live capabilities before use.
