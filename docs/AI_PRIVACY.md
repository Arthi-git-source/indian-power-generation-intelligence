# AI Assistant privacy notice

## What leaves this computer

The dashboard's analytics calculations run locally in Python. When the assistant uses AI Horde to phrase a verified answer, the app sends the current question and a compact verified result (including relevant table/detail text) to the third-party AI Horde service. For unsupported/ambiguous questions, the optional planner fallback can also send the question and recent conversation text to AI Horde to draft a data-query plan. The browser sends the conversation history to this local dashboard server so it can resolve follow-up questions.

## What this means

- Do not enter personal, confidential, customer, credential, or commercially sensitive information.
- AI Horde is an external community-operated service; its handling, retention, and worker processing are governed by its own terms and privacy practices, not by this project.
- This project does not control whether the external provider retains or logs submitted prompts. Do not assume prompts are private or are excluded from provider logging/training.
- The Python executor calculates reported figures from local CSV files. The language model is used for wording (and limited fallback query planning), not as the source of numeric calculations.
- If AI Horde is unavailable, the dashboard falls back to the locally calculated answer.

## User choice

Using the AI Assistant means accepting that the relevant text described above may be transmitted to AI Horde. If you do not want that transmission, do not use the AI Assistant; the non-AI dashboard and its local analytics remain available.

Provider: https://aihorde.net/
API endpoint configured by default: https://oai.aihorde.net/v1/chat/completions
