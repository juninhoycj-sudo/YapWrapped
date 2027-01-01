# Development and release checks

This working tree combines the existing v2.2.0 Git history with the private beta. Open the folder containing `bot.py` and `.git`. Historical tags v2.1.0 and v2.2.0 remain available. The backup bundle predates the beta. Keep the backup separate from active development.

## Verify a change

In PowerShell from the project root, after [initial setup](../README.md#start-the-bot), run

    .\.venv\Scripts\python.exe -B -m unittest -q
    node --test tests/offline.cjs
    .\.venv\Scripts\python.exe -B bot.py --demo
    .\.venv\Scripts\python.exe -B -m tests.benchmark
    git status --short
    git diff --check

The Python suite uses simulated Telegram calls and temporary databases. Expected failure diagnostics accompany passing tests. Node is optional and only used for browser logic checks. The benchmark measures five local runs of a synthetic 20,000-message chat with 20 senders, including JPEG and ZIP creation. It excludes network time.

## Public release progress

See the [roadmap](ROADMAP.md) for the proposed release checks, feature priorities and local ML evaluation.

- [x] Public private-chat access by default, optional invite-only mode and isolated sessions.
- [x] Individual group enrollment, scoped aliases, 30-day expiry, erasure and host pause.
- [x] Local checks for private reports, network diagrams, language analysis and paused legacy groups.
- [x] Offline GitHub Actions workflow configured for pushes and pull requests. Check its first remote run separately.
- [x] One award per human participant, additional award pages and a complete list for longer exports.
- [x] Two preparation workers, six running or queued jobs total and one per chat. Downloads, analysis, rendering and ZIP creation can run in the background. SQLite writes and Telegram delivery remain on the polling thread.
- [x] Simulate concurrent groups, upload bursts, clear and revoke during work, retention, restart and group deletion.
- [ ] Run the [public launch checks](RAILWAY.md) and [group walkthrough](GROUPS.md) in Telegram. Record device, recap time, navigation and feedback without collecting exports or invite links.
- [ ] Measure delivery time on the target host. Watch slow Telegram calls, retry handling, memory use and queue saturation. Test restart, storage recovery and error alerts before widening access.
- [ ] Review group permissions and deletion when the bot is offline before a broader release.

## Hosting

See [Connect GitHub to Railway](RAILWAY.md) for deployment, storage and restart checks. The bot uses one polling worker and a persistent volume at `/data`.

Use `YAP_VIEW=buttons` for interactive cards by default. The first album upload may take longer than subsequent navigation because Telegram photo references are reused. Share only sanitized error categories when reporting bugs.

## History

Check `git remote -v` and inspect `git status` before publishing privately. Review staged paths and diffs, especially after moves. Exclude tokens, exports, real cards, private databases and backup folders. Git preserves code history. Back up live data separately under restricted access. Compare the earlier releases with `git diff --stat v2.1.0 v2.2.0`. Tag a tested commit only after the pilot.
