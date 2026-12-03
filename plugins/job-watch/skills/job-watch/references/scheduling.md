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
Never activate a schedule during template creation or installation.

Single-writer limitations and uncertain-write recovery from refresh.md apply.
An unattended run with unresolved predecessor state stops without new job
writes. Installation/creation success does not prove future connector access;
verify a bounded scheduled invocation only when that test is authorized.


