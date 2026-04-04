---
phase: quick-9
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/context_engine.py
  - scout/debate.py
  - scout/config.py
  - pyproject.toml
autonomous: true
requirements: [QUICK-9]

must_haves:
  truths:
    - "context_engine.py calls claude CLI subprocess instead of anthropic SDK"
    - "debate.py calls claude CLI subprocess for all three agents (bear, bull, calibrator)"
    - "No import anthropic anywhere in scout/ source files"
    - "py -m scout.context_engine and py -m scout.debate still work via CLI"
    - "asyncio.to_thread parallelism preserved for bear/bull agents"
  artifacts:
    - path: "scout/context_engine.py"
      provides: "CLI-based context aggregation"
      contains: "subprocess.Popen"
    - path: "scout/debate.py"
      provides: "CLI-based adversarial debate agents"
      contains: "subprocess.Popen"
  key_links:
    - from: "scout/context_engine.py"
      to: "claude CLI"
      via: "subprocess.Popen with stdin pipe"
      pattern: "subprocess\\.Popen.*claude"
    - from: "scout/debate.py"
      to: "claude CLI"
      via: "subprocess.Popen with stdin pipe"
      pattern: "subprocess\\.Popen.*claude"
---

<objective>
Refactor v2.0 pipeline modules (context_engine.py, debate.py) from Anthropic SDK direct API calls to Claude CLI subprocess invocation, matching the established pattern in scout/analysis/claude_runner.py.

Purpose: The project runs on Claude Max plan via CLI only — no API keys. The v1.x pipeline already works via CLI subprocess; v2.0 modules need the same pattern.
Output: Both v2.0 modules use Claude CLI, anthropic SDK dependency removed.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@scout/analysis/claude_runner.py (reference pattern for CLI subprocess invocation)
@scout/context_engine.py (target: replace anthropic SDK with CLI subprocess)
@scout/debate.py (target: replace anthropic SDK with CLI subprocess)

<interfaces>
<!-- Reference pattern from scout/analysis/claude_runner.py -->
<!-- Executor should replicate this CLI invocation pattern exactly -->

```python
# From scout/analysis/claude_runner.py — the established CLI subprocess pattern:
import shutil
import subprocess
import platform

_CLAUDE_BIN = shutil.which("claude") or "claude"
_IS_WINDOWS = platform.system() == "Windows"

cmd = [
    _CLAUDE_BIN,
    "-p",
    "--model", model,
    "--output-format", "json",
    "--dangerously-skip-permissions",
]

proc = subprocess.Popen(
    cmd,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    encoding="utf-8",
    shell=_IS_WINDOWS,
)
stdout, stderr = proc.communicate(input=prompt, timeout=300)

# Parse the CLI JSON wrapper: {"result": "...", "input_tokens": N, ...}
data = json.loads(stdout)
result_text = data.get("result", "")
# Then parse inner JSON from result_text
```

Key details:
- `--output-format json` wraps response in `{"result": "...", "input_tokens": N, "output_tokens": N, "total_cost_usd": 0.0}`
- The `result` field is a string containing the LLM's actual text output
- `_extract_json()` from claude_runner.py handles markdown fences, preamble
- `shell=_IS_WINDOWS` required for Windows .cmd resolution
- `_CLAUDE_BIN = shutil.which("claude") or "claude"` for Windows path resolution
- System prompt goes into the `-p` stdin prompt (prepend it), no separate `--system` flag
- No `--tools` flag for web search — just instruct the model to search in the prompt text
- Model names: "sonnet" for Sonnet, "opus" for Opus (short names work in CLI)
</interfaces>
</context>

<tasks>

