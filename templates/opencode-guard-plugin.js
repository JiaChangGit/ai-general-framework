// agf guard for OpenCode (ai-general-framework, Phase 6). OpenCode has no command hook, only in-process
// plugins, so this plugin hands every tool call to the same guard script that Claude Code, Codex CLI and
// Gemini CLI call, and blocks the call when the guard refuses (exit code 2). If the guard cannot run, the
// call is blocked too: an unchecked call is never let through.
// Install: `agf integration template opencode-guard-plugin` fills in FRAMEWORK and writes this file to ~/.config/opencode/plugin/.
// CONFIG may stay empty; it names a guard configuration, for example one with folders to protect.
import { spawnSync } from "node:child_process";

const HOOK = "FRAMEWORK/templates/claude-guard-hook.py";
const CONFIG = "";
const PYTHON = process.env.AGF_PYTHON || (process.platform === "win32" ? "python" : "python3");

export const AgfGuard = async ({ directory }) => ({
  "tool.execute.before": async (input, output) => {
    const event = { tool: input.tool, args: output.args, cwd: directory, session_id: input.sessionID };
    const result = spawnSync(PYTHON, [HOOK, "--host", "opencode", ...(CONFIG ? [CONFIG] : [])], {
      input: JSON.stringify(event), encoding: "utf8", timeout: 10000, windowsHide: true,
    });
    if (result.status !== 0) {
      throw new Error((result.stderr || "").trim() || `agf guard could not check this call (${result.error?.message || "no exit code"})`);
    }
  },
});
