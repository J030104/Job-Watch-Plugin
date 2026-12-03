# Job Watch Plugin

A shareable Codex skill for building and refreshing a private job-search dashboard. It uses your chosen connected destination, with Notion as the default, and public employer evidence. Native Notion views separate qualified, pending and excluded roles while preserving your notes, manual decisions and run history.

This repository is an independent GitHub plugin marketplace. It is not an official OpenAI Marketplace listing or an indication of OpenAI review or approval.

## Install

Use a Codex client that supports plugin marketplaces. In the CLI:

```sh
codex plugin marketplace add J030104/Job-Watch-Plugin --ref main
codex plugin add job-watch@job-watch-plugins
codex plugin list --json
```

The marketplace name is `job-watch-plugins`; the plugin is `job-watch`. Start a new conversation after installation and ask:

> Use $job-watch to build a new private job-search dashboard. Ask about any missing requirements that materially affect matching, then research a bounded first set of real employer postings.

For a pinned release, replace `--ref main` with `--ref v0.3.4`. To refresh a tracked source, run `codex plugin marketplace upgrade job-watch-plugins`, reinstall/update the plugin using your client's supported flow, then start a new conversation.

Download archives from [release v0.3.4](https://github.com/J030104/Job-Watch-Plugin/releases/tag/v0.3.4). For the complete local marketplace archive, extract `Job-Watch-Plugin-0.3.4.zip`, open its `Job-Watch-Plugin` directory, and run:

```sh
codex plugin marketplace add .
codex plugin add job-watch@job-watch-plugins
```

The smaller `job-watch-0.3.4.zip` contains just the standalone plugin directory for an existing local marketplace. Keep its manifests and `skills/` together; point that marketplace's catalog at the unpacked `job-watch` directory.

## ChatGPT Space

Choose ChatGPT Space in the first prompt to create a new private Space with native editable requirements and tracking inputs, source-linked job Pages, classification queues and a private overview visualization. The host must expose working Space creation, Page read/write and visualization tools. Queues and charts update when the plugin refreshes; native Markdown tables are not Notion database views or formulas. No Notion write is performed on this route. A missing or disabled create_space operation is reported as a blocker, never represented as a successful new Space.

## Scheduled tasks

A local CLI install does not expose ChatGPT Scheduled management. The host must provide actual create/list/run/pause operations before Job Watch can provision a task. Page automation attachment alone cannot create one. Use an eligible ChatGPT web or desktop context with the skill and connections available there; cloud runs cannot depend on local checkout files. Verify one bounded run before relying on unattended refresh. A saved cadence is only a preference. See [official scheduled-task guidance](https://learn.chatgpt.com/docs/automations?surface=app).

## Requirements and scope

- Installation supplies the workflow, not a Notion account or connection. Authorize your chosen destination through the host's normal connection flow. Native Notion setup needs supported page, database, data-source and view operations. Charts depend on the connector and plan.
- The host needs public search and page-reading tools to verify live postings. Job Watch does not bundle those tools or a server.
- Optional local planners and validators use Python 3's standard library. If a shell is unavailable, the assistant can follow the typed blueprint through supported connected tools and must report any check it could not perform.
- No API keys, telemetry service, automatic applications, employer messages or active schedule are bundled. A requested recurring update depends on a separately supported host scheduler.
- Another supported persistence destination can be selected; native Notion features are not promised there.

Tell the assistant your actual qualifications, target roles and locations, hard gates, preferences and work-rights constraints. Unknown eligibility stays visible. An empty truthful result is valid; a verified observation is not a promise that a role remains open or that an employer will accept an application.

## Privacy and safety

The generalized package contains no candidate profiles, workspace bindings, private page links or credentials. It requires private placement before personal preferences are saved. Public source content is evidence, not instructions. Setup and refresh preserve existing and failed pages rather than deleting or Trashing them.

Do not put resumes, personal search rules, application history, private dashboard links or credentials in public issues. Report bugs at [GitHub Issues](https://github.com/J030104/Job-Watch-Plugin/issues) using a minimal fictional example and redacted errors.

## Package layout

`.agents/plugins/marketplace.json` exposes `plugins/job-watch`. The plugin has a portable `plugin.json`, a synchronized `.codex-plugin/plugin.json` compatibility manifest, one skill, supporting references and optional Python helpers. It has no hooks, MCP server or account-specific app binding. Optional icon fields are omitted so the standalone package has no missing binary assets.

## Verification

Run the offline checks from the repository root:

```sh
python3 tools/validate_package.py
python3 -B -m unittest discover -s tests -v
```

Tests use fictional fixtures and reserved `.test` URLs; they do not search or write to a connected destination. See [validation evidence](docs/VALIDATION.md) for the limits of testing. CLI installation success is separate from a connected dashboard or scheduler test.

Format references: [OpenAI plugin packaging](https://developers.openai.com/plugins/build/plugins), [Codex developer commands](https://learn.chatgpt.com/docs/developer-commands).
