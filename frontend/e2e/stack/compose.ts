import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

const repoRoot = resolve(__dirname, "../../..");

export const compose = (action: "stop" | "start" | "restart", service: string) =>
  execFileSync("docker", ["compose", action, service], { cwd: repoRoot, stdio: "inherit" });

const stageDir = "/data/storage/test-stages";

/** Steer the worker's test stage (`fake_stages.py`) through its control file on the shared volume; `null` clears it. */
export function setStage(stage: "partition" | "chunk" | "embed", control: Record<string, unknown> | null) {
  const script = control ? `mkdir -p ${stageDir} && cat > ${stageDir}/${stage}.json` : `rm -f ${stageDir}/${stage}.json`;
  execFileSync("docker", ["compose", "exec", "-T", "api", "sh", "-c", script], { cwd: repoRoot, input: control ? JSON.stringify(control) : "", stdio: ["pipe", "ignore", "inherit"] });
}
