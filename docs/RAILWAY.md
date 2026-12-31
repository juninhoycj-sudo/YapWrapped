# Run YapWrapped on Railway

Run one background worker so friends can use the bot while your computer is off. This guide uses your existing GitHub repository and the Dockerfile at its root. Check the plan and usage costs in your Railway account before deploying.

## 1. Get the owner ID and stop the local bot

Run **Start-Windows.bat**, pair the bot, then send `/whoami` privately as the owner. Save the numeric ID. Stop the terminal with **Ctrl+C** before Railway begins polling. Only one process should use this token.

## 2. Publish the complete project

The repository root is the folder containing `bot.py`, `Dockerfile`, `railway.toml` and the `yapwrapped` package. Open PowerShell there. The package alone does not contain the new launcher.

```powershell
git status --short --branch
git remote -v
git add -u
git add -- docs tests railway.toml yapwrapped/container_start.py
git diff --cached --stat
```

Check the staged paths before committing. The old top-level modules moved into `yapwrapped/` and tests moved into `tests/`. Keep the token, pairing code, private exports, database, backup and previews out of Git. Once the staged files match the project, run

```powershell
git commit -m "Deploy YapWrapped worker and include stats on award cards"
git push origin main
```

If the remote has new commits, fetch and review them first. Avoid force-pushing. Check that GitHub shows the new `bot.py`, `railway.toml`, `Dockerfile`, and `yapwrapped/container_start.py` together.

## 3. Connect GitHub and add storage

1. Go to [Railway](https://railway.com/new), choose **New Project → GitHub Repo** and select **juninhoycj-sudo/YapWrapped**. If missing, grant the Railway GitHub App access to that repository and refresh. Use **main** and the repository root. For an existing service, use its source settings instead of creating a second worker.
2. Railway [detects the Dockerfile](https://docs.railway.com/builds/dockerfiles) automatically. Leave the start command blank so the container sets up its volume and starts the bot. Keep a single replica, Serverless off and no public domain or HTTP health check. This bot polls Telegram.
3. Right-click the project canvas, add a **Volume**, connect it to the bot service and set the mount path to **`/data`**. The image already sets `YAP_DB=/data/groups.sqlite3`. [Railway mounts volumes when the container starts](https://docs.railway.com/volumes). The startup script prepares the database directory and switches to UID 10001 before running the bot.
4. Open the service’s **Variables** tab. Add the two values below. Keep the token private. [Review and deploy the changes](https://docs.railway.com/variables). If the initial deploy started before you supplied the variables, it may exit with a missing-token message. Deploy again after all settings are in place.

| Variable | Value |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | The full bot token from BotFather. Paste only in Railway. |
| `OWNER_ID` | Your Telegram numeric ID from step 1. |

The included [railway.toml](../railway.toml) selects the Dockerfile and retries failed starts up to five times. The [GitHub integration](https://docs.railway.com/deployments/github-autodeploys) can deploy future pushes to the connected branch automatically.

## 4. Check before inviting friends

- Look for **YapWrapped 2.3 beta** in the deployment logs. Send `/demo` and check card 9. Use `/invite` to generate a one-use link. Follow the [friend pilot](FRIENDS.md).
- A fresh volume starts with an empty database. Local tester IDs and group records stay on your computer. Reinvite testers and use `/track` in consenting groups if starting fresh. Restart the service after a tester joins and verify `/friends` still lists their ID. Unused invites and private recaps expire on restart.
- A polling conflict usually means another process is using the same bot or a webhook is active. For database permission errors, confirm **/data** is mounted, the latest Dockerfile is deployed and the custom start command is empty.
