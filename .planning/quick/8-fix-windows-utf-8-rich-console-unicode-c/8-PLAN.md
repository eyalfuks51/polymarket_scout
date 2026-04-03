---
phase: quick-8
plan: 1
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/logging_setup.py
  - scout/cli/display.py
  - scout/cli/bridge.py
autonomous: true
requirements: [QUICK-8]
must_haves:
  truths:
    - "scout scan completes without UnicodeEncodeError on Windows cp1252 terminals"
    - "Market names with non-ASCII characters (e.g. Czech, accented) display or gracefully degrade"
    - "Log file output remains unaffected (already UTF-8)"
  artifacts:
    - path: "scout/logging_setup.py"
      provides: "UTF-8 stdout/stderr wrapper for Windows"
      contains: "io.TextIOWrapper"
    - path: "scout/cli/display.py"
      provides: "safe_text() sanitizer for Rich table content"
      exports: ["safe_text"]
    - path: "scout/cli/bridge.py"
      provides: "try/except UnicodeEncodeError wrappers on console.print calls"
      contains: "UnicodeEncodeError"
  key_links:
    - from: "scout/logging_setup.py"
      to: "sys.stdout"
      via: "io.TextIOWrapper UTF-8 replacement at import time"
      pattern: "TextIOWrapper.*utf-8"
    - from: "scout/cli/bridge.py"
      to: "scout/cli/display.py"
      via: "safe_text() used on market question strings"
      pattern: "safe_text"
---

<objective>
Fix Windows UnicodeEncodeError crash when Rich console prints market names containing non-ASCII characters (e.g. Czech diacritics) on cp1252 terminals.

Purpose: `scout scan` crashes at the final Rich table output on Windows when market names contain characters outside cp1252. Three layers of defense: force UTF-8 stdout, sanitize display text, and catch remaining encoding errors.
Output: Crash-free console output on Windows for all market names.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@scout/logging_setup.py
@scout/cli/display.py
@scout/cli/bridge.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Force UTF-8 stdout/stderr and add safe_text sanitizer</name>
  <files>scout/logging_setup.py, scout/cli/display.py</files>
  <action>
**scout/logging_setup.py** — Add UTF-8 stdout/stderr wrapper at the TOP of the module, before any other code runs. This is the primary fix since logging_setup is imported early by the CLI entry points.

Add ABOVE the existing imports (after `from __future__`):
```python
import io
import sys

# Force UTF-8 on Windows consoles to prevent Rich UnicodeEncodeError.
# Windows terminals default to cp1252 which cannot encode non-ASCII market names.
# errors="replace" ensures we never crash — worst case a character becomes "?".
if sys.platform == "win32":
    if hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "buffer"):
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
```

The `hasattr` guard prevents errors if stdout/stderr has already been wrapped or is not a real stream (e.g. during testing).

**scout/cli/display.py** — Add a `safe_text()` function at module level (after imports, before `build_scan_table`):
```python
def safe_text(text: str) -> str:
    """Replace non-ASCII chars that may crash Windows cp1252 console."""
    return text.encode("ascii", errors="replace").decode("ascii")
```

Then use `safe_text()` on the `question` variable in `build_scan_table()` — change line ~51 from:
```python
question = rec.get("question", "")
```
to:
```python
question = safe_text(rec.get("question", ""))
```

This is Layer 2 defense — even if Layer 1 (UTF-8 stdout) works, the sanitizer ensures no encoding surprises in the table content.
  </action>
  <verify>
    <automated>python -c "from scout.logging_setup import setup_logging; from scout.cli.display import safe_text; assert safe_text('Kdo bude p\u0159\u00ed\u0161t\u00ed?') == 'Kdo bude p??t?'; print('OK')"</automated>
  </verify>
  <done>logging_setup.py forces UTF-8 on Windows stdout/stderr at import time. display.py exports safe_text() and uses it on market question strings in build_scan_table().</done>
</task>

<task type="auto">
  <name>Task 2: Wrap Rich console.print calls with UnicodeEncodeError fallback</name>
  <files>scout/cli/bridge.py</files>
  <action>
Add try/except UnicodeEncodeError wrappers around the major Rich console.print blocks in bridge.py. These are the Layer 3 catch-all — if UTF-8 wrapping and safe_text both fail, we log a warning instead of crashing.

Target the high-traffic console.print calls — the ones that display market data with user-facing question text. There are many console.print calls in bridge.py; focus on the ones most likely to contain non-ASCII market names:

1. **_run_scan_v2 function** (~line 471): Wrap `console.print(table)` and the summary line after it:
```python
try:
    console.print(table)
except UnicodeEncodeError:
    logger.warning("Console encoding error printing scan table — results in log file")
```

2. **_run_analyze_v2 function** (~line 256): Wrap the Panel print for market info:
```python
try:
    console.print(Panel(info_table, title="[bold]Market Info[/bold]", border_style="cyan"))
except UnicodeEncodeError:
    logger.warning("Console encoding error printing market info — results in log file")
```

3. **scan command** (~line 519): Wrap the `Console().print(build_scan_table(...))` call:
```python
try:
    Console().print(build_scan_table(...))
except UnicodeEncodeError:
    logger.warning("Console encoding error printing scan table — results in log file")
```

4. **paper-trades and paper-resolve commands** (~lines 888, 961): Wrap table prints similarly.

Also add `import logging` at top if not present, and get a logger:
```python
logger = logging.getLogger("scout.cli.bridge")
```

Additionally, import safe_text from display.py and apply it to market question strings where they are used in Rich Text/Panel content within bridge.py — specifically in _run_analyze_v2 where `report.market_data.question` is displayed, and in _run_scan_v2 where question text appears in table rows. Use `safe_text(question_text)` on these.

Import at top of bridge.py:
```python
from scout.cli.display import safe_text
```
  </action>
  <verify>
    <automated>python -c "from scout.cli.bridge import _run_scan_v2, _run_analyze_v2; print('Import OK')"</automated>
  </verify>
  <done>All major console.print calls in bridge.py wrapped with UnicodeEncodeError try/except fallback. Market question strings passed through safe_text() before Rich display. Three layers of defense active: UTF-8 stdout (Layer 1), safe_text sanitizer (Layer 2), try/except fallback (Layer 3).</done>
</task>

</tasks>

<verification>
Run the full import chain to confirm no syntax errors:
```bash
python -c "from scout.cli.bridge import scan, analyze; from scout.cli.display import safe_text, build_scan_table; print('All imports OK')"
```

Test safe_text with non-ASCII input:
```bash
python -c "from scout.cli.display import safe_text; print(safe_text('Kdo bude pristi prezident Ceske republiky?'))"
```
</verification>

<success_criteria>
- scout scan no longer crashes with UnicodeEncodeError on Windows cp1252 terminals
- Non-ASCII market names either display correctly (Layer 1 UTF-8) or degrade gracefully to "?" replacements (Layer 2 safe_text)
- Any remaining encoding errors are caught and logged instead of crashing (Layer 3 try/except)
- Log file output unaffected
</success_criteria>

<output>
After completion, create `.planning/quick/8-fix-windows-utf-8-rich-console-unicode-c/8-SUMMARY.md`
</output>
