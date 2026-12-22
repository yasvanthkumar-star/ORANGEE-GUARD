[README.md](https://github.com/user-attachments/files/36720721/README.md)
# ORANGE GUARD

Orange Guard is a Python 3.10+ Discord server security bot built with `discord.py` 2.x. It uses slash commands, modular cogs, and SQLite. The protections deliberately favor detection, logging, and reversible actions over automatic punishment.

## Features

- Anti-raid join-rate detection with a configurable security level and a reversible channel lockdown.
- Anti-spam detection for repeated messages, mention bursts, and link bursts. Only the detected message is removed; users are not automatically timed out.
- Anti-nuke audit-log monitoring for channel/role deletion and mass bans/kicks. The actor is verified from Discord's audit log; a timeout is attempted only after the configured threshold and only when role hierarchy permits.
- Server-owner-only trusted-user and whitelist controls. Trusted users are excluded from automated protections; whitelisted users are excluded from spam and raid filtering.
- Slash moderation commands: `/ban`, `/kick`, `/timeout`, `/untimeout`, `/warn`, `/warnings`, `/clear`, `/lock`, and `/unlock`.
- `/logging set-channel`, `/logging disable`, `/logging reset`, and `/logging status` configure member, message, role, channel, and moderation event destinations. Message bodies and attachment names are never logged; moderation reasons are omitted from event logs, and common password/token/API-key formats are redacted before event details are stored or sent.
- SQLite security-event and warning history, optional alert channel, permission checks, command cooldowns, and four security profiles.
- No bot token is stored in source code. The bot never requests Discord's Administrator permission.

## Setup

1. Create a Discord application and bot in the [Discord Developer Portal](https://discord.com/developers/applications). Keep the token private.
2. Enable the **Server Members Intent** and **Message Content Intent** under the bot's privileged gateway intents. The bot also enables Discord's moderation gateway intent to receive audit-log entry events. Presence intent is not used.
3. Invite the bot with the `bot` and `applications.commands` scopes. Grant only the permissions needed for the protections you plan to use: View Channels, Send Messages, Embed Links, View Audit Log, Manage Channels, Manage Messages, Read Message History, Moderate Members, Kick Members, and Ban Members. Voice features also require Connect and Speak. Do not grant Administrator. Role hierarchy must allow the bot to manage the affected members.
4. From `ORANGE-GUARD`, create and activate a virtual environment, then install dependencies:

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

5. Copy `.env.example` to `.env` and set `DISCORD_TOKEN`. Optionally set `BOT_OWNER_IDS` to comma-separated operator IDs and `SYNC_GUILD_ID` to a test server ID. Keep `.env` out of source control.
6. Start the bot:

   ```powershell
   python bot.py
   ```

   Global slash-command updates can take time to appear. For development, set `SYNC_GUILD_ID` to sync commands to one server immediately.

## First-run configuration

- Run `/security status` as the server owner to check the selected profile, log destination, and bot permissions.
- Set `/security level` to Low, Medium, High, or Extreme. Higher levels use lower detection thresholds.
- Use `/security log-channel` to choose a private channel for alerts. `/security log-disable` stops channel notifications while SQLite continues recording events.
- Use `/security trusted add` only for administrators whose destructive actions should not trigger anti-nuke. Use `/security whitelist add` for members exempt from spam and raid filtering. These commands are restricted to the server owner (or an operator ID configured by the bot host).
- Use `/security restore-lockdown` to restore all saved @everyone send-message permissions after an automatic raid lockdown, or `/unlock` to restore just one channel. The original permission values are persisted so a restart does not lose them.

## Data and operations

SQLite is stored at `data/orange_guard.sqlite3` by default; change `DATABASE_PATH` to relocate it. Back up this file while the bot is stopped. It contains guild settings, warnings, security events, trusted/whitelisted IDs, and saved lockdown permissions.

Automatic raid lockdown only changes the @everyone `send_messages` overwrite on text channels and stores its previous value. Anti-nuke mitigation is a temporary 10-minute timeout after a repeated, verified audit-log action; it does not attempt to recreate deleted channels or roles. Discord permissions, audit-log availability, rate limits, and role hierarchy can prevent an action, and those failures are logged.

The security-event channel is optional. Runtime errors and missing permissions are reported to the bot process logs. Never paste the bot token into issue reports or chat.

For production, run one bot process under a dedicated, unprivileged OS account with a process supervisor (for example, systemd or a Windows service wrapper). Restrict access to `.env`, keep the SQLite database on persistent local storage, monitor process logs, and avoid running multiple instances against the same database.

## Tests

From the project directory, activate the virtual environment created during setup and install the development dependencies:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

The pytest suite uses temporary SQLite databases and mocked Discord events/interactions. It does not need a bot token, a live Discord connection, or a test server.
