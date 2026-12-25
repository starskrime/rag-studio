# Third-party notices

RAG Studio is licensed under the GNU Affero General Public License, version 3 only ([LICENSE](LICENSE)). It uses the software below, which stays under its own licences. This repository contains none of it: package managers and Docker download it when you build.

The list covers direct runtime dependencies, container images and the sample paper, as locked on 2026-12-22. Licences were read from the installed package metadata unless a note says otherwise. "Not verified" means that no licence statement was found or checked. This is a record of what was read, not legal advice.

## Python packages

| Package | Version | Licence |
|---|---|---|
| alembic | 1.20.1 | MIT |
| celery | 5.7.0 | BSD-3-Clause |
| chromadb | 1.5.9 | Apache-2.0 |
| fastapi | 0.165.0 | MIT |
| huggingface-hub | 2.5.0 | Apache-2.0 |
| langchain-chroma | 1.2.0 | MIT |
| langchain-classic | 1.1.0 | MIT |
| langchain-core | 1.8.5 | MIT |
| langchain-openai | 1.8.5 | MIT |
| langchain-text-splitters | 1.2.0 | MIT |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.3 | MIT |
| PyMuPDF | 2.2 | AGPL-3.0, or a commercial licence from Artifex |
| python-multipart | 0.0.34 | Apache-2.0 |
| redis | 8.2.0 | MIT |
| SQLAlchemy | 2.1.9 | MIT |
| tiktoken | 0.14.0 | MIT |
| unstructured | 0.27.38 | Apache-2.0 |
| unstructured-client (worker only) | 0.47.0 | MIT |
| unstructured-inference (worker only) | 1.6.18 | Apache-2.0 |
| unstructured.pytesseract (worker only) | 0.3.15 | Apache-2.0 |
| uvicorn | 0.55.0 | BSD-3-Clause |

- PyMuPDF installs two companion packages, `pymupdf4llm` 2.2 and `pymupdf-layout` 2.2, that declare no licence. In this version they contain only metadata: the code is inside the PyMuPDF package, which carries the licence above. On PyPI, the `pymupdf-layout` releases we checked up to 1.28.0 are PolyForm Noncommercial or commercial, 1.28.2 is AGPL-3.0 or commercial, and 2.0 to 2.2 declare none. Check this again before changing the PyMuPDF version.
- Some indirect dependencies use MPL-2.0: certifi, orjson, pikepdf and tqdm. pi-heif declares BSD-3-Clause and also carries an LGPL-3.0 classifier.

### NVIDIA packages in the worker image

PyTorch, an indirect dependency of the worker, installs NVIDIA CUDA libraries on Linux through `cuda-toolkit`. 15 of the installed packages declare a proprietary NVIDIA licence. This repository does not ship them, and this Compose stack runs the models on the CPU. **Review those terms before you distribute a built worker image.** The API image does not contain them.

## npm packages

| Package | Version | Licence |
|---|---|---|
| @tanstack/react-query | 5.108.4 | MIT |
| class-variance-authority | 0.7.1 | Apache-2.0 |
| clsx | 2.1.1 | MIT |
| diff | 9.0.0 | BSD-3-Clause |
| dompurify | 3.5.0 | MPL-2.0 or Apache-2.0 |
| katex | 0.16.47 | MIT |
| lucide-react | 1.84.0 | ISC |
| next | 16.4.6 | MIT |
| radix-ui | 1.8.1 | MIT |
| react, react-dom | 19.3.0 | MIT |
| react-markdown | 10.1.0 | MIT |
| react-pdf | 11.1.0 | MIT |
| react-resizable-panels | 4.27.0 | MIT |
| recharts | 3.10.1 | MIT |
| rehype-katex | 7.0.1 | MIT |
| rehype-sanitize | 6.0.0 | MIT |
| remark-gfm | 4.0.1 | MIT |
| remark-math-extended | 6.1.1 | MIT |
| tailwind-merge | 3.7.1 | MIT |
| tw-animate-css | 1.4.0 | MIT |

Next.js optionally installs `sharp` with libvips binaries, which are LGPL-3.0-or-later; the built frontend image contains them. `caniuse-lite`, also indirect, is CC-BY-4.0.

## Container images and system packages

| Component | Version | Licence | Read from |
|---|---|---|---|
| Redis | 8.12.0 | RSALv2, SSPLv1 or AGPL-3.0, at your choice | source repository, tag 8.12.0 |
| Chroma | 1.5.9 | Apache-2.0 | source repository, tag 1.5.9 |
| llama.cpp server | b13043 | MIT | source repository, tag b13043 |
| Node.js (`node:24-alpine`) | 24.24.0 | MIT, plus bundled components | source repository, tag v24.0.0 |
| uv | 0.13.10 | MIT (the repository also has an Apache-2.0 option, not checked) | source repository, `LICENSE-MIT` |
| Python (`python:3.12-slim`) | 3.12 | Not verified | |
| Poppler utilities (worker) | Debian package | GPL-2.0 or GPL-3.0, with some Apache-2.0 parts | Debian copyright file |
| Tesseract OCR (worker) | Debian package | Apache-2.0, with some MIT parts | Debian copyright file |
| libmagic, libGL, GLib (worker) | Debian packages | Several, see `/usr/share/doc/*/copyright` in the image | Debian copyright files |

The other Alpine and Debian packages in the base images are not listed.

## Models

Partitioning and local embedding models are downloaded at run time and are not in this repository. The PyMuPDF layout package also ships small ONNX models inside its wheel, so the API and worker images contain those. Their licences are **not verified** here: read the model card of each model you use.

## Sample paper

The examples and the measured results use this paper:

> Ashish Vaswani, Noam Shazeer, Niki Parmar, Jakob Uszkoreit, Llion Jones, Aidan N. Gomez, Łukasz Kaiser, Illia Polosukhin. "Attention Is All You Need". arXiv:1706.03762v7. <https://arxiv.org/abs/1706.03762v7>

arXiv distributes it under its non-exclusive licence, which gives this project no right to redistribute it. The PDF is therefore not in the repository: `examples/download_transformer_paper.py` downloads it from arXiv and checks its hash. The screenshots and the demo video show small parts of it to illustrate citations. The paper is not covered by this project's licence.
