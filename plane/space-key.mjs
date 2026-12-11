#!/usr/bin/env node
// Prints the key of one Ofis space (OMB_PROJECTS_KEY on that Ofis) from OFIS_HANDOFF_MASTER. Usage: node space-key.mjs <space id>
import { createHmac } from "node:crypto";

const master = process.env.OFIS_HANDOFF_MASTER?.trim();
const spaceId = process.argv[2];
if (!master || master.length < 32 || !spaceId) {
  console.error("Set OFIS_HANDOFF_MASTER (32+ characters) and pass the space id, e.g. node space-key.mjs team-123");
  process.exit(1);
}
console.log(createHmac("sha256", master).update(`ofis-projets-space-v1\n${spaceId}`).digest("base64url"));
