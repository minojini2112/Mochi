# Changelog

All notable changes to Mochi are listed here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and Mochi uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- Gmail and Google Calendar and the Telegram phone remote are marked as beta in the README.

### Fixed

- Web search works again when DuckDuckGo answers with a bot check (falls back to its lite page).
- Reading web pages no longer fails on sites whose certificate chain Windows does not know yet.

## [1.0.0] - 2026-12-23

The first public, open-source release of Mochi. 🍡

### Added

- **Living character**: a floating, transparent, always-on-top companion with moods (idle,
  listening, thinking, speaking, working, success, error), eyes that follow the mouse, a chat
  window and a tray menu.
- **Brain**: conversations with Google Gemini (with a backup model) or an offline model through
  Ollama, streaming replies, chat history and long-term facts ("remember that ...").
- **Voice**: an offline "Hey Mochi" wake word (Vosk), Ctrl+Alt+M push-to-talk, speech-to-text,
  and spoken replies (edge-tts, falling back to the Windows voice).
- **Hands**: open, close and arrange apps and windows; find, move, copy, create and delete
  files; typing and shortcuts; volume, media, brightness, battery and Windows settings.
- **Web**: web search with sources, page summaries, YouTube and links.
- **Eyes**: screenshot and explain the screen, only when asked.
- **Agent**: browser control in Mochi's own browser window, reminders and routines, a morning
  brief, Gmail drafts and Google Calendar, proactive tips, saved workflows, documents (PDF,
  Word, PowerPoint), habit memory and a Telegram phone remote.
- **Safety**: permission levels with Allow cards, a plan preview, "Mochi, stop!" emergency stop
  (Ctrl+Alt+S), undo for the last task, an action log, and a rule never to type passwords or
  card numbers.
- Open-source project files: MIT License, contributing guide, code of conduct, security policy, issue and pull
  request templates.

[Unreleased]: https://github.com/minojini2112/Mochi/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/minojini2112/Mochi/releases/tag/v1.0.0
