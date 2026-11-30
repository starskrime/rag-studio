import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

const repoRoot = resolve(__dirname, "../../..");

export const compose = (action: "stop" | "start" | "restart", service: string) =>
  execFileSync("docker", ["compose", action, service], { cwd: repoRoot, stdio: "inherit" });
