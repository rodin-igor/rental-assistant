# Rental Assistant evaluations

The `rental-filters-v1` [dataset](../evals/rental_filters_v1.json) contains 17
synthetic requests with typed inputs and expected results. It measures the
conversion of renter messages into filter changes, including context from prior
turns and clarification drafts.

## Cases and scoring

| Logfire metric | Scored by | What passes |
| --- | --- | --- |
| `exact_changes` | Python | The returned filter changes match the expected fields and values exactly, including list order. |
| `relevance` | Python | The model's `relevant` flag that indicate wheter the question is relevant. |
| `clarification_needed` | Python | The model provides a nonblank clarification question  when one is expected. |
| `reply_quality` | LLM judge | The [rubric](../evals/rental_filters.py) checks whether the reply describes the intended action, asks a focused question when needed, and avoids invented facts about listings or search results. Equivalent wording is accepted. |

## Comparison

The baseline is `gpt-oss-120b`. The candidate
is `claude-haiku-5.5`. Use an independent judge configured through
`LLM_JUDGE_MODEL`, with `gemini-3.5-flash` as the course example.

```sh
uv run --locked python -m evals.rental_filters --output-dir eval-results/my-comparison
```

## Human review

Give the reviewer only `human-review.json`. It contains matched responses from
both runs in shuffled order, the source requests, the expected guidance, and the
same rubric used by the judge. The reviewer fills in `human_pass` with `true`
or `false` and gives a brief reason. After ratings are recorded, match by review
ID using `review-key.json`. Report the number of human/judge matches over the
number of comparable rated responses, with examples of disagreements. The
reviewer rated 10 shuffled replies, five from each assistant model, using the
first comparison's worksheet with model names and judge verdicts hidden.

The reviewer and the judge **agreed on 10 of 10 replies**. Both passed nine
replies and failed one. In R02, the baseline asked for a budget and suggested
that a campus name could substitute for the city and state. Both reviewers
flagged the missing explanation that the app cannot filter by distance to
campus. The human reviewer also pointed out the misleading location option.

## Results

### Attempt 1 — Original comparison

The [`comparison-01` reports](../eval-results/comparison-01/) and their human
review are the primary evidence. The baseline began at 11:55 a.m. HST and the
candidate at 11:56 a.m. HST on December 5, 2026. Each model attempted the same
17 cases, and the pair returned **32 replies from 34 requests**.
`gemini-3.5-flash` judged every returned reply.
The baseline got HTTP 429 on `bedroom-range` and `ambiguous-downtown`.

![Logfire comparison overview showing 15 baseline replies, 17 candidate replies, and two baseline task errors](../eval-results/comparison-01/screenshots/comparison1_2_errors.png)

*The two baseline errors appear under **Task errors**. The evaluator rows
summarize the replies each model returned.*

The Logfire overview counts **11/17 baseline cases and 16/17 candidate cases**.

| Metric | Baseline (15 replies) | Candidate (17 replies) | Candidate (same 15 cases) |
| --- | ---: | ---: | ---: |
| `exact_changes` | 14/15 | 16/17 | 14/15 |
| `relevance` | 15/15 | 17/17 | 15/15 |
| `clarification_needed` | 14/15 | 17/17 | 15/15 |
| `reply_quality` | 12/15 | 17/17 | 15/15 |
| All three Python checks | 13/15 | 16/17 | 14/15 |

![Chart of the 15 shared cases](evaluation_assets/paired-results.png)

*Each bar counts passes out of the same 15 requests that both models answered.*

**What improved.** The candidate earned three more judge passes on shared
inputs. In `change-city-missing-state`, both models cleared the old state,
and the candidate also asked which state Portland is in. In
`very-low-budget`, both models extracted the $100 rent limit, and the candidate
confirmed the details instead of replying only “Filters updated.” In
`cheap-near-campus`, the candidate explained that the app cannot filter by
distance to campus and asked for the city, state, and rent cap. The human
reviewer agreed with the judge on both campus replies.

![Logfire Cases view showing the three reply-quality improvements](../eval-results/comparison-01/screenshots/improvment_in_reply_quility.png)

