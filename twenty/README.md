# Ofis CRM

Twenty (AGPL-3.0, https://github.com/twentyhq/twenty) at a pinned tag, with the Ofis name and icon, without Twenty's
paid offers, and opened from Ofis.

| File | What it does |
|---|---|
| `Dockerfile` | Clones Twenty at `TWENTY_TAG`, checks `TWENTY_COMMIT`, runs `rebrand.sh`, then Twenty's own build stages on the patched source. Fails when the English catalog still says Twenty |
| `rebrand.sh` | Applies `ofis.patch`, replaces the icons with `icon.png`, renames the page and manifest, and renames Twenty to Ofis in every translatable string and catalog |
| `ofis.patch` | The changes to Twenty's source, listed below |
| `space-key.mjs` | Prints one space's key: the `OMB_CRM_KEY` of that Ofis |

## What the patch changes

- `twenty-server/src/engine/core-modules/ofis/`: `GET /auth/ofis/handoff`. It checks a token Ofis signed with the
  space's key, then makes or finds the space's account, its workspace and its role, and signs the person in.
  - In a frame whose Referer is one of `OFIS_FRAME_ANCESTORS` (with `Sec-Fetch-Dest: iframe`) it opens at once.
    Anywhere else it asks the person to confirm the space and account, by a same-origin `POST`.
  - One account per person and space (`name+ofis<tag>@domain`). One workspace per space, found again through a
    `keyValuePair` only this code writes, with a subdomain keyed by the master so nobody can claim it first.
  - Owner and admin get Twenty's Admin role, member the workspace's default role. Onboarding is skipped.
  - The workspace's `allowedEmbeddingOrigins` follows `OFIS_FRAME_ANCESTORS`.
  - Only an account this code created is reused. A member never creates the space's workspace: the owner or an admin
    opens it first. A role Ofis gives that Twenty refuses (the last admin) refuses the opening.
  - `signUpOnNewWorkspace` takes `provisionedByOfis`, which skips Twenty's creation checks, including its cap of five
    workspaces without an enterprise key (that cap is AGPL code). `AuthModule` exports `SignInUpService` for it;
    `CoreEngineModule` imports it.
- `POST /auth/ofis/mcp`: a bot's door. Ofis signs a one-minute, single-use grant per call (`ofis-crm-mcp-v1`, the space
  only, never a person); this finds the space's workspace (never creates one) and calls Twenty's own MCP server with a
  five-minute token of the workspace's "Ofis bots" key. Its role reads, creates and updates records, deletes none, changes
  no settings and holds no tool flag (no mail, calendar or sharing); it is rechecked on every call, and a key or role an
  admin removed is made again. `ofisBotCallRefusal` also refuses before the call: deleting or merging tools, `deletedAt`
  in any argument, `update_records` beyond a list of ids, and `execute_tool` beyond record tools and `get_field_metadata`.
- `twenty-front/src/modules/ofis/OfisEmbed.tsx`: in Ofis's frame, Twenty's own sidebar is hidden outside settings, and
  Ofis drives the menus by `postMessage` (`ofis:navigate`, `ofis:ready`; Twenty answers `ofis:location`).
- Settings: Members, Developers, Apps, Community, Support, Documentation and Logout are hidden; the Enterprise upgrade
  card is gone. The sign-up footer's terms are gone. E-mails carry no Twenty logo or footer. The default workspace logo
  is the Ofis icon. The MCP server and its card are named Ofis CRM.

## Environment

Twenty's own variables (database, Redis, `APP_SECRET`, `SERVER_URL`, storage), plus:

| Variable | Value |
|---|---|
| `OFIS_HANDOFF_MASTER` | Random, 48 characters. Absent: the handoff is off. Shorter than 32: refused |
| `OFIS_FRAME_ANCESTORS` | The Ofis origins allowed to show the CRM in a frame |
| `IS_MULTIWORKSPACE_ENABLED` | `true` for one workspace per space. It needs a domain of our own with a wildcard record: each workspace has its own subdomain. Without it, the instance serves one space |
| `IS_WORKSPACE_CREATION_LIMITED_TO_SERVER_ADMINS` | `true`: only the handoff creates workspaces |
| `AUTH_PASSWORD_ENABLED`, `AUTH_GOOGLE_ENABLED`, `AUTH_MICROSOFT_ENABLED` | `false` once the server admin exists, so no one signs up on their own |

## Known open risks

- A person removed from an Ofis space keeps their Twenty session until it expires.
- What's left of Twenty in the product: the AI chat's own wording in some prompts, the DPA text, and links to Twenty's
  developer docs on the hidden Developers pages.
