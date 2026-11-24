# Instinct2 machine source backup

Snapshot: 2026-11-24, Europe/Istanbul.

This branch is a private source backup, not a deployment branch. The default main branch was not changed.

- application/: current source and non-secret manifests from the running Instinct2 application. Includes local Hermes bridge, model routing, group, voice and delivery changes.
- hermes-local/: local Python changes and additions from the separate Hermes checkout. Base origin: NousResearch/hermes-agent.git, base commit ae2a81ccc00e9b7c06301523e5bb09608397149c (v0.23.2).
- SHA256SUMS.json: hashes of captured files.

Excluded: API keys, passwords, tokens, .env files, provider credentials, OAuth stores, private gateway capability data, databases, conversation history, jobs, logs, generated applications, dependencies and old backup copies. Known machine-secret values and common credential patterns were checked before upload. No scanner can prove that every possible secret format is absent.

This is not a full disaster-recovery image. Restoring a running service additionally requires dependencies, databases and separately held credentials. The upstream Hermes source is not duplicated here. No automatic deployment, model request, Telegram message or service restart was requested by this backup.