*With `reply_quality` selected, **Improved** lists the three cases where the
baseline reply failed and the candidate reply passed.*

![Side-by-side Logfire view of the two campus replies and the judge's reasons](../eval-results/comparison-01/screenshots/comparison_improvement_near_campus.png)

*`cheap-near-campus` case. Both campus replies pass all three Python checks. The candidate's explanation
of the distance limit earns a pass from the judge.*

![Baseline campus trace and expected output](../eval-results/comparison-01/screenshots/baseline_failed_case.png)

*The highlighted question offers a campus name as an alternative. The expected
output calls for city, state, and a rent cap, plus an explanation of the
distance limit.*

![Clarification improvement in Logfire](../eval-results/comparison-01/screenshots/improvment_in_clarification_needed.png)

*The Portland case is the only improvement for `clarification_needed`.*

**The shared exact-change failure.** In `complete-location-draft`, two
bedrooms and dogs allowed were already in the pending draft. The renter's
next message supplied Honolulu, HI. Both replies correctly described the
final search and passed the judge. Both structured outputs repeated the
bedroom and dog fields in `changes`, where the expected output contained only
the city and state. The app would still apply the same final filters.

![Candidate trace showing the extra changes and the expected output](../eval-results/comparison-01/screenshots/candidate_fail_case.png)

*The highlighted bedroom and dog fields were already in the draft. The
expected change list below the reply contains only the city and state.*

### Two-case baseline retry

At 7:14 p.m. HST on December 5, `comparison-01-baseline-retry` repeated only
the two baseline requests that had returned HTTP 429. The original errors
had no replies to score. Both retries produced replies, so all four checks
could run.
On `bedroom-range`, the baseline extracted two or four bedrooms and omitted
three. On `ambiguous-downtown`, it omitted both filter changes and the
question asking for the city and state. Both replies failed the exact filter
check and the judge's rubric. The original candidate passed both cases.
[Two-case retry report](../eval-results/comparison-01/baseline-retry.json)

![Logfire retry trace listing both cases and highlighting the bedroom range returned as 2 and 4](../eval-results/comparison-01/screenshots/separete_baseline_two_cases.png)

*Both previously throttled cases appear in the retry trace. The selected
output shows `[2, 4]` for a range that should also include 3.*

Combining the 32 original replies with the two retry replies gives **34
scored replies across 17 cases per model**. The baseline column below
combines replies from two Logfire runs. The 10 human ratings apply to the
original comparison.

| Metric on all 17 cases | Baseline including the retry | Original candidate |
| --- | ---: | ---: |
| Exact filter changes | 14/17 | 16/17 |
| Relevance | 17/17 | 17/17 |
| Clarification needed | 15/17 | 17/17 |
| All deterministic checks | 13/17 | 16/17 |
| Judge-rated reply | 12/17 | 17/17 |

### Attempts 2–4 — Later full runs

Tried to get a run without 429 http errors. Starting at 7:20 p.m. HST on December 5, we ran the same dataset, prompt,
models, and judge one case at a time. Recurring HTTP 429 errors prevented a
complete baseline run. We kept the first comparison, its targeted retry,
and its human review as the reported results.

| Logfire run | Replies returned | HTTP 429 errors | Judge passes among replies |
| --- | ---: | ---: | ---: |
| `comparison-02-baseline` | 15/17 | 2 | 11/15 |
| `comparison-02-baseline-attempt-2` | 10/17 | 7 | 7/10 |
| `comparison-02-baseline-attempt-3` | 14/17 | 3 | 11/14 |

[Later run reports](../eval-results/comparison-02/)

### HTTP 429 in the original baseline run

![Logfire trace showing HTTP 429 for the baseline bedroom-range case](../eval-results/comparison-01/screenshots/baseline_error.png)

*Logfire shows a `ModelRateLimitError` (HTTP 429) for the `gpt-oss-120b`
request on `bedroom-range`. The original request produced no reply for the
evaluators to score. The targeted retry supplied the reply used in the
reported baseline results.*
