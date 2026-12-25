// The page of `agf start step` and its reminders for OpenCode, which has plugins in place of command hooks. Everything is decided in
// step-hook.py beside this file, as for the other hosts; here is only what differs. `agf install` names this file in the project's
// opencode.json: a .opencode/ folder would make OpenCode install packages at each start (over a minute, 1.19.6, tried on 2026-12-25).
// A plugin cannot hold the end of a turn. A question that is sent while the last text is just complete is still answered in the same turn;
// after session.idle it is only answered in the window, because `opencode run` is gone by then. So "you said it is fixed" is
// asked at the text, and "this step is not recorded" when the session is idle.
import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import { delimiter, isAbsolute, join } from "node:path";
import { fileURLToPath } from "node:url";

const HOOK = fileURLToPath(new URL("./step-hook.py", import.meta.url));
const OWN = fileURLToPath(new URL("../.tools/python3", import.meta.url));
// Looked up here and not by the system: Windows would first take a python.exe that lies in the project (review 2026-12-26).
const NAME = process.platform === "win32" ? "python.exe" : "python3";
const PYTHON = process.env.AGF_PYTHON || (existsSync(OWN) ? OWN : (process.env.PATH ?? "").split(delimiter).filter(isAbsolute).map((folder) => join(folder, NAME)).find(existsSync));
const TOOLS = { bash: "Bash", edit: "Edit", write: "Write", patch: "Edit", apply_patch: "Edit", multiedit: "Edit" };

export default {
  id: "agf.steps",
  async server({ client, directory }) {
    if (!PYTHON) return {};
    const page = new Map(), last = new Map(), asked = new Map(); // asked: what this turn was asked already, "fixed" or "end"
    // Whatever goes wrong here must not stop the conversation: no answer means nothing to say.
    const hook = (name, session, more = {}) => new Promise((resolve) => {
      const child = execFile(PYTHON, ["-B", HOOK, "opencode"], { cwd: directory, encoding: "utf8", timeout: 20000, windowsHide: true }, (error, out) => {
        try { resolve(JSON.parse(out)); } catch { resolve(null); }
      });
      child.stdin.on("error", () => {});
      child.stdin.end(JSON.stringify({ hook_event_name: name, session_id: session, cwd: directory, ...more }));
    });
    const say = async (session, text, about) => {
      asked.set(session, about);
      try { await client.session.promptAsync({ path: { id: session }, body: { parts: [{ type: "text", text, synthetic: true }] } }); } catch { /* the session is gone */ }
    };
    return {
      "chat.message": async ({ sessionID }, { parts }) => {
        if (parts?.some((part) => part.type === "text" && part.text?.startsWith("[agf]"))) return; // our own question
        asked.delete(sessionID);
        if (!page.has(sessionID)) page.set(sessionID, (await hook("SessionStart", sessionID))?.hookSpecificOutput?.additionalContext ?? "");
      },
      "experimental.chat.system.transform": async ({ sessionID }, output) => {
        if (page.get(sessionID)) output.system.push(page.get(sessionID));
      },
      "tool.execute.before": async ({ tool, sessionID }, { args }) => {
        if (!TOOLS[tool]) return;
        const answer = (await hook("PreToolUse", sessionID, { tool_name: TOOLS[tool], tool_input: args ?? {} }))?.hookSpecificOutput;
        if (answer?.permissionDecision === "deny") throw new Error(answer.permissionDecisionReason);
      },
      "experimental.text.complete": async ({ sessionID }, { text }) => {
        last.set(sessionID, text ?? "");
        if (asked.has(sessionID) || !page.has(sessionID)) return;
        const answer = await hook("TextComplete", sessionID, { last_assistant_message: text ?? "" });
        if (answer?.reason) await say(sessionID, answer.reason, "fixed");
      },
      event: async ({ event }) => {
        const session = event?.properties?.sessionID;
        if (event?.type !== "session.idle" || !page.has(session)) return;
        const had = asked.get(session); // after "fixed" the step can still be missing; only that is asked then
        const answer = await hook("Stop", session, { last_assistant_message: had ? "" : last.get(session) ?? "", stop_hook_active: had === "end" });
        if (answer?.reason) await say(session, answer.reason, "end");
      },
    };
  },
};
