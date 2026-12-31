# YapWrapped release workflow

The history starts with a snapshot of the distributed V2.1 source. The next release is V2.2. It cannot include edits made only on your computer. Both versions use the same live group database schema. Git preserves code, not group records or Telegram sessions.

## Start with the included Git history

Install Git for Windows if needed. Stop any running bot with Ctrl+C. Extract the ZIP into a fresh directory. Open that directory in VS Code. Run the commands below in a PowerShell terminal where you see YapWrapped.bundle. Use an empty destination and keep any custom source changes from your old folder until you compare the two versions.

    git clone -o snapshot .\YapWrapped.bundle YapWrapped
    cd YapWrapped
    git remote remove snapshot
    git log --oneline --decorate -4
    git tag --list
    .\Start-Windows.bat

Removing the read-only bundle remote leaves your local branches, commits and tags in place. For ongoing development, open the new YapWrapped folder itself in VS Code. The current release identifies itself as 2.2. Use the same token and pair again. Only one process should poll a token at a time. To run the offline tests after installation, use a separate terminal in this folder.

    .\.venv\Scripts\python.exe -m unittest -q

## If you already have your own Git repository

Keep that history. On a clean branch created from your V2.1 commit, merge the changed files in the patch folder with your own work. Inspect the diff, run the tests and commit. You do not need to clone the separate bundle. The patch is only for V2.1 and requires the rest of the project. The bundle includes full sources for both versions.

## Publish privately when ready

On GitHub, create an empty private repository named YapWrapped without a README, license or .gitignore. Confirm you are in the intended project and that no credentials, chat exports, personal cards or group databases are in the commits. Keep exports outside your project. An ignore rule does not remove previously committed files. The commands below assume there is no existing origin. Replace YOUR_USERNAME with your account name.

    git remote -v
    git status
    git ls-files
    git remote add origin https://github.com/YOUR_USERNAME/YapWrapped.git
    git push -u origin main
    git push origin v2.1.0 v2.2.0

If Git asks for your identity, configure your own author name and email before committing. Do not put Telegram tokens into Git, the remote URL, issues or test fixtures.

## For each change

Keep main working. Start from main and create one short branch per change. For example, if editing award descriptions, run the following commands, making the edits after creating the branch.

    git switch main
    git switch -c improve-award-copy
    .\.venv\Scripts\python.exe -m unittest -q
    .\.venv\Scripts\python.exe bot.py --demo
    git status --short
    git add awards.py test_awards.py
    git diff --cached
    git commit -m "Explain award triggers in plain language"
    git switch main
    git merge --ff-only improve-award-copy

When a release is ready, tag that exact commit. For instance, after a future bug fix verified in Telegram, use git tag -a v2.2.1 -m "Describe the fix". Never move a published tag to a different build. Push main and that new tag to your private remote. A version tag is a reference to code. A separate backup strategy is needed for the live database.

## Compare or roll back

    git diff --stat v2.1.0 v2.2.0
    git switch -c restore-v21 v2.1.0

The second command opens the old source on a new branch. Start the bot again to run that version. Return with git switch main. Save your edits before switching branches. Avoid resetting or deleting your newer history.

## Suggested release gates

- V2.2 pilot. Test long names, swipes, /cards, /awards, restarts, and /stop in a consenting small group. Ask whether each award makes sense without an explanation from you.
- V2.3 reliability. Test two groups at once, bursts of uploads and long histories. Measure median and slowest recap times. Add bounded work queues and chat-specific cooldowns before inviting many groups.
- Hosted pilot. Run one polling worker with persistent storage, protected secrets and error alerts. Test a restart and verify retention, deletion and access boundaries. Use synthetic data for recovery drills.
- Wider release. Review permissions, anti-abuse controls and data handling. Keep direct messages owner-only until per-user isolation has been tested. Decide how group administrators can request deletion when the bot is offline.
