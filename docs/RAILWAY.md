# Run YapWrapped on Railway

Run one background worker so people can use the bot while your computer is off. This guide uses your existing GitHub repository and the Dockerfile at its root. Check the plan and usage costs in your Railway account before deploying.

**Upgrading an existing service** — A push to a connected branch can trigger deployment. Check the owner ID, persistent volume and access settings first. This launcher defaults to public access and pauses old group trackers. Use the current code with `YAP_ACCESS=invite` and `YAP_GROUPS=paused` for a restricted rollout.

## 1. Get the owner ID and stop the local bot

Run **Start-Windows.bat**, pair the bot, then send `/whoami` privately as the owner. Save the numeric ID. Stop the terminal with **Ctrl+C** before Railway begins polling. Only one process should use this token.

## 2. Publish the complete project

The repository root is the folder containing `bot.py`, `Dockerfile`, `railway.toml` and the `yapwrapped` package. Open PowerShell there. The package alone does not contain the new launcher.

```powershell
git status --short --branch
git remote -v
git add -u
git add -- docs tests railway.toml yapwrapped/*.py .github/workflows/checks.yml
git diff --cached --stat
```

Check the staged paths before committing. Review the [local release checks](VERSION_CONTROL.md) and include the new Python modules and the workflow. Keep the token, pairing code, private exports, database, backup and previews out of Git. Once the staged files match the project, run

```powershell
git commit -m "Open public recaps and add opt-in group tracking"
git push origin main
```

If the remote has new commits, fetch and review them first. Avoid force-pushing. Check that GitHub shows the new `bot.py`, `railway.toml`, `Dockerfile`, and `yapwrapped/container_start.py` together.

## 3. Connect GitHub and add storage

1. Go to [Railway](https://railway.com/new), choose **New Project → GitHub Repo** and select **juninhoycj-sudo/YapWrapped**. If missing, grant the Railway GitHub App access to that repository and refresh. Use **main** and the repository root. For an existing service, use its source settings instead of creating a second worker.
2. Railway [detects the Dockerfile](https://docs.railway.com/builds/dockerfiles) automatically. Leave the start command blank so the container sets up its volume and starts the bot. Keep a single replica, Serverless off and no public domain or HTTP health check. This bot polls Telegram.
3. Right-click the project canvas, add a **Volume**, connect it to the bot service and set the mount path to **`/data`**. The image already sets `YAP_DB=/data/groups.sqlite3`. [Railway mounts volumes when the container starts](https://docs.railway.com/volumes). The startup script prepares the database directory and switches to UID 10001 before running the bot.
4. Open the service’s **Variables** tab. Set the two required variables and review the optional settings. Keep the token private. [Review and deploy the changes](https://docs.railway.com/variables). If the initial deploy started before you supplied the variables, it may exit with a missing-token message. Deploy again after all settings are in place.

| Variable | Value |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | The full bot token from BotFather. Paste only in Railway. |
| `OWNER_ID` | Required numeric owner ID from step 1. Hosted startup refuses to print a pairing code. |
| `YAP_ACCESS` | `public` by default. Set `invite` for owner and tester access to the private bot. This does not disable groups. |
| `YAP_GROUPS` | `enabled` by default. Set `paused` to block group joins, collection and reports while preserving erasure commands. |
| `YAP_MEMBER_KEY` | Recommended independent, randomly generated secret kept outside the database. Set it before the first group joins. Defaults to the bot token. Changing the effective key pauses existing groups until restored or reset. |

The included [railway.toml](../railway.toml) selects the Dockerfile and retries failed starts up to five times. The [GitHub integration](https://docs.railway.com/deployments/github-autodeploys) can deploy future pushes to the connected branch automatically.

## 4. Check the public release

- Confirm a single worker logs **YapWrapped - Public access**. Check `/start`, `/privacy`, `/demo`, `/language`, `/network`, `/clear` from a second account that has never been invited. Verify `/friends` is disabled.
- Follow the [group walkthrough](GROUPS.md) with a disposable group. Include two participants and one bystander. Check the private destination of `/me`, the group alias on `/awards`, and the reduced count after `/forgetme`. Restart once, verify persistence and test `/stop`.
- Review queue, preparation, polling and delivery times under load. This build permits 24 private recaps in memory, six running or queued jobs and two preparation workers. Test two concurrent [large uploads](../README.md#use-an-export) and watch peak memory. The 20 MB upload limit applies to JSON and ZIP. The bot streams up to 100 MB of JSON inside one ZIP, with up to 300,000 eligible messages and 20,000 senders per selected period. The timeline and counters still grow with the chat. The private request guard allows 20 requests per account per ten seconds and keeps up to 2,048 recent accounts in memory. Erasure still runs when throttled. These limits do not prevent distributed abuse.
- Check actual hosting costs, log access, backup retention and the support contact in the bot's profile before promoting the link. Do not publish credentials, tester IDs, screenshots of real conversations or copies of the volume.
- A polling conflict usually means another worker is using the token. For volume errors check the mount at `/data` and the default container entry point. If group collection must stop, apply `YAP_GROUPS=paused` and verify with `/status`. If public uploads must stop, apply `YAP_ACCESS=invite`. To stop all processing, stop the worker. Do not revert to a tracker without individual consent checks.
