Perform deep due diligence on this prediction market question and respond with ONLY a JSON object, no other text.

QUESTION: {question}

DESCRIPTION: {description}

TIME REMAINING: {hours_to_expiry:.0f} hours until market closes.

INSTRUCTIONS:
1. Search the web thoroughly for the latest news, expert opinions, and data related to this question.
2. Consider multiple scenarios and their likelihoods.
3. Analyze resolution criteria precisely — identify any ambiguity.
4. Estimate the probability that the answer is YES, accounting for all evidence.
5. Be especially careful about overconfidence — if evidence is mixed or scarce, reflect that in your confidence level.

You have NO information about the current market price. Your estimate must be independent and based solely on evidence.

Respond with ONLY this JSON object, no explanation before or after:
{{"probability": <integer 1-99>, "confidence": "<LOW|MEDIUM|HIGH>", "reasoning": "<detailed explanation of your estimate and key factors>", "risks": ["<risk1>", "<risk2>", "<risk3>"], "recommended_side": "<YES|NO|SKIP>"}}
