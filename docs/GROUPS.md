# Set up a group recap

1. Open the bot privately, press **Start**, then **Add to a group** and choose the group. The [Telegram group link](https://core.telegram.org/bots/features#deep-linking) opens setup. Adding the bot alone starts no tracking.
2. Discuss what the group wants to share. Telegram can deliver ordinary messages to a bot with [the right visibility](https://core.telegram.org/bots/faq#what-messages-will-my-bot-get). Give the bot minimal administrator permissions if needed. Disabling Group Privacy in BotFather affects all groups using this bot. It may require re-adding the bot.
3. A visible admin sends `/track`, or `/track@YourBotUsername`. Wait for the notice. Each person who wants to participate sends `/join`. Only new messages from joined humans count. A bystander can read group posts, including the recap.
4. Try `/status` to see the observed date range. Send `/me` in the group for a **private** message with your alias, message count, active days, explicit reply count and weekly comparison. Open the bot privately first. If the bot cannot DM you, it posts instructions in the group.
5. Use `/wrapped`, `/awards`, `/insights` or `/network`. Add an optional year or two inclusive dates in Singapore time. Reports cover only the last 30 days. Albums have a 90-second cooldown. Text reports and network requests have separate four-second cooldowns per group. Albums, awards and maps accept up to 50,000 events in the range.
6. Send `/forgetme` **in each group** to erase your records and stop participation. Send it before leaving. A visible admin can erase everyone's local records with `/stop`. The host can pause tracking and reporting with `YAP_GROUPS=paused`. Erasure commands still work.

## What remains on the host

SQLite uses `~/.yapwrapped/groups.sqlite3` or `YAP_DB`. New groups store group and message IDs, enrollment and activity times, a group-specific member code, media type and reply/forward flags. The bot uses a keyed code in place of each Telegram user ID. The displayed alias is shortened. The host still sees incoming updates, and someone with the key and candidate IDs could link stored records. Timing and small group size can also reveal participants. Treat the database and key as private.

The new tracker saves no message bodies, names, raw member IDs, text lengths, word lists or text-derived habit labels. `EXCLUDE_IDS` prevents future collection for specified accounts. The private upload path is separate. See [private commands](../README.md#private-commands).

The bot filters reports to 30 days and sweeps old events and inactive enrollments on startup and hourly while running. Empty inactive groups also expire. A group with active members retains its start time and configuration. A new `/join` is needed after membership expires.

`/forgetme` and `/stop` discard pending reports that include deleted data. Already delivered messages, in-flight sends, exports and host backups are separate. Telegram edits, deletions and people leaving the chat do not remove records automatically. The bot clears records on receiving its own removal or migration event. [Telegram retains pending updates for at most 24 hours](https://core.telegram.org/bots/api#getting-updates), so use `/stop` before removing the bot. Offline periods and lost permissions can leave gaps.

## Upgrading an earlier group

Earlier pilot groups are paused automatically. They may still have raw IDs, display names, text lengths and fixed habit labels under the old 366-day event expiry. Members can use `/forgetme` there. An admin can erase the group with `/stop`, then start fresh with `/track` and individual `/join` commands. A changed member key also pauses a group. Restore the previous key or have an admin erase the group. Avoid rolling back to a version that lacks consent checks.

## Interpreting reports

A turn is a change of speaker among observed messages. The interaction map draws up to six participants from the twelve most frequent pairs. A link needs three switches within five minutes each. Thicker links mean more switches. Omitted messages can make unrelated turns look adjacent. These counts do not establish who replied to whom, sentiment or relationship quality.

The median gap excludes breaks of six hours or more. A quick follow-up is within a minute from the same sender. A fast switch is within ten seconds. Night runs from midnight to 04:59. The [activity guide](ROADMAP.md#chat-rhythm) explains weekly patterns and comparisons.