<task type="auto">
  <name>Task 1: Refactor context_engine.py and debate.py from Anthropic SDK to CLI subprocess</name>
  <files>scout/context_engine.py, scout/debate.py</files>
  <action>
  **context_engine.py changes:**
  1. Remove `import anthropic` — replace with `import json, subprocess, shutil, platform` (json/re already imported)
  2. Add module-level constants (same as claude_runner.py pattern):
     ```python
     _CLAUDE_BIN = shutil.which("claude") or "claude"
     _IS_WINDOWS = platform.system() == "Windows"
     _TIMEOUT = 300
     ```
  3. Change `_MODEL` from "claude-sonnet-4-20250514" to "sonnet" (CLI short name)
  4. Rewrite `_parse_response(response)` to `_parse_response(raw_text: str) -> ContextReport` — accepts the string from CLI result field instead of Anthropic response object. Remove the content-block iteration; just call `_extract_json(raw_text)` directly. Keep all field validation and clamping logic.
  5. Rewrite `_call_api()` inside `generate_context_report()`:
     - Build prompt by prepending SYSTEM_PROMPT to user_prompt (separated by newlines), since CLI has no `--system` flag
     - Add instruction in prompt: "Search the web for recent news relevant to this market before responding."
     - Use subprocess.Popen pattern from claude_runner.py (cmd, stdin pipe, communicate with timeout)
     - Parse CLI JSON wrapper: `json.loads(stdout)` -> extract `data["result"]` -> pass to `_parse_response()`
     - Handle timeout (subprocess.TimeoutExpired) and non-zero exit code with clear error messages
     - Keep the function name `_call_api` and the `asyncio.to_thread(_call_api)` wrapper
  6. Remove `_MAX_SEARCH_USES` constant (SDK-specific, not applicable to CLI)

  **debate.py changes:**
  1. Remove `import anthropic` — replace with `import json, subprocess, shutil, platform`
  2. Add module-level constants:
     ```python
     _CLAUDE_BIN = shutil.which("claude") or "claude"
     _IS_WINDOWS = platform.system() == "Windows"
     _TIMEOUT = 300
     ```
  3. Change `_MODEL` from "claude-opus-4-20250514" to "opus" (CLI short name)
  4. Rewrite `_compute_agent_usage(response)` to `_compute_agent_usage(cli_data: dict) -> AgentUsage` — extract input_tokens, output_tokens from the CLI JSON wrapper dict (keys: "input_tokens", "output_tokens", "total_cost_usd"). Use total_cost_usd directly from CLI if present, else compute from token counts.
  5. Rewrite all three `_parse_*_response` functions to accept `raw_text: str` instead of Anthropic response objects:
     - `_parse_bear_response(raw_text: str) -> BearCase` — call `_extract_json(raw_text)`, keep field validation + clamping
     - `_parse_bull_response(raw_text: str) -> BullCase` — same pattern
     - `_parse_calibrator_response(raw_text: str) -> dict` — same pattern
     Remove the content-block iteration from all three (that was SDK-specific).
  6. Create a shared helper `_call_cli(system_prompt: str, user_prompt: str, model: str = _MODEL) -> tuple[str, dict]` that:
     - Builds full prompt = system_prompt + "\n\n" + user_prompt
     - Runs subprocess.Popen with the claude CLI pattern
     - Returns (result_text, cli_data_dict) where result_text is data["result"] and cli_data_dict is the full parsed JSON
     - Raises ValueError on timeout or non-zero exit
  7. Rewrite `_run_bear`, `_run_bull`, `_run_calibrator` inner `_call_api()` functions to use `_call_cli()`:
     - `_run_bear`: `result_text, cli_data = _call_cli(BEAR_SYSTEM_PROMPT, user_prompt)` then parse
     - `_run_bull`: `result_text, cli_data = _call_cli(BULL_SYSTEM_PROMPT, user_prompt)` then parse
     - `_run_calibrator`: `result_text, cli_data = _call_cli(CALIBRATOR_SYSTEM_PROMPT, user_prompt)` then parse
     - Keep `asyncio.to_thread()` wrappers for all three
  8. For Bear/Bull prompts, add web search instruction since CLI does not have a `--tools` flag:
     "Use web search to find supporting evidence before responding."
     (Already in the system prompts — verify and keep. The CLI model will use its built-in search capability.)
  9. Rewrite retry helpers `_run_bear_with_retry` and `_run_bull_with_retry`:
     - Replace `except anthropic.APIError` with `except (ValueError, subprocess.TimeoutExpired, OSError)` for CLI failure modes
  10. Remove `_MAX_SEARCH_USES` constant (SDK-specific)
  11. Remove `_OPUS_INPUT_COST_PER_MTOK` and `_OPUS_OUTPUT_COST_PER_MTOK` constants (CLI provides total_cost_usd directly)
  </action>
  <verify>
    <automated>python -c "from scout.context_engine import generate_context_report, ContextReport, _extract_json; print('context_engine imports OK')" && python -c "from scout.debate import run_debate, DebateResult, BearCase, BullCase, AgentUsage; print('debate imports OK')"</automated>
  </verify>
  <done>Both modules import cleanly with no anthropic dependency. All public interfaces (generate_context_report, run_debate, ContextReport, DebateResult, BearCase, BullCase, AgentUsage) preserved. subprocess.Popen pattern matches claude_runner.py. asyncio.to_thread parallelism preserved.</done>
</task>

<task type="auto">
  <name>Task 2: Remove anthropic SDK dependency and clean up config</name>
  <files>pyproject.toml, scout/config.py</files>
  <action>
  1. **pyproject.toml**: Remove `"anthropic>=0.20"` from the dependencies list (line 14). No other files import it (confirmed by grep).
  2. **scout/config.py**: Remove the `anthropic_api_key` field from the Settings dataclass (lines 57-59). This field is no longer used — context_engine and debate now use CLI subprocess which authenticates via `claude` CLI's own auth, not an API key.
  3. Do NOT touch .env file (contains user secrets, should not be modified by automation). The ANTHROPIC_API_KEY in .env will simply be ignored.
  </action>
  <verify>
    <automated>python -c "from scout.config import Settings, get_settings; s = get_settings(); assert not hasattr(s, 'anthropic_api_key'), 'anthropic_api_key should be removed'; print('config OK')" && python -c "import ast; tree = ast.parse(open('pyproject.toml').read().split('[project]')[0]); print('pyproject parse check skipped')" && grep -c "anthropic" pyproject.toml; test $? -eq 1 && echo "anthropic removed from pyproject.toml"</automated>
  </verify>
  <done>anthropic SDK removed from pyproject.toml dependencies. anthropic_api_key removed from Settings dataclass. No import anthropic remains in any scout/ source file.</done>
</task>

</tasks>

<verification>
1. `grep -r "import anthropic" scout/` returns zero matches
2. `grep "anthropic" pyproject.toml` returns zero matches
3. `python -c "from scout.context_engine import generate_context_report"` succeeds
4. `python -c "from scout.debate import run_debate"` succeeds
5. `python -c "from scout.config import get_settings; s = get_settings()"` succeeds without anthropic_api_key
</verification>

<success_criteria>
- Zero `import anthropic` or `from anthropic` in scout/ directory
- context_engine.py uses subprocess.Popen + claude CLI (matching claude_runner.py pattern)
- debate.py uses subprocess.Popen + claude CLI for all three agents
- asyncio.to_thread parallelism preserved for bear/bull in debate.py
- All public interfaces unchanged (ContextReport, DebateResult, BearCase, BullCase, AgentUsage)
- anthropic removed from pyproject.toml dependencies
- anthropic_api_key removed from Settings dataclass
</success_criteria>

<output>
After completion, create `.planning/quick/9-refactor-v2-0-pipeline-from-anthropic-sd/9-SUMMARY.md`
</output>
