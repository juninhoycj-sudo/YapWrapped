# YapWrapped public roadmap

**Product goal** — Someone can open the bot without an invitation, get a useful recap in minutes, and choose whether to participate in a group. Give each person a reason to come back next week and a way to leave immediately.

## Built in this checkout

| Surface | What people get | Limit |
| --- | --- | --- |
| Public entry | `/start`, fictional demo, local browser tool and Add to a group | Production rollout and live Telegram checks remain unverified. |
| Large exports | Streaming JSON and single-file ZIP uploads in public and invite mode | 20 MB download, 100 MB of JSON inside a ZIP, 300,000 messages and 20,000 senders in the selected period. |
| Opt-in groups | Admin `/track`, individual `/join`, `/status`, `/forgetme`, admin `/stop` | Last 30 days of joined members’ events. Earlier pilot groups pause until reset. |
| Personal stats | Send `/me` in a group for a private 30-day summary and two seven-day counts | Missing observations and recent enrollment can reduce totals. No automatic reminders. |
| Interaction map | `/network` in a private recap or opted-in group | Up to six people. Links count adjacent speaker switches within five minutes with at least three switches per pair. |
| Language | `/language` in a private recap | Shared two- and three-word phrases from at least two senders. English-oriented filtering. No stored live text. |
| Operations | Bounded private sessions, worker queue, private burst limits, phase timings, host pause and offline CI configuration | A single polling process still handles Telegram delivery. Hosting capacity is unmeasured. |

## Release order

### 1. Public launch · highest priority

Use the [deployment checklist](RAILWAY.md) and [group walkthrough](GROUPS.md). Start with a quiet public link before broad promotion.

- **Access.** Confirm an unrelated account can start without an invitation and cannot use owner controls. Verify the group picker opens and only a visible admin can enable tracking.
- **Privacy.** In a disposable group, compare two joined accounts and one bystander. Verify the bystander contributes nothing. Block private messages and check that personal results never appear in the group. Opt out during a report, restart and repeat the query. Test the pre-upgrade database path.
- **Reliability.** Run at least 20 synthetic end-to-end recaps on the target host under normal and burst load. Record median and 95th percentile delivery latency, queue refusals, failures and peak memory. Proposed targets are 19 of 20 successful normal-load recaps, p95 below 30 seconds and zero cross-chat disclosures. Measure the host before raising limits.
- **Recovery.** Practice pausing groups, restoring service, losing ordinary message visibility and removing the bot while offline. Stop promotion on a privacy failure. Document what happened without copying real uploads, names, aliases, tokens or IDs into an issue.
- **Operator readiness.** Publish a privacy notice with a named contact channel, deletion process and actual backup retention. Review hosting logs, volume access and backups. Set spending and error alerts. Review dependency updates and require the offline checks before deploying.

### 2. Make the first week valuable

| Feature | Why | Acceptance test |
| --- | --- | --- |
| Guided first recap | People may not know what to try after joining. | Four of five first-time users can find their award, private stats and deletion controls without coaching. |
| Personal weekly highlights | Give people a reason to return. Compare active days, reply counts and peak hours with the preceding week. | Label partial weeks, show the dates, and avoid ranking people by responsiveness. |
| Optional weekly recap | Send a short digest only to people who explicitly subscribe. | Offer a preview, local time, quiet hours and one-tap unsubscribe. Prevent duplicate delivery after restart. Remove subscriptions on erasure. Design the minimum delivery-address storage before building. |
| Share preview | Help users see what leaves the chat. | Toggle names, quotes, dates and awards. Check pixels, captions, filenames and ZIP contents with seeded private strings. Keep `/share` aggregate-only. |

**Retention measure.** In a voluntary pilot, ask how many people who completed a first recap chose a second one on days 7–14. Record the cohort size and return count only. Separately record opt-outs and complaints. Do not build a cross-group identity registry to measure retention.

