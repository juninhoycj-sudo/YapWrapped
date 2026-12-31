# YapWrapped V2.1 • faster private recap browsing

Create ten 1080 × 1350 cards from new group messages or a single-chat export. See preview/ for a fictional group. No AI key, web server, database or GitHub account required.

## V2.1 update for an existing V2 installation

1. Stop V2 with Ctrl+C. Keep the same token and use one running process. If you have custom edits, save a backup and merge the changed files.
2. Copy the contents of this patch into the open folder that contains bot.py. Replace the matching files. Keep your fonts, .venv, group database and other files. No new dependencies or database changes.
3. Run the following from PowerShell in that folder.

    .\.venv\Scripts\python.exe -m unittest -q
    .\.venv\Scripts\python.exe bot.py

The tests deliberately simulate API errors. Look for 31 tests and OK. The startup line should say YapWrapped 2.1. Pair again as usual unless OWNER_ID is configured. Sessions from before the restart expire.

### Live check

Send /demo in your paired private chat. Open the first photo and swipe. Telegram receives all ten together. The initial upload can take longer than sending one card. The bot does no extra work per swipe. Telegram still needs to download the images. Use /cards for the original Back and Next interface. After a successful album the buttons reuse Telegram photo IDs. Try Next, Back and two quick taps. /album re-sends the current album. Switch styles with /settings. The new style appears on the interactive card and future recaps. Existing albums stay as originally sent.

For the previous single-card default, set $env:YAP_VIEW = "buttons" before launching. Each unseen image will still need one upload in that mode. Use Remove-Item Env:YAP_VIEW in the same terminal to restore the default for the next launch.

Diagnose a slow tap using lines beginning with “Slow Telegram” or “Update failed”. These include the method and elapsed time or error category. An expired callback acknowledgement is nonfatal. A rejected cached photo reference is retried once using local image bytes. Unrecognised errors are not blindly retried. Share only the diagnostic line if needed. Do not share the BotFather token, pairing code or chat exports.

## Original installation notes for a full project

Stop V1 with Ctrl+C. Extract this package to a new folder, keeping your existing copy intact. Run Start-Windows.bat from the new folder and use the same token. Pair again in private. Alternatively, copy all extracted project files into your existing project (preserve .venv and back up any edits first). Run .\.venv\Scripts\python.exe bot.py from that folder. Only run one copy per token.

## Try a group without exports

1. Start in a small test group with people who agree. The bot owner operates the database. Anyone who can invite this bot and administer their own group can enable it there. Use a dedicated test bot. Direct messages are still restricted to the paired owner.
2. Add the bot. To receive ordinary messages either make it a group admin with minimal permissions or use /setprivacy in @BotFather, choose the bot, disable Group Privacy, then remove and re-add the bot and restart the process. The latter setting affects every group using that bot. Changing permissions can affect coverage. Do not remove and re-add a bot with existing data you wish to keep.
3. A non-anonymous group admin sends /track. If Telegram does not route a command, use /track@YourBotUsername. A visible notice confirms activation. The bot cannot fetch older history via the Bot API.
4. Send a few ordinary messages from two accounts. Try “supper tonight?”, “otw”, “paiseh lah”, “HAHAHA” and a sticker. /status should show the number of new messages without commands or bot replies. Restart the bot and verify /status still reports the same count.
5. Anyone in the group can send /wrapped to receive a ten-photo album. Tap a photo and swipe. /wrapped 2026 or /wrapped 2026-01-01 2026-06-30 filters the observed period. One album per 90 seconds per group. /awards lists the winners. Time zone is Singapore (UTC+8).
6. An admin sends /stop to delete that group's local records and stop tracking. It does not remove already delivered images. Group removal also clears local data when the bot receives the removal event. If a group migrates to a supergroup, start again with /track.

### Group storage and limits

Tracking starts with /track. Keep the bot running to avoid gaps. Telegram retains undelivered updates for at most 24 hours. Deleted or edited messages are not reconciled. Plain SQLite storage is in ~/.yapwrapped/groups.sqlite3 by default. Override the file path with YAP_DB. Restrict access to the host account. Each counted message stores group, message and sender IDs, time, display name, length, media type, reply and forward flags and fixed signal labels. These labels can reveal habits. No message text, exact emoji or attachments are saved. The live card therefore shows habit counts instead of quoted phrases. The bot purges events older than 366 days at startup and approximately hourly while running. Delete inactive data with /stop. For very large groups, recaps load stored metadata into memory.

## Start on Windows

