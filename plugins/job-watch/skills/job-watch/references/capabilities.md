# Runtime capabilities and boundaries

The package contains skills, documentation, optional standard-library Python
planners/validators and an icon. The helpers make no network or credential
requests and do not perform connected storage writes. It packages no
MCP server, token, required connection binding, scheduler, database IDs or
private template URL. Notion is the default, optional destination. ChatGPT
Space or another provider may be selected when its actual read/write tools
support the workflow. No mandatory Notion signup. Available tools, not a
package claim, establish connection and capability.

Required operations: fetch a chosen page/data source; create private pages and
databases; create/query/update rows; create/configure views. Search/read tools
from the host supply public job evidence. Tool names may be `fetch` or
`notion-fetch` and similarly vary. Use schemas from the actual runtime.

Read/write access may depend on Notion workspace permissions, admin policy and
plan. A missing operation must be reported specifically. Do not use SQL limits
as a reason to bypass them: use supported paginated rows or saved-view queries
when permitted. Do not imply all accounts support charts or scheduled writes.

Official references checked during preparation:
- https://developers.notion.com/guides/mcp/get-started-with-mcp
- https://developers.notion.com/guides/mcp/tools-faqs
- https://developers.openai.com/plugins/build/skills

Only the selected storage destination is used; do not ask users to connect
multiple services unnecessarily. Public searches disclose queries to the host's search provider;
avoid sending unnecessary personal information. The publisher supplies no
server or telemetry collector in this package. Host and provider data handling
remain subject to their own settings and policies; do not promise universal
retention, deletion timing, or confidentiality guarantees.

Directory packaging is a separate concern: a skills-only archive does not
establish a public MCP integration. The executing host must expose the user's
authorized storage connection and public search/read tools. Report their
absence precisely; never invent a server or claim connection from installation.
A saved candidate release is not proof of public review approval or listing.



