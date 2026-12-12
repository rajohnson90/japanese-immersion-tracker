# ADR 0001: Journal extraction and prompt optimization

Carried over from the homework on prompt optimization. The full pro-con lists for each choice below were worked out during planning; add them here if this ADR needs to stand alone.

## Task

Turn a free-text journal entry plus today's date into a list of immersion records, returned as JSON in plain text and validated in code. No constrained sampling.

## Decisions

| Area | Decision |
| --- | --- |
| Optimization library | DSPy (over TextGrad) |
| Optimizer | MIPROv2: `light` for debugging, `medium` for the final run |
| Model | Llama 3.1 8B Instruct, 4-bit quantization (over Llama 3.2 3B) |
| Sampling | Temperature 0, one run per comparison |
| Training data | Generate the records first, then have Claude write the journal entries |
| Dataset size and split | 300 entries: 150 train, 75 validation, 75 test |
| Hard-entry share | About 20% in every split (realistic mix) |
| Metric | Field-weighted partial credit; title, minutes, and medium weighted highest, date lower |
| Record matching | Best-match pairing of predicted to expected records |
| Missing and extra records | F1-style: both equally bad |
| Invalid JSON | Score 0 for the entry, and report the invalid-JSON rate separately |
| Title tolerance | Normalized match: ignore case, spacing, and punctuation |
| Minutes tolerance | Fixed window |

## Record schema decisions

- `minutes` is null when not stated (extract only; no guessing).
- `medium` is a fixed list validated in code: novel, manga, anime, drama, film, game, other.
- One record per episode or session (no `count` field).
- `time_of_day` is a nullable bucket: morning (5:00am-11:59am), afternoon (12:00pm-4:59pm), night (5:00pm-4:59am). This replaces the earlier "evening" value.

## Implementation notes

- Turn off DSPy's JSON fallback: `dspy.ChatAdapter(use_json_adapter_fallback=False)`. The fallback can request JSON mode or structured outputs, which would violate the no-constrained-sampling rule and could mask the invalid-JSON failures being measured.
- Set the Ollama context size explicitly so long few-shot prompts are not truncated.
- Keep a final test set that influences neither training nor validation.
- Report the hard-case score separately, with its count, because there are only about 15 hard entries in the test split.

## Still open

- Rule for vague amounts such as "a few episodes".
- Window size for the minutes tolerance, and the actual field weight values.
- Whether diacritics count in title matching (suggested: yes).
- Definition of a hard entry. Suggested: feature-based, tagged when the data is generated (many records, awkward durations, relative dates, repeated titles, corrections, non-events, tricky titles, vague amounts).
- Whether the model asks for clarification instead of guessing (see the open decisions index).
