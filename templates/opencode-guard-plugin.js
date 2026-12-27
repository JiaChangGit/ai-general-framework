// agf guard for OpenCode (ai-general-framework, Phase 6). OpenCode has no command hook, only in-process
// plugins, so this plugin hands every tool call to the same guard script that Claude Code, Codex CLI and
// Gemini CLI call, and blocks the call when the guard refuses (exit code 2). If the guard cannot run, the
// call is blocked too: an unchecked call is never let through.
// Install: `agf install template opencode-guard-plugin` fills in FRAMEWORK and writes this file to ~/.config/opencode/plugin/.
// CONFIG may stay empty; it names a guard configuration, for example one with folders to protect.
import { spawnSync } from "node:child_process";

const HOOK = "FRAMEWORK/templates/claude-guard-hook.py";
const CONFIG = "";
const PYTHON = process.env.AGF_PYTHON || (process.platform === "win32" ? "python" : "python3");

// The computer that each conversation's model runs on: OpenCode takes any model, so its own name says nothing about who reads the files.
const address = new Map();

const judge = (event) => {
  const result = spawnSync(PYTHON, [HOOK, "--host", "opencode", ...(CONFIG ? [CONFIG] : [])], {
    input: JSON.stringify(event), encoding: "utf8", timeout: 10000, windowsHide: true,
  });
  if (result.status !== 0) {
    throw new Error((result.stderr || "").trim() || `agf guard could not check this call (${result.error?.message || "no exit code"})`);
  }
};

export const AgfGuard = async ({ directory }) => ({
  // Right before each request to a model: a strict project stops one that may not see it, before anything is sent.
  "chat.params": async ({ sessionID, model, provider }) => {
    address.set(sessionID, provider?.options?.baseURL || model?.api?.url || "https://unknown.invalid");
    judge({ hook_event_name: "UserPromptSubmit", cwd: directory, session_id: sessionID, model_address: address.get(sessionID) });
  },
  "tool.execute.before": async (input, output) => {
    judge({ tool: input.tool, args: output.args, cwd: directory, session_id: input.sessionID, model_address: address.get(input.sessionID) });
  },
});
