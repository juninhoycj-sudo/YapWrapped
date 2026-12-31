# YapWrapped

Turn a Telegram conversation into ten swipeable cards. Start with the fictional chat, or use an export with everyone’s permission.

| I want to… | Open or run |
| --- | --- |
| View the ten demo cards | [YapWrapped-Demo.html](preview/YapWrapped-Demo.html) in your browser. Generate it with `python bot.py --demo` on a fresh checkout. |
| Start the bot on Windows | [Start-Windows.bat](Start-Windows.bat) |
| Run while my PC is off | [Connect GitHub to Railway](docs/RAILWAY.md) |
| Invite a friend | [Friend testing guide](docs/FRIENDS.md) |
| Try a JSON file without uploading | [Offline browser tool](yapwrapped/offline.html) for seven cards, or the local Python command below for ten |
| Run a group pilot | [Group setup and privacy](docs/GROUPS.md) |
| Work on the bot | [Development and release notes](docs/VERSION_CONTROL.md) |

## Start the bot

1. Install Python 3.12. Get your bot token from [BotFather](https://t.me/BotFather). Keep it private.
2. Double-click **Start-Windows.bat**. It installs Pillow when needed. Paste the token at the hidden terminal prompt. Keep the window open.
3. Open the bot link shown in the terminal. Send your own bot the short pairing code printed there. Only send the pairing code in Telegram.
4. Send `/demo`. Swipe through the album or send `/cards` for buttons. Use `/invite` to invite one friend. Stop polling with Ctrl+C.

On macOS or Linux run `python3 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements.txt` and `.venv/bin/python bot.py`. Only one process should poll a token.

## Use an export

In Telegram Desktop, open one chat, select **Export chat history**, deselect media and choose JSON. Only process chats you have permission to use. Account-wide archives are unsupported.

- **Telegram** — Send `result.json` privately to the bot, up to 19 MB. Leave the caption empty for all dates, use a year like `2026`, or enter two inclusive dates like `2026-01-01 2026-06-30`. Telegram and the bot host handle the file.
- **Local** — Run `python bot.py --local "/path/to/result.json" --period 2026`. Omit `--period` for the whole chat. Results go in a new private `local-*` folder. No token is needed. On Windows substitute `.\.venv\Scripts\python.exe` for `python`.

## Find your award

Every person with a dated message in the selected period gets one award. The bot prioritizes distinctive habits, then uses participation when no habit matches. Similar senders can share a title. People with identical names get numbered labels when their IDs differ. Without IDs, matching names are counted together.

Awards start on card 9. Each card shows up to four people, their titles and the counts behind them. Larger recaps automatically arrive in two albums. For groups over 40, the bot also sends a printable HTML file with everyone’s award. In button mode, **More awards** takes you through all pages. No command is needed to see your stats.

For a text copy, `/awards` lists 16 people at a time. Continue with `/awards page 2`. Groups can include the period, for example `/awards 2026 page 2`.

Live tracking skips bot accounts, sender chats and commands. Exports use flags, channel IDs, usernames and name patterns. Missing metadata can let bots through or hide bot-like human names. In Python, set `EXCLUDE_IDS` to comma-separated sender IDs to omit missed accounts. Check `/stats` for skipped messages. The standalone browser tool uses fewer habits and has its own awards.

## Private commands

Use `/help` for the quick menu. Tap **Recap tools**, **Group setup** or **Privacy** for details. The owner can also open **Friend access**. In groups, `/help` only shows group commands.

| Command | Result |
| --- | --- |
| `/demo`, `/export`, `/offline` | Sample recap, export instructions, browser tool |
| `/album`, `/cards`, `/settings` | Swipe, navigate with buttons, change caption style |
| `/awards`, `/stats` | Award evidence and additional statistics |
| `/share` | Summary image without names or chat words |
| `/save` | Ten JPEGs. For more than four people, also a complete text list and extra award images through person 40. Local Python exports use the same layout. |
| `/clear`, `/privacy`, `/leave` | Clear a recap, read data handling details, or leave the beta |

Private recaps and images stay in memory for 30 minutes or until replaced, cleared or restarted. In-progress work may finish after cancellation, but its result is discarded. Telegram copies and locally generated files must be deleted separately. Review images before forwarding. Only the fictional demo is designed for unrestricted sharing.

## Project folders

- **yapwrapped/** contains the bot’s analysis, rendering, group storage, worker queue, Telegram transport, browser tool and fonts with their licenses. **bot.py** starts the app.
- **docs/** contains the operating guides and next steps. **tests/** contains offline tests and the benchmark.
- **preview/** contains the generated fictional demo. **.archive/** is a local backup of the previous checkout, bundle, beta changes and previews. It stays outside Git and Docker. Work from the top-level folder that contains this README.
