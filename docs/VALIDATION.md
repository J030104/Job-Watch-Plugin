# Validation

Version: 0.2.1. Checks completed on Linux on 2026-12-03.

## Passed

- Every distributable text file passed the package structure/privacy audit. Portable and compatibility identity, version, interface and setup entry point agree; marketplace paths and required policy fields resolve.
- All 31 offline tests passed in the prepared source and in a clean local Git clone containing one new root commit.
- Actual Codex CLI **0.159.2** accepted the cloned marketplace, installed `job-watch@job-watch-plugins` **0.2.1**, and returned `installed: true` and `enabled: true` in its plugin list.
- All **19** installed plugin files were compared byte-for-byte with the clean clone. The installed skill and helpers were present. Each install test used a separate disposable CLI configuration; no existing user installation was changed.
- The tested plugin-tree SHA256 fingerprint is `aea24288c84ed87d6cd3a1dd391a8044355c8277567c8189a42f274c99b02824` (sorted relative filenames, a NUL separator, then each file's bytes). Later documentation updates outside the plugin tree do not change it.

The offline tests contain only fictional fixtures and reserved `.test` posting URLs. They cover classification, direct posting links, recheck coverage, schema adaptation, manual-field preservation, preferences and run comparisons. These checks do not establish that a live posting exists or that a connected Notion dashboard has been created.

## Blocked or not run

The attempted new public repository creation was denied by the GitHub integration with `Resource not accessible by integration (createRepository)`. A follow-up repository lookup did not resolve the requested repository. No public push or verified GitHub install URL is claimed. The clean-clone test above used a local Git source, not GitHub.

A newly installed plugin's actual onboarding and connected private Notion creation/refresh have not been run for this repository release. Client support can differ; no Windows, macOS or desktop UI test is claimed here. No official OpenAI marketplace review or approval is claimed.

## Format references

Checked against [OpenAI plugin packaging](https://developers.openai.com/plugins/build/plugins) and the actual installed CLI help. The marketplace catalog is `.agents/plugins/marketplace.json`; its `./plugins/job-watch` source is relative to the marketplace root. The portable manifest declares the Agent Plugins schema, with OpenAI settings in `extensions.com.openai` and a compatibility manifest for supporting clients. There is no bundled MCP server or hook.
