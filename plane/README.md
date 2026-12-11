# Ofis Projets

Plane v1.5.1 (AGPL-3.0) under the Ofis name, logo and colours, for the Railway service `Plane` of the `ofis` project.

## What changes

- `ofis.patch`: Ofis wordmark in place of the Plane logo, Ofis page titles, the help menus reduced to the
  keyboard shortcuts and a link to this source, no "Star us on GitHub", no Plane support, forum or status links,
  no "Powered by Plane" badge on shared boards, the Ofis accent `#1084fe` in light and dark themes.
- `rebrand.sh`: applies the patch, puts the Ofis icon in every favicon, home-screen icon and loading spinner, and
  renames "Plane" to "Ofis" in every visible string and in all 22 translations. It stops the build when the patch
  does not apply or a quoted string still says Plane.
- `backend.sh`: renames Plane to Ofis in the e-mails, their subjects and the bot's name, and swaps the e-mail logo
  for `/ofis-mail-logo.png` on this instance.

The backend, workers, proxy and collaboration server are Plane's own `makeplane/plane-aio-community` image,
unchanged. The Railway wrapper (`supervisor.conf`, `railway_setup.py`) is fetched from
[two-workspaces/plane](https://github.com/two-workspaces/plane) (MIT) at a pinned commit.

## Licence

Plane is AGPL-3.0: anyone who uses this instance over the network may ask for its source. The help menus link to
the public copy of this folder, `https://github.com/Benjo2618/OfisPlane`, which must be kept in step with it.

## Opening from Ofis

Ofis shows Projets in its own view: the sidebar becomes Projets' menus and Plane runs without its own (`apps/web/lib/ofis-embed.tsx`
in `ofis.patch`). Ofis signs the person in with a one-minute link to `GET /api/auth/ofis/handoff` (`backend/ofis.py`), the same
handoff as the other Ofis tools:

- Each Ofis space has its own key, derived from `OFIS_HANDOFF_MASTER`: `node space-key.mjs <space id>` prints the
  `OMB_PROJECTS_KEY` of that Ofis, whose `OMB_PROJECTS_URL` is this instance.
- A space gets its own workspace (`ofis-<space id>-<tag>`) and its own accounts: the same address in two spaces is two
  accounts. Each opening sets the person's role from Ofis.
- Inside Ofis's frame (a Referer from `OFIS_FRAME_ANCESTORS`) the link opens at once; anywhere else the person confirms
  the space and the account first.
- Plane shows inside Ofis only when both are on one site (one registrable domain): otherwise the browser does not send
  Plane's sign-in in the frame, and Ofis opens it in a tab.

## Build arguments

| Argument | Default | Use |
| --- | --- | --- |
| `OFIS_PUBLIC_URL` | the Railway domain | public address of the instance, used for the e-mail logo |
| `OFIS_APP_ORIGIN` | empty | the Ofis app's https origin, allowed to frame Plane and to drive its menus; also read at run time for `frame-ancestors` |

Run-time variables of our own: `OFIS_HANDOFF_MASTER` (32+ random characters; unset, nothing opens from Ofis),
`OFIS_FRAME_ANCESTORS` (Ofis's https origins) and `OFIS_APP_ORIGIN`. The service's own variables (database, Redis, `PLANE_ADMIN_EMAIL`, `PLANE_ADMIN_PASSWORD`…) are the wrapper's.

## Still from Plane

- Links to docs.plane.so in empty states and some settings pages, and the "Upgrade" pages of paid features.
- The forum, roadmap and GitHub links in the footer of two e-mails.
- Webhook headers (`X-Plane-*`) and the REST API name, which integrations rely on.
