# T01 spike results

Only results from real runs are recorded here.

## S10: Next.js scaffold, standalone image, rewrites

- Host: Node v26.7.0 (x86-64 under Rosetta), npm 11.19.0. Image: node:24-alpine (Node v24.22.3).
- Built with: Next 16.4.6 (Turbopack), React 19.3.0, TypeScript 5.9.3, Tailwind 4.3.3, @tanstack/react-query 5.108.4.
- `npm ci && npm run lint && npx tsc --noEmit && npm run build`: all pass, no warnings other than the Rosetta notice.
- `output: "standalone"` image builds (204MB), runs as user `node`, serves `/` with 200 on :3000; compose healthcheck (node fetch) goes healthy. Full stack via `docker compose up -d --build`: redis, chroma, api, worker, frontend all healthy; `/api/v1/ready` returned 200.
- `rewrites()` destination from `API_URL` is fixed at build time. Test: built with `API_URL=http://localhost:9101`, ran standalone `server.js` with `API_URL=http://localhost:9102`; a request to `/api/probe` hit the 9101 server (1 request) and 9102 got none. The Dockerfile therefore takes `API_URL` as a build arg (default `http://api:8000`); `localhost:3000/api/v1/health` proxied to the api container and returned 200.
- `create-next-app@16.4.6` generates `LayoutProps<"/">` (types emitted by `next build`/`typegen`), which fails a bare `tsc --noEmit` on a clean checkout, so the layout uses an explicit props type.

## S11: Attention Is All You Need paper (version, checksum, redistribution)

- Command: `python3 examples/download_transformer_paper.py`, then `shasum -a 256 examples/data/attention-is-all-you-need.pdf` (run 2026-11-29, host macOS).
- Version: the arXiv listing (https://arxiv.org/abs/1706.03762) shows v1 (12 Jun 2017) through v7; v7 is the latest. The script pins `https://arxiv.org/pdf/1706.03762v7`. The unversioned URL `https://arxiv.org/pdf/1706.03762` was served as `1706.03762v7.pdf` (Content-Disposition) and has the same sha256 as the v7 URL.
- sha256 (2,215,244 bytes, PDF 1.5): `bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697`, stored in `examples/transformer-paper.sha256`. The second run skipped the download. With a wrong checksum the script exited 1 and left no file (AC10).
- Redistribution: the PDF is not committed (`examples/data/` is git-ignored; only the checksum is). The listing links the license "arXiv.org perpetual, non-exclusive license" (https://arxiv.org/licenses/nonexclusive-distrib/1.0/), which lets arXiv distribute the paper but does not grant redistribution rights to others. Nobody here relies on it, because we download from arXiv on demand.
- Mockup: `python3 examples/extract_spec_svg.py` wrote the section 19 svg block to `docs/mockups/pipeline-original.svg` (6,526 bytes); `cmp` against line 365 of the spec shows identical bytes (AC13) and the file parses as XML. It was not opened in a browser.
- Verdict: pass.
