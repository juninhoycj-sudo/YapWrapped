# Test with a friend

The public launcher accepts anyone who opens the bot link. The invitation steps below apply only when the host sets `YAP_ACCESS=invite`. See the [public launch checklist](RAILWAY.md) for the default mode.

## Share a sample immediately

Send just [YapWrapped-Demo.html](../preview/YapWrapped-Demo.html). It contains ten fictional photos and works offline. Save the file, then open it in a browser. Use the card list, arrows or a swipe to navigate. Check whether the award is easy to read on a phone. On a fresh checkout, run `python bot.py --demo` to create it.

For a separate test of a personal export, send [offline.html](../yapwrapped/offline.html). This seven-card version runs entirely in the browser. Your friend can pick **Try a sample chat** or open a consenting single-chat JSON. Never send the project folder or a real export to a tester.

## Test the Telegram bot

1. [Start and pair the bot](../README.md#start-the-bot). Keep it running. Open your private bot chat and send `/invite`.
2. Tap **Share with one friend**, choose one private conversation and check the recipient before sending. You can also copy just the invite URL. The first new account to tap Start gets access. Unused links expire after 24 hours or a restart.
3. Your friend taps **Start** and sends `/demo`. Ask them to try `/cards`, `/awards`, `/stats`, `/insights` and `/share`. Ask which pattern stood out and whether they could explain it. The summary should have no names. For a larger chat, check that a second album arrives automatically and shows each award with its count. Try `/save` after a few seconds and check for `Insights.txt`.
4. Use `/friends` to see accepted tester IDs, unused links and remaining spots. There are 30 spots including pending links. `/cancelinvites` clears all unused links. `/revoke 123456789` removes that tester and discards their pending result.
5. Your friend can run `/clear` to forget a recap or `/leave` to end access. Accepting a link saves the tester ID in the host database for this bot and owner. Restarting with the same database and owner preserves access. Each tester gets a separate in-memory recap.

The host processes private uploads. Only use permitted exports. Do not share the bot token, pairing code or private chat content. Telegram can retain copies independently. Group tracking is separate and requires a consenting group and an admin.

## Message to send with the invite

> Tap Start and send /demo. It uses a made-up chat. Try swiping, check card 9, then send /awards. Tell me your device, which step felt confusing and whether the award made sense. Please keep this one-use link private and skip uploading real chats for this test.
