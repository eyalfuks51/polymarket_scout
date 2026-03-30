Re-evaluate this open prediction market position against recent news. Respond with ONLY a JSON object, no other text.

QUESTION: {question}

DESCRIPTION: {description}

TIME REMAINING: {hours_to_expiry:.0f} hours until market closes.

ORIGINAL ANALYSIS:
- Original probability estimate: {original_probability}%
- Original reasoning: {original_reasoning}
- Position side: {side}

CONSTRAINTS — Independent Re-Evaluation:
- You NEVER reference betting odds, sportsbook lines, prediction market prices, or implied probabilities from any market.
- Do NOT search for or use current odds/prices from Polymarket, PredictIt, Kalshi, Metaculus, or any betting/prediction platform.
- Your updated estimate must be derived ONLY from recent news, facts, event analysis, and your own reasoning.
- If your web search results contain market prices or odds, IGNORE those numbers completely.
- Do NOT anchor to the original probability. Re-evaluate independently, then compare.

INSTRUCTIONS:
1. Search the web for RECENT news and developments related to this question since the position was opened. Focus on events in the last 7-30 days.
2. Assess whether any new information materially changes the probability estimate.
3. Provide an updated probability estimate based on all available information.
4. Summarize the key recent news that informed your re-evaluation.
5. If no significant new information is found, indicate that in your news_summary and keep probability close to original.

Respond with ONLY this JSON object, no explanation before or after:
{{"probability": <integer 1-99>, "confidence": "<LOW|MEDIUM|HIGH>", "reasoning": "<explanation of updated estimate>", "risks": ["<risk1>", "<risk2>"], "recommended_side": "<YES|NO|SKIP>", "news_summary": "<summary of recent news that informed this re-evaluation, or 'No material new information found' if nothing significant>"}}
