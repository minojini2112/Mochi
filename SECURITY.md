# Security policy

Mochi runs on your own computer and can open apps, change files, use a browser, read Gmail and
Calendar, and take commands from your phone over Telegram. Security problems therefore matter a
lot, and reports are very welcome.

## Supported versions

| Version | Supported |
| ------- | --------- |
| 1.0.x   | ✅        |
| < 1.0   | ❌        |

## Reporting a vulnerability

**Please don't open a public issue for security problems.**

Report them privately through GitHub instead:

1. Go to the [Security tab](https://github.com/minojini2112/Mochi/security) of this repository.
2. Click **Report a vulnerability** and describe the problem.

Please include:

- what an attacker could do, and what they would need (for example a malicious web page, an
  email, a Telegram message or a file on disk),
- the steps to reproduce it, and the Mochi version or commit,
- any logs from `run_debug.bat`, with **API keys, tokens and personal paths removed**.

You should get a reply within a week. Once a fix is ready it will be released and you will be
credited in the [changelog](CHANGELOG.md), unless you'd rather stay anonymous.

## What counts as a security problem

For example:

- text on a web page, in an email, document or screenshot that makes Mochi act without the
  user's Allow card (prompt injection),
- a way to skip the permission card, the emergency stop or the action log,
- someone other than the configured Telegram user being able to control Mochi,
- API keys, tokens or anything from the `data/` folder being leaked or sent somewhere,
- Mochi typing passwords or card numbers.

## Keeping your own setup safe

- Never share your `data/` folder: it holds your settings, API keys, Google sign-in, Telegram
  token, memory and habits.
- Keep the permission level at *Ask before risky things* or stricter.
- Only set `telegram_user_id` to your own Telegram account.
- If a key or token leaks, revoke it straight away (Google AI Studio, Google Cloud console or
  @BotFather) and delete `data\google_token.json`.
