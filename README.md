# AI预测

足球赛程、方向预测、比分与总进球、赛果统计和虚拟投入共用一个站点。GitHub main 是发布来源。Pages 按现有工作流部署。

## 运行

使用 Python 3.12。设置 API_FOOTBALL_KEY 后运行 `python3 pipeline.py` 更新赛程和赛果。自动任务见 .github/workflows/scan.yml。运行 `python3 -m http.server 8000` 查看页面，运行 `python3 -m unittest discover` 验证逻辑。

## 数据与验证

data/history.json 保存赛前记录和赛果，data/board.json 为当前展示快照，data/ledger.json 保存既有模拟账本。保留原始历史记录，禁止根据赛果补造赛前选择或赔率。

mixed_replay.py 按开售、上榜分别计算。每组模拟 100 元，多选平均分配。各策略独立按不同比赛累计，满 100 场后的下一个比赛编号日开始验证，再累计至少 100 场。重复组合不增加场次。半全场按低赔作对照。模拟收益未计税费，不能保证未来盈利。

## V150 prospective research epoch (2026-12-24)
Active forecasts and paper ledgers start empty at 2026-12-24 14:56 Beijing
time. Earlier source and genuine forecast archives were preserved separately;
the original historical training results are unchanged. This is a research
snapshot, not proof of profitability. No historical tickets are rebuilt.

A forecast must match an authenticated, currently open official lottery pool
and source identity, have an explicit sale cutoff, and record actual quote and
forecast timestamps before the cutoff. Missing, cached, mismatched or expired
prices are withheld. First quotes do not establish price stability. Forecast
revisions are retained separately from the first immutable observation.
Official results are not inferred from secondary scores. An external,
explicitly authorized official-result input is required for JC settlement:
`MATCHPREDICT_OFFICIAL_JC_RESULTS_AUTHORIZED=true` and
`MATCHPREDICT_OFFICIAL_JC_RESULTS_FILE` (private path outside this repository).
Without this input, results remain pending. North preclose SP and final SP are
separate; official award calculations must be confirmed before interpreting ROI.
Data refresh/publication authorization switches remain off by default. No
production source rights, official-result feed availability, or profitability
are implied by passing the offline tests.

## V150 quote quality and descriptive audit (offline)

`python3 -B odds_bias_audit.py` reads the local active-epoch archives only. It
does not request a provider, alter records, generate a selection, calculate
stake or profit, submit a ticket, or publish anything. All three outcomes of
each officially confirmed fixture enter predeclared quote bands; each band
also reports unique fixtures since a fixture's three outcomes are dependent.
Independent, market and mixed probability errors are separate. A missing
same-lock independent vector remains unavailable; neither current prices nor
results are used to reconstruct it. Empty samples have null errors, not zero
error. Historical training rows are not proof of opening or non-offering.

For future, genuinely verified pre-sale records, `record_sale` may save the
three complete vectors (`model_points`, `market_points`, `points`) directly in
the same immutable sale record, together with the `v150-public-three-vectors-v1`
marker and identical official identity, forecast revision, quote, forecast and
lock timestamps. The public-data authorization must explicitly cover retention
and publication of these already-displayed, derived probability summaries.
The capture is gated by `MATCHPREDICT_PUBLIC_DATA_AUTHORIZED=true`, the existing
fresh lock rules, and agreement of the recorded market vector with the original
quoted prices. No authorization is enabled by these changes. No raw profiles,
player information, private requests or book-level data are added by the
archive. Existing sale records are never updated or retroactively populated;
the audit no longer reconstructs an independent vector by joining old diagnostics.
The full-cohort market metric uses exact de-vig quotes, while the paired metric
compares the three rounded, explicitly archived vectors on exactly the same
fixtures.

`market_dependency` documents that the market component of the seven-dimensional
model, its combined direction probability, market agreement, and price movement
reference overlapping market inputs; these are not independent corroboration.
The audit does not estimate attribution or redesign the recommendation weights.
Verified quote movement requires distinct ordered opening, previous and current
snapshots (previous within one hour); both large rises and large falls are
volatility, and an absent or duplicated earlier snapshot cannot prove stability.
Absolute quote level alone cannot prove stability or likely outcome.

There is no actual wagering or payment integration. The existing virtual
simulation is separate from this read-only report, and no real investment or
loss chasing is required. No acquisition authorization switches are changed by
the audit. A future sale-selection comparison requires an authorized, complete
same-time sale roster and same-league fixture cohort with explicit on-sale,
not-offered or unknown status, reliable source/time metadata and verified
results; unknown status cannot be treated as not offered. Only lawful,
authorized data acquisition, processing and publication are within scope;
this technical documentation is not a guarantee of legal compliance.

## External 1X2 quote comparability gate (default withheld)

Existing `/odds` data contains bookmaker names and prices, but the old parser
did not retain actual bookmaker-level quote update timestamps or independent
operator provenance. The official pool parser records when the response was
received, not when the underlying price changed. Neither time may be treated
as a provider's true quote timestamp. No match is declared comparable from
those fields alone.

An explicitly authorized private evidence adapter may provide a JSON file
outside this served repository, with `schema: v150-external-quote-audit-v1`
and `records`. A local authorized runner must supply both the existing public
data authorization and `MATCHPREDICT_EXTERNAL_ODDS_AUDIT_AUTHORIZED=true`,
with `MATCHPREDICT_EXTERNAL_ODDS_AUDIT_FILE` set to that private file. These
switches are not enabled by the project or tests. Approval must encompass
lawful access, internal comparison and publication of aggregate quality
summaries; the adapter must independently verify actual source provenance.
Each record binds `official_match_id`, `api_fixture_id`, `home_team_id`,
`away_team_id`, `kickoff_at`, `official_quote` and `external_quotes`. The
official quote must match the current official price and ID; each external
quote must match the same API fixture, contain three prices, `market: 1X2`,
`phase: prematch`, `timestamp_kind: provider_quote_update`, an explicit
timezone-aware `source_at`, and HTTPS `source_url`. External sources must
include independently verified `bookmaker_id` and `independent_operator_id`.
These IDs cannot be inferred from display names or merely repeated aggregator
rows. Two independent groups are required. Every actual source timestamp is
at most five minutes old with a total two-minute cross-source skew; a 15
percentage-point maximum absolute normalized probability difference (official
versus any external source, or spread among external sources) marks
`价格差异需核验`. This is a conservative descriptive comparability threshold,
not evidence of manipulation, wrongdoing, or predictive advantage.

Without verified evidence, the official price-free schedule stays visible
but the new pre-match analysis, probability archive and paper lock are
withheld. Only aggregate audit state, time/age, number of valid external
sources and absolute probability differences are exposed; raw private
provider prices and company identities are not exported. The existing
forecast weights are unchanged. These non-actionable audit summaries are
retained independently of predictions (one per official ID, official
quote reception timestamp and observed audit status); audit data cannot initiate a transaction.

### External-only market research baseline (separate, prospective)

The newly isolated comparator requires at least eight verified independent
operators in the authorized comparable pre-match observation. De-vig each
operator separately, take the component-wise median, and normalize it to a
complete probability vector. No official price, opening price, or selection
score enters that estimator. Keep the existing official odds solely as a
separate recorded benchmark and settlement reference for this new research
cohort. The old combined model remains unchanged for an honest paired
comparison; **do not promote this new baseline to the recommendation ranking
without prospective validation.** No old row is backfilled. If the source
authorization, time alignment, eight independent operators, same official
result, or contemporaneous old model vectors are missing, the paired sample
count stays zero and errors remain null. The code adds no transaction channel.
