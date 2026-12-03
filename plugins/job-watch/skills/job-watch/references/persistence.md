# Destination choices

Notion is the default standard template, never mandatory. Use a destination the
user chose and can authorize. If none was named, an already available private
destination is a reasonable proposal; ask if multiple plausible choices would
materially change storage or access. Do not create accounts or change sharing.

Notion supports structured databases, data-source relations, rows and native
views through its exposed tools. Verify operations at runtime. The official
remote URL is https://mcp.notion.com/mcp and uses the user's authorization;
there is no need to request an API key or ask them to host a server.

ChatGPT Space tools can provide text Pages, Markdown tables, page/block IDs,
current snapshots and revision-aware edits. Read the chosen Page and guidance
first. Use stable Page/block IDs, creation keys when supported, exact table-row
keys, and base sequence/snapshot guards. Preserve manual columns, custom block
order and unrelated content. Store current rules, jobs and append-only run
snapshots as separate sections or child Pages. Native Notion database views
and property semantics do not automatically exist there: use supported tables
and optional visualizations, explaining differences. A Space automation
attachment alone does not create a scheduler or prove future tool access.

Excel and other spreadsheet destinations are optional when the user selects
them and the runtime provides suitable authorized tools. A workbook stored only
on the user's local computer requires that computer to be reachable by an
authorized local runtime with access to the exact file; a cloud assistant cannot
assume access to the user's disk. A cloud spreadsheet connector can read/write
its supported cloud-hosted workbook without the user's computer being online.
Cloud hosting alone does not prove that a connector supports Excel binary
files, table/row updates, formulas, protection or revision guards. Inspect the
actual MIME/file type and operation schemas; do not treat an XLSX file exposed
through a Drive link as a native Google Sheet. Use stable workbook/sheet/table
and row identities, preserve formulas, manual fields and ordering, and reconcile
uncertain writes before retrying. These are conditional adapter requirements,
not tested capabilities of this package. Do not introduce a local-computer
requirement for a cloud connector, migrate storage silently, or overwrite a
user's existing workbook as a setup shortcut.

Other destinations require verified read, update, identity, pagination and
privacy capabilities. If a necessary operation is absent, explain that exact
gap and offer a supported alternative without silently moving data. A transient
chat answer is not persistent storage. Never claim connected storage when only
a local draft or unsaved plan was produced. Do not seek an additional paid
service or credential to hide a capability gap.


