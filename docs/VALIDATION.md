# Validation

Version: 0.3.4. Local checks on macOS, 2026-12-03.

## Offline checks

- 53 standard-library tests pass, covering qualification, direct source gates, rechecks, scope separation, typed numerical criteria, metric ownership, manual field preservation, Notion layout planning, and the new Space setup/render/refresh adapters.
- Package structure and privacy scanner passes all distributable text files. Both manifests agree on 0.3.0 and the package contains no account bindings or private test data.
- Fixtures use fictional profiles and reserved test posting URLs.

These checks do not establish live openings, connected tool availability, successful Space creation, or visual acceptance.

## Live checks

Version 0.3.0 completed a fresh public-tag installation, actual installed-skill onboarding and connected private Space creation. Its first live UI inspection exposed narrow preference columns; 0.3.1 adds guarded native widths. Full population, refresh preservation and complete UI acceptance remain pending. Fresh public-tag installation and real onboarding also succeeded for 0.3.1; its CLI context lacked hosted scheduler create/run/pause tools. Version 0.3.2 fixes tracking-source retention and detail-table widths. Its fresh installed invocation and actual refresh subsequently preserved manual values and discovery times. Live UI inspection then exposed reading-column overflow; 0.3.3 reduces widths and preserves known negative decisions across failed reads. Its installed runtime verification is pending at publication time. Record subsequent private test evidence separately. No live Notion creation or refresh is claimed for this release. No official marketplace review is claimed.

The previous 0.2.1 release had public installation/provenance checks; those are not evidence that 0.3.0 passes the new live workflow.

See [the acceptance contract](ACCEPTANCE.md) for required runtime and visual evidence.

## Format references

Packaging follows [OpenAI plugin packaging](https://developers.openai.com/plugins/build/plugins). The marketplace catalog is .agents/plugins/marketplace.json; ./plugins/job-watch resolves from its root. The portable manifest declares the Agent Plugins schema, with OpenAI settings in extensions.com.openai and a compatibility manifest for supporting clients. No MCP server, connection or scheduler is bundled.

Version 0.3.4 adds complete note read/preserve/render regressions for native paragraph formatting, JSON snapshots, classification moves, repeated backslashes and rejected unsafe/stale markup. Runtime verification follows publication of the public source commit; no private output or user data is included here.
