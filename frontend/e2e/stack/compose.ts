import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

const repoRoot = resolve(__dirname, "../../..");

const compose = (action: "stop" | "start", service: string) =>
  execFileSync("docker", ["compose", action, service], { cwd: repoRoot, stdio: "inherit" });

export const composeStop = (service: string) => compose("stop", service);
export const composeStart = (service: string) => compose("start", service);
