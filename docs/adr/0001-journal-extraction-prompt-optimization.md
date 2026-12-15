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
| Sampling | Temperature 0, one run per comparison. The app uses it too (`OLLAMA_TEMPERATURE`), so what runs is what was measured |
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
- `time_of_day` is a nullable bucket: morning (5:00am-11:59am), afternoon (12:00pm-4:59pm), night (5:00pm-4:59am). This replaces the earlier "evening" value. The model still often writes "evening" for "tonight" or "before bed", so the app maps evening (and a few similar words) to night (`TIME_OF_DAY_SYNONYMS` in `src/extraction_schema.py`).

## Adding `time_of_day` to extraction (2026-12-13)

The schema decision above was not in the original 300-case dataset or the saved optimized prompt, so it was added afterwards:

- **Dataset:** `scripts/add_time_of_day.py` relabeled `data/journal_dataset.json` once. 141 of 300 cases now mention a time of day ("... for 41 minutes today before bed."), spread across train, validation and test (66, 37, 38). Every expected record has a `time_of_day` of morning, afternoon, night, or null. Entry order, splits and all other fields are unchanged. Multi-record entries only get phrases when each sentence can be tied to one record; otherwise they stay null.
- **Metric:** `time_of_day` is scored by exact bucket match (null matches null; guessing a bucket that was not stated, or missing one that was, scores 0). Weights are now title 0.30, minutes 0.25, medium 0.20, date 0.15, time_of_day 0.10 (the old weights were 0.35, 0.30, 0.20, 0.15). Because null matches null, scores on the same predictions are slightly higher than before, so old and new scores are not directly comparable.
- **Prompt:** the `ExtractJournalEntries` signature lists `time_of_day`. DSPy loads the saved instructions and demos over the signature, so the saved prompt only changes after MIPROv2 is run again with `scripts/optimize_extraction.py`.
- **Re-optimization (2026-12-13, `scripts/optimize_extraction.py`, Llama 3.1 8B q4_K_M, temperature 0):**

  | Run | Validation (75) | Test (75, run once) | Invalid JSON |
  |---|---|---|---|
  | un-optimized signature | 0.725 | not run | not recorded |
  | `--auto light` | 0.832 | 0.858 | 0.0% |
  | `--auto medium` (saved) | **0.868** | **0.900** | 0.0% |

  The saved `data/optimized_journal_extractor.json` is the medium run. Its instructions name the time of day and give a worked example (`at 9:30am` becomes `morning`); it kept no few-shot demos. The light run's test score is not a clean second test, since the test split was scored once per run, so treat 0.900 as the figure of record and the light run as a debugging step. Scores use the new weights, so they are not comparable to the homework scores. The score is one number across all fields, so it does not show how well `time_of_day` alone is extracted; that would need a per-field breakdown.
- **First per-field result (2026-12-15, test split, `scripts/evaluate_extraction.py`):** title 95.0%, medium 88.8%, minutes 100.0%, date 96.2%. For `time_of_day`: when the entry states a time, the model is right 66.7% of the time as written and 97.4% after the app maps "evening" to night. When the entry states no time, the model invented one for 58.5% of records. That would pre-fill a time of day on over half of all saved entries.
- **Fix, two layers:** the signature now says to use null unless the entry gives a time in words or as a clock time and never to guess from the activity (needs an optimizer re-run to take effect), and the app drops the model's time of day when the entry has no time cue (`has_time_of_day_cue` in `src/extraction_schema.py`: time-of-day words, clock times, and a few Japanese words). The cue check only lets a model value through; it never adds one. On the dataset, all 141 labeled entries have a cue (by construction, since the phrases were written for the dataset) and 2 of 159 unlabeled ones do (a title containing 夜 and a "planning to watch X tonight" non-event), so real phrasing the list misses is the remaining risk.
- **Result of the cue check alone (2026-12-15, old prompt, test split):** the model still invents a time of day for 58.5% of records that state none, as written, but as the app sees it that is **2.4%** (1 of 41). Recall when a time is stated is unchanged at 97.4%, so the check removed the false positives without dropping any real times on this split.
- **Re-optimization with the new wording was rejected (2026-12-15, `--auto medium`):** validation 0.820 and test 0.828, against 0.868 and 0.900 for the saved prompt. Per field on the test split, `time_of_day` was better (made up for 0.0% of records that state none, even as written; right when stated 97.4% after cleanup) but title fell from 95.0% to 55.0% and date from 96.2% to 92.5%. The cause is in the saved file: MIPROv2 kept four bootstrapped few-shot demos whose outputs have `"title": null` for entries that state a title (the model's own wrong outputs, accepted because title is only 0.30 of the score), and its rewritten instruction dropped the rule about `time_of_day`. The old prompt was restored; the rejected file is in `eval/results/optimized_extractor_rejected_new_wording.json` (gitignored). The signature text in `src/prompt_optimization.py` keeps the new wording as the starting point for a future run, but DSPy loads the saved instructions, so the running prompt does not contain it.
- **If this is tried again:** run MIPROv2 with `max_bootstrapped_demos=0` so demos cannot carry the model's own mistakes, and keep labeled demos (from the gold data) so the null rule is shown by correct examples.
- **Application:** `extract_journal_entries` keeps only morning, afternoon, night or null (anything else, such as "evening", becomes null). The validation window has a "Time of day" dropdown (Not specified, Morning, Afternoon, Night), and saving writes it to `immersion_event.time_of_day`.

## Implementation notes

- **Optimization and evaluation:** DSPy's JSON fallback is off (`dspy.ChatAdapter(use_json_adapter_fallback=False)`, set in `scripts/optimize_extraction.py`). The fallback can request JSON mode or structured outputs, which would violate the no-constrained-sampling rule and could mask the invalid-JSON failures being measured.
- **In the running app** (`configure_ollama_lm` in `src/prompt_optimization.py`) the fallback is left on. The no-constrained-sampling rule was a grading rule for the homework, not a rule for the app, and the fallback only retries a reply that failed to parse.
- The Ollama context size is not set for the extraction model; it uses Ollama's default. The optimized prompt has no few-shot demos and is short, so truncation is not a concern today. If demos are added, set `num_ctx` (the tuned SQL model's Modelfile already sets 4096).
- Keep a final test set that influences neither training nor validation.
- Report the hard-case score separately, with its count, because there are only about 15 hard entries in the test split.

## Settled in the code and dataset

These were open when the ADR was first written and have since been decided:

- **Vague amounts** such as "two episodes": one record per episode, with `minutes` null (see `data/journal_dataset.json`).
- **Minutes tolerance:** a fixed window of 5 minutes (`MINUTES_TOLERANCE`). **Field weights:** see "Adding `time_of_day` to extraction" above.
- **Diacritics in title matching:** removed before comparing (Unicode NFKD), along with case, spacing, and punctuation. Kana and kanji are unaffected.
- **Hard entry:** feature-based, tagged when the data was generated (`features` on each case: many records, awkward durations, relative dates, repeated titles, non-events, tricky titles, vague amounts). 60 of the 300 cases are hard.

- **Clarification (decided 2026-12-15):** the model does not ask the user questions about vague input. It extracts what the entry states, uses null for what it does not (such as `minutes` or `time_of_day`), and the validation window is where the user fixes anything wrong before saving. This keeps the project simple.

## Still open

Nothing.
