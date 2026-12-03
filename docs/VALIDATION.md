# Validation

Version: 0.2.1. Checks completed on Linux on 2026-12-03.

## Passed

- Every distributable text file passed the package structure/privacy audit. Portable and compatibility identity, version, interface and setup entry point agree; marketplace paths and required policy fields resolve.
- All 31 offline tests passed in the prepared source, a clean local Git clone, and an anonymous clone of the public GitHub repository. The repository started with a new root commit; no private source history was imported.
- Actual Codex CLI **0.159.2** accepted the cloned marketplace, installed `job-watch@job-watch-plugins` **0.2.1**, and returned `installed: true` and `enabled: true` in its plugin list.
- Anonymous HTTP reads of the public repository, README, marketplace catalog and portable plugin manifest returned 200 and the expected content. A fresh CLI configuration registered the GitHub source directly with `codex plugin marketplace add J030104/Job-Watch-Plugin --ref main`, then installed and listed the plugin successfully.
- All **19** installed plugin files were compared byte-for-byte with the clean clone. The installed skill and helpers were present. Each install test used a separate disposable CLI configuration; no existing user installation was changed.
- The first tested public source commit was `f1101c61cd3d59135c9772d718918d2c98c8e919`. Its plugin tree was compared byte-for-byte with all 19 installed files. Later edits removed stale publication-pending text from documentation; the workflow, manifests, blueprint, helpers and tests were unchanged.

The offline tests contain only fictional fixtures and reserved `.test` posting URLs. They cover classification, direct posting links, recheck coverage, schema adaptation, manual-field preservation, preferences and run comparisons. These checks do not establish that a live posting exists or that a connected Notion dashboard has been created.

## Blocked or not run

A newly installed plugin's actual onboarding and connected private Notion creation/refresh have not been run for this repository release. Client support can differ; no Windows, macOS or desktop UI test is claimed here. No official OpenAI marketplace review or approval is claimed.

## Format references

Checked against [OpenAI plugin packaging](https://developers.openai.com/plugins/build/plugins) and the actual installed CLI help. The marketplace catalog is `.agents/plugins/marketplace.json`; its `./plugins/job-watch` source is relative to the marketplace root. The portable manifest declares the Agent Plugins schema, with OpenAI settings in `extensions.com.openai` and a compatibility manifest for supporting clients. There is no bundled MCP server or hook.