1. Install [Python 3.12](https://www.python.org/downloads/) with its launcher. Extract the entire ZIP first.
2. In Telegram, open [@BotFather](https://t.me/BotFather), send /newbot and follow the prompts. Pick a display name and a unique username ending in bot. Keep the token private.
3. Double-click Start-Windows.bat. It creates an isolated Python environment and installs Pillow. Paste the token at the hidden prompt and press Enter. It is normal to see no characters while pasting.
4. Open the bot link in the terminal. Tap Start. Send only the short one-time pairing code printed in the terminal to your own bot. Keep it private. Never send your BotFather token as a Telegram message.
5. Send /demo. Open the first album image and swipe, or use /cards for buttons. /settings changes captions, /stats gives more details, /save returns a ZIP and /share returns a separate summary photo without names or phrases. You decide whether to forward it.
6. Keep the terminal open. Ctrl+C stops polling. Pair again after restarting unless OWNER_ID is configured.

## Start on macOS or Linux

From this extracted folder, with Python 3.12 available, run

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python bot.py

Follow steps 2, 4 and 5 above. Paste the token into the terminal prompt when asked.

## Your real recap

Export from one private chat or group in Telegram Desktop via ⋮ → Export chat history. Deselect all media and choose machine-readable JSON. Check the date range. Never upload an account-wide export. Only process conversations you have permission to analyse.

Send result.json as a document to your paired bot in a private chat. The bot accepts up to 19,000,000 bytes. Leave the caption blank for all dates, add a year such as 2026, or enter two inclusive dates such as 2026-01-01 2026-06-30. For larger exports use local mode with enough RAM or export a shorter range.

Private commands include /cards, /album, /share, /save, /awards, /stats, /start, /help, /demo, /wrapped, /export, /settings, /privacy, /clear and /offline. Five styles affect Telegram captions only. The images and statistics are identical across styles. The latest recap remains interactive for 30 minutes. A newer upload or demo replaces it.

## Keep the export local

With the Python environment active, run the following from this folder. On Windows you can replace python with .venv\Scripts\python.exe, on macOS or Linux with .venv/bin/python.

    python bot.py --local "/path/to/result.json" --period 2026
    python bot.py --demo
    python -m unittest -v

The first command writes ten JPEGs to a new local folder. Omit --period for all dates. No token or Telegram connection is needed. The second regenerates the fictional preview. The third runs offline tests. Alternatively, open offline.html for the original seven-card Chatter browser tool without installing anything.

## Privacy and interpretation

Private mode downloads exports from Telegram into memory. It does not write chats or cards to disk. Aggregate data includes names, common words, a two-word phrase and emoji. /clear removes the session from the bot. Expired sessions are purged on polling. Telegram can retain documents, photos and messages independently. Delete those in Telegram yourself. Local mode writes photos, so keep your output folder private. Never publish a working directory containing exports, tokens or personal cards.

Only dated messages in the selected export count. Service events are skipped. Some exports have incomplete group history or missing media metadata. Times use the exported wall clock. A streak needs activity on consecutive dates. A double text is a consecutive follow-up within 60 seconds. A restart follows a gap of at least six hours. The median handoff uses sender changes less than six hours apart. Individual rankings need three changes. In group chats this measures pace, not a direct reply. Ties show one winner. Night counts cover midnight to 04:59. The duo counts adjacent messages from different senders within five minutes, not verified replies. The longest chain requires one sender with no intervening messages and gaps of at most 60 seconds. Bot API senders marked is_bot, sender chats and slash commands are ignored in live groups. Exports use bot flags, username and display-name patterns and channel IDs. This can miss bots or skip real people with bot-like names. Set EXCLUDE_IDS to comma-separated Telegram numeric sender IDs to remove missed bots. Check /stats in private for the skipped count.

Catchphrases must appear in at least two messages. Common English filler is filtered and some conversational expressions like “can or not” are allowed. Three-word phrases receive a small ranking bonus. All phrase and habit detection is approximate. Awards compare matching messages as a share of that person's output. The minimum participation threshold scales from 1 to 10 messages with chat size. Each sender and display name can win once. Categories prioritise distinctive habits and may be skipped when the leading sender already won. Up to five titles appear on the card. /awards lists all winners. The numbers printed are matching message counts. Quick draw means taking a turn within 10 seconds. The other trial categories use keywords, emoji and punctuation in signals_v2.py. Emoji detection is approximate. Vocabulary counters cap distinct terms for memory. Name display may truncate, strip emoji or lack glyphs for some scripts. Captions are playful templates, not personal assessments.

## Optional always-on hosting

Run the included Dockerfile as a single background worker with outbound HTTPS. Set TELEGRAM_BOT_TOKEN and OWNER_ID as host secrets. The numeric owner ID appears in the terminal after local pairing. Stop the local bot before starting another instance. No port is required. Use a dedicated bot without an active webhook. Mount persistent storage at /data with write access for UID 10001 to preserve group records across redeployments. Without it, the database may disappear after a deploy. Private recaps are held in memory only. This is for small trusted groups. It is not load-tested for public use.

The transport uses the [Telegram Bot API](https://core.telegram.org/bots/api). See the [export schema](https://core.telegram.org/import-export). The fonts directory includes Space Grotesk, Barlow Condensed and Noto Color Emoji with their licenses.
