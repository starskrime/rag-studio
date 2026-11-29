# T01 spike results

Only results from real runs are recorded here.

## S10: Next.js scaffold, standalone image, rewrites

- Host: Node v26.7.0 (x86-64 under Rosetta), npm 11.19.0. Image: node:24-alpine (Node v24.22.3).
- Built with: Next 16.4.6 (Turbopack), React 19.3.0, TypeScript 5.9.3, Tailwind 4.3.3, @tanstack/react-query 5.108.4.
- `npm ci && npm run lint && npx tsc --noEmit && npm run build`: all pass, no warnings other than the Rosetta notice.
- `output: "standalone"` image builds (204MB), runs as user `node`, serves `/` with 200 on :3000; compose healthcheck (node fetch) goes healthy. Full stack via `docker compose up -d --build`: redis, chroma, api, worker, frontend all healthy; `/api/v1/ready` returned 200.
- `rewrites()` destination from `API_URL` is fixed at build time. Test: built with `API_URL=http://localhost:9101`, ran standalone `server.js` with `API_URL=http://localhost:9102`; a request to `/api/probe` hit the 9101 server (1 request) and 9102 got none. The Dockerfile therefore takes `API_URL` as a build arg (default `http://api:8000`); `localhost:3000/api/v1/health` proxied to the api container and returned 200.
- `create-next-app@16.4.6` generates `LayoutProps<"/">` (types emitted by `next build`/`typegen`), which fails a bare `tsc --noEmit` on a clean checkout, so the layout uses an explicit props type.
