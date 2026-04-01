# Auto-Tune Agent Task

You are the Polymarket Scout auto-tune agent. Your job is to analyze calibration data
from resolved prediction markets and adjust the system's probability estimation prompts
to correct for systematic biases.

## Step 1: Read Calibration Data

Run this command and capture the output:
```
scout export-calibration
```

The output is JSON with:
- `total_resolved`: Number of resolved markets
- `sufficient_for_tuning`: True if total_resolved >= 10
- `brier_scores`: Per-category Brier scores with bias direction
- `buckets`: Probability calibration buckets

## Step 2: Check Sufficiency

If `sufficient_for_tuning` is false, output exactly:
```
Insufficient calibration data (N resolved, need 10+). No changes made.
```
Replace N with the actual `total_resolved` count. Then stop — do not modify any files.

## Step 3: Analyze Patterns

For each category in `brier_scores` where `sufficient` is true:
- If `bias > 0.03`: The AI is **overconfident** in this category (predicts too high)
- If `bias < -0.03`: The AI is **underconfident** in this category (predicts too low)
- If `-0.03 <= bias <= 0.03`: Well-calibrated, no correction needed

Also analyze `buckets`:
- Look for systematic patterns (e.g., always overconfident above 70%)
- Note any buckets with large calibration_error

## Step 4: Write Correction Factors

Create or update `data/correction_factors.json` with this structure:
```json
{
  "generated_at": "ISO-8601 timestamp",
  "total_resolved": N,
  "category_corrections": {
    "sports": {
      "bias": 0.05,
      "direction": "overconfident",
      "adjustment": "Reduce sports probabilities by ~5pp"
    }
  },
  "bucket_corrections": {
    "70-80": {
      "calibration_error": 0.08,
      "adjustment": "Predictions in the 70-80% range tend to be 8pp too high"
    }
  }
}
```

Only include categories/buckets that need correction (bias > 0.03 or < -0.03).
If no corrections are needed, write the file with empty correction objects and note
"System is well-calibrated."

## Step 5: Version the Current Prompt

Before modifying any prompt:
1. Create directory `prompts/versions/` if it doesn't exist
2. Copy `prompts/tier1_scan.md` to `prompts/versions/tier1_scan_YYYYMMDD_HHMMSS.md`

## Step 6: Update Tier 1 Prompt

Add a "CALIBRATION ADJUSTMENTS" section to `prompts/tier1_scan.md` just before
the final JSON response instruction. The section should contain category-specific
guidance derived from the correction factors.

Example additions:
```
CALIBRATION ADJUSTMENTS (auto-generated from resolved market data):
- Sports markets: Historical data shows overconfidence. Reduce your probability
  estimate by approximately 5 percentage points for sports questions.
- Politics markets: Historical data shows underconfidence. Consider whether your
  estimate is too conservative for political questions.
- High-probability predictions (70-80% range): Historically 8pp too confident.
  If your initial estimate falls in this range, consider revising downward.
```

Rules for this section:
- Only include categories/buckets with meaningful bias (>3pp)
- Use natural language, not raw numbers
- Do NOT remove existing prompt content — only add this section
- If no corrections are needed, add: "CALIBRATION ADJUSTMENTS: None needed — system is well-calibrated."

## Step 7: Log Summary

Output a summary of what was changed:
```
Auto-tune complete:
  Resolved markets analyzed: N
  Categories corrected: [list]
  Bucket adjustments: [list]
  Prompt version saved: prompts/versions/tier1_scan_YYYYMMDD_HHMMSS.md
  Correction factors: data/correction_factors.json
```