### 3. Improve interactions and language

- **Explicit reply network.** Start with a local export. Resolve reply IDs in the selected chat and separate direct replies from adjacent messages. Offer a reciprocal-count view with sample size, unseen replies and a minimum evidence threshold. Never label people as close, distant or romantically involved.
- **Explore a group.** Add a local interactive graph with pair filters, an accessible list and a timeline. Test groups of 2, 6, 20 and 100 people. Resolve namesakes, disclose omitted edges and restrict private views to the requester. Never connect identities across chats.
- **Language packs.** Start with English, Singlish and code-switching fixtures. Test repeated phrases across speakers, common filler, spelling variations, emoji, handles, phone numbers, URLs and personal names. Let users hide phrases. Measure useful top-five results with volunteer ratings on fictional chats.
- **Offline parity.** Bring activity windows and vocabulary to the standalone browser tool. Use matching Python and JavaScript fixtures and a browser test with network access disabled.

### 4. Reliability before larger groups

Move slow Telegram sends off the polling path while preserving per-chat ordering and cancellation. Exercise timeouts, throttling, stale callbacks, duplicate deliveries, disk-full failures and interrupted database writes. Stream group analysis or aggregate on read to avoid reconstructing the full selected period. Revisit the 50,000-message cap only after measuring memory. Add a stale-membership check after extended downtime and a recovery flow for members who leave before opting out.

## Chat rhythm

**Implemented locally.** Try `/demo` then `/insights`, or generate the [fictional demo](../README.md) and open `preview/Insights.txt`. The same report accompanies `/save` and local Python exports. A tracked group can request `/insights 2026` or supply two inclusive dates.

| Question | Calculation | Guardrail |
| --- | --- | --- |
| What did a typical day look like? | Compare the median count on active dates with the peak date. | Show this only for multiple active dates. A day with no observed messages is excluded from this median. |
| When did the chat take off? | Find the densest rolling ten minutes, starting at a message and excluding the exact ten-minute endpoint. | Show at least two messages. A window may cross midnight. The earliest tied window wins. |
| When do we keep showing up? | Count distinct dates for each weekday and hour. | Require at least three separate weeks. One busy evening contributes once. |
| Did our pace change? | Compare the two consecutive 14-day blocks immediately before the last observed date. Show message counts, active days and the absolute change. | Require a 30-day span so both edge dates stay out. Missing dates count as zero observations. Missing history can look like a slowdown. |

The calculation uses the export clock or Singapore time for groups. It requires no model, external analytics service or new stored message fields. Live insights read timestamps only. Account exclusions apply at collection. The output omits names and words, but dates and habits can still be sensitive. The seven-card browser tool remains separate.


## Experiment · Can a model find a more memorable week?

Start with a question a tester can answer. *Which week would you want to revisit?* A raw message count may favor a single prolific sender or a regularly busy weekend.

1. **Create a baseline.** Rank complete weeks by message count. Compare it with a weekday-adjusted score using the median and median absolute deviation from prior weeks. Skip sparse histories and fall back to counts when variation is zero.
2. **Build a local evaluation set.** Generate chats with weekly routines, a brief burst, a sustained change and missing intervals. Include quiet controls. Hold out whole chats to avoid testing on examples used for tuning.
3. **Try ML only if the simpler ranking misses useful weeks.** Evaluate an optional local anomaly detector on daily totals, active hours and handoff counts. Keep bodies, names and sender IDs out of the feature set. Display the underlying counts for each suggestion. Avoid relationship, sentiment or personality claims.
4. **Decide with evidence.** Proposed targets are at least 10 percentage points more planted events found in the top three weeks than the best baseline, no increase in false alerts on quiet controls and less than 10% extra local processing time. Then ask consenting testers which suggestion they prefer without revealing the method. A synthetic win alone is insufficient to enable the feature.


See [development checks](VERSION_CONTROL.md) for local verification. Production measurements are still pending.
