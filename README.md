# Ofis changes to Plane and Twenty

This repository publishes, under the GNU Affero General Public License v3 (see `LICENSE`), the changes Ofis makes to
two AGPL-3.0 programs it offers to its customers:

- `plane/`: Ofis's build of [Plane](https://github.com/makeplane/plane) (project management), shown in Ofis as
  "Projets". `ofis.patch` is applied to Plane's source at the version pinned in `plane/Dockerfile`; the scripts
  rebrand it and add Ofis sign-in.
- `twenty/`: Ofis's build of [Twenty](https://github.com/twentyhq/twenty) (CRM), shown in Ofis as "CRM".
  `ofis.patch` is applied to Twenty's source at the version pinned in `twenty/Dockerfile`.

To rebuild either one: clone the upstream project at the pinned version, apply `ofis.patch`, then follow that
folder's `Dockerfile`.

Plane and Twenty are trademarks of their owners; Ofis's names and logos are Ofis's own. Only the changes to these two
programs are published here: the rest of Ofis is separate software and is not covered by this licence.
