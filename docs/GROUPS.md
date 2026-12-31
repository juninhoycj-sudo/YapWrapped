# Pilot a group recap

1. Use a small group with everyone’s agreement. Anyone who can add the bot and administer a group can enable tracking there. Private invitations only apply to direct messages.
2. Add the bot. It needs ordinary message visibility. Use minimal admin permissions or configure Group Privacy through BotFather before the pilot. Changing Group Privacy affects other groups using this bot. Removing the bot can delete stored history.
3. A visible group admin sends `/track`. Try `/track@YourBotUsername` if needed. Wait for the tracking notice. Only new messages count.
4. Send ordinary messages and a sticker from several accounts. Check `/status`. Try `/wrapped` and `/awards`. A year or two inclusive dates can follow either command. Group times use Singapore time. Wait 90 seconds between albums and four seconds between awards requests.
5. Restart with the same database and check `/status`. An admin sends `/stop` to delete local records and stop tracking. Telegram photos remain. Receiving a removal event also clears group data. If the group migrates, opt in again.

## Storage

SQLite defaults to `~/.yapwrapped/groups.sqlite3`. Override with `YAP_DB`. Restrict access to the host account. Stored group data includes identifiers, display names, timestamps, text length, media type, reply and forward flags and fixed activity labels. Labels can reveal habits. Message bodies and media are excluded. The live habits card shows counts. Startup and hourly sweeps purge events older than 366 days.

History can have gaps if the bot is offline or cannot see messages. Edits and deletions are not reconciled. Group recaps load the selected group’s metadata into memory. Use small groups during testing.

## Interpreting the cards

The export uses the wall clock in the file. Streaks count consecutive dates. A rapid follow-up comes within a minute from the same sender. After six hours the next message restarts the chat. The median gap uses sender changes less than six hours apart. A fast switch is within ten seconds. The duo counts switches within five minutes. These measures describe pace and do not establish who replied to whom. Night runs from midnight to 04:59.

Catchphrases need two messages. Common filler is filtered. Three-word phrases receive a small ranking bonus. Word and phrase counters limit distinct terms for memory. Emoji, habit and language detection are approximate. Long display names may be shortened on photos.
