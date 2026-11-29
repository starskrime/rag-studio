"""S6/S8 image facts that only the host can read (needs the compose stack up): tags on Docker Hub, tools in the
chroma image, the healthcheck probe from compose.yaml. Stdlib only: run it with the host's python3.

    python3 backend/spikes/s06_image_checks.py
"""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ["docker", "compose", "-f", str(ROOT / "compose.yaml")]


def sh(*cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, check=False)


def platforms(image: str) -> list[str]:
    manifest = json.loads(sh("docker", "manifest", "inspect", image).stdout)
    return [
        f"{m['platform']['os']}/{m['platform']['architecture']}"
        for m in manifest["manifests"]
    ]


def chroma_exec(script: str) -> subprocess.CompletedProcess:
    return sh(*COMPOSE, "exec", "-T", "chroma", "bash", "-c", script)


def probe(path: str) -> int:
    return chroma_exec(
        f"exec 3<>/dev/tcp/localhost/8000 && printf 'GET {path} HTTP/1.0\\r\\n\\r\\n' >&3"
        " && head -n1 <&3 | grep -q ' 200 '"
    ).returncode


result = {
    "chroma_1.5.9_platforms": platforms("chromadb/chroma:1.5.9"),
    "redis_8.12.0_platforms": platforms("redis:8.12.0"),
    "redis_server_version": sh(
        *COMPOSE, "exec", "-T", "redis", "redis-server", "--version"
    ).stdout.strip(),
    "chroma_command_v_exit_codes": {
        tool: chroma_exec(f"command -v {tool}").returncode
        for tool in ("bash", "curl", "python3", "wget")
    },
    "healthcheck_probe_exit_code": {
        "/api/v2/heartbeat": probe("/api/v2/heartbeat"),
        "/api/v2/nope": probe("/api/v2/nope"),
    },
    "chroma_health_status": sh(
        *COMPOSE, "ps", "chroma", "--format", "{{.Health}}"
    ).stdout.strip(),
}
out = ROOT / "examples" / "data" / "spike-results" / "s06-image.json"
out.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
