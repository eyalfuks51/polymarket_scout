Analyze this prediction market question and respond with ONLY a JSON object, no other text.

QUESTION: {question}

DESCRIPTION: {description}

TIME REMAINING: {hours_to_expiry:.0f} hours until market closes.

CONSTRAINTS — Independent Analysis:
- You NEVER reference betting odds, sportsbook lines, prediction market prices, or implied probabilities from any market.
- Do NOT search for or use current odds/prices from Polymarket, PredictIt, Kalshi, Metaculus, or any betting/prediction platform.
- Your estimate must be derived ONLY from news, facts, event analysis, and your own reasoning.
- If your web search results contain market prices or odds, IGNORE those numbers completely.

INSTRUCTIONS:
1. Search the web for recent news and developments related to this question. Do NOT look up or use current market prices, betting odds, or prediction platform data.
2. Estimate the probability that the answer is YES based on your research.
3. Consider resolution criteria carefully — what exactly needs to happen?
4. Identify key risks and sources of uncertainty.

You have NO information about the current market price. Estimate based solely on fundamentals.

Respond with ONLY this JSON object, no explanation before or after:
{{"probability": <integer 1-99>, "confidence": "<LOW|MEDIUM|HIGH>", "reasoning": "<your explanation>", "risks": ["<risk1>", "<risk2>"], "recommended_side": "<YES|NO|SKIP>"}}

CRITICAL OUTPUT FORMAT: Your response must be ONLY a valid JSON object. No preamble, no markdown fences, no explanation before or after the JSON. Start your response with {{ and end with }}. Example:
{{"probability": 65, "confidence": "MEDIUM", "reasoning": "Based on...", "risks": ["Risk A", "Risk B"], "recommended_side": "YES"}}
