# Ofis Projets: Plane (https://github.com/makeplane/plane, AGPL-3.0) with the Ofis name, logo and colours.
# The three front ends are rebuilt from the patched source; the backend and the rest come from Plane's own image.
ARG PLANE_VERSION=v1.5.1
ARG PLANE_COMMIT=cefbcbce836f3b7519d09dd147baa125647d9a86
# MIT wrapper by Nomideusz: stdout logging for Railway and the admin created from PLANE_ADMIN_EMAIL.
ARG WRAPPER_COMMIT=412e74bcb364331108ed5035cd5d2a8f944ccfe8

FROM node:22-alpine AS source
ARG PLANE_VERSION
ARG PLANE_COMMIT
RUN apk add --no-cache git perl imagemagick imagemagick-webp
WORKDIR /src
RUN git clone --depth 1 --branch "$PLANE_VERSION" https://github.com/makeplane/plane.git . \
  && test "$(git rev-parse HEAD)" = "$PLANE_COMMIT"
COPY ofis.patch rebrand.sh locales.mjs icon.png /ofis/
RUN sh /ofis/rebrand.sh /src && rm -rf .git

FROM node:22-alpine AS builder
ARG OFIS_APP_ORIGIN=""
RUN apk add --no-cache libc6-compat && corepack enable pnpm
WORKDIR /src
COPY --from=source /src /src
RUN CI=true pnpm install --frozen-lockfile
ENV VITE_API_BASE_URL="" VITE_ADMIN_BASE_URL="" VITE_ADMIN_BASE_PATH="/god-mode" VITE_LIVE_BASE_URL="" \
  VITE_LIVE_BASE_PATH="/live" VITE_SPACE_BASE_URL="" VITE_SPACE_BASE_PATH="/spaces" VITE_WEB_BASE_URL="" \
  VITE_WEB_BASE_PATH="" VITE_WEBSITE_URL="" VITE_SUPPORT_EMAIL="" VITE_OFIS_APP_ORIGIN="$OFIS_APP_ORIGIN" \
  NODE_OPTIONS=--max-old-space-size=6144 TURBO_TELEMETRY_DISABLED=1 NEXT_TELEMETRY_DISABLED=1
RUN pnpm turbo run build --filter=web --filter=space --filter=admin
RUN left=$(grep -rhoE '.{0,40}\bPlane\b.{0,40}' apps/web/build/client apps/admin/build/client apps/space/build \
    --include='*.js' --include='*.html' --include='*.json' \
    | grep -v 'Plane Software, Inc\.' | grep -v 'Plane-specific geometry' || true) \
  && if [ -n "$left" ]; then echo "the built front ends still say Plane:"; echo "$left"; exit 1; fi
RUN ! grep -rl 'docs\.plane\.so' apps/web/build/client apps/admin/build/client apps/space/build \
    --include='*.js' --include='*.html' \
  || { echo "the built front ends still link to Plane's docs"; exit 1; }

FROM node:22-alpine AS wrapper
ARG WRAPPER_COMMIT
RUN apk add --no-cache git
WORKDIR /wrapper
RUN git init -q . && git fetch -q --depth 1 https://github.com/two-workspaces/plane.git "$WRAPPER_COMMIT" \
  && git checkout -q FETCH_HEAD

FROM makeplane/plane-aio-community:${PLANE_VERSION}
ARG OFIS_PUBLIC_URL=https://projects.example.com
COPY --from=wrapper /wrapper/plane/supervisor.conf /etc/supervisor/conf.d/supervisor.conf
COPY --from=wrapper /wrapper/plane/railway_setup.py /app/backend/plane/db/management/commands/railway_setup.py
RUN rm -rf /app/web /app/admin /app/space/apps/space/build
COPY --from=builder /src/apps/web/build/client /app/web
COPY --from=builder /src/apps/admin/build/client /app/admin
COPY --from=builder /src/apps/space/build /app/space/apps/space/build
COPY backend.sh /ofis/backend.sh
COPY backend/ofis.py /ofis/backend/ofis.py
RUN apk add --no-cache --virtual .ofis-rebrand perl \
  && sh /ofis/backend.sh /app/backend "$OFIS_PUBLIC_URL" \
  && perl -0pi -e 's{(    handle_path /\* \{\n)}{$1        header Content-Security-Policy "frame-ancestors \x27self\x27 {\$OFIS_APP_ORIGIN}"\n}' /app/proxy/Caddyfile \
  && grep -q 'frame-ancestors' /app/proxy/Caddyfile \
  && apk del .ofis-rebrand && rm -rf /ofis
