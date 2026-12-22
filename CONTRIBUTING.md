# Contributing to `twilio-agent-connect-microsoft`

We'd love for you to contribute to our source code and to make `twilio-agent-connect-microsoft` even better than it is today! Here are the guidelines we'd like you to follow:

- [Code of Conduct](#code-of-conduct)
- [Question or Problem?](#got-an-apiproduct-question-or-problem)
- [Issues and Bugs](#found-an-issue)
- [Feature Requests](#want-a-feature)
- [Documentation Fixes](#want-a-doc-fix)
- [Submission Guidelines](#submission-guidelines)
- [Coding Rules](#coding-rules)
- [Security](#security)

## Code of Conduct

Help us keep this project open and inclusive. Please be kind and considerate of other developers, and treat all community members with respect.

## Got an API/Product Question or Problem?

If you have questions about how to use the SDK, please check out the [README](README.md) and [Getting Started guide](getting_started/README.md) first.

If you still need help, reach out to [Twilio Support](https://www.twilio.com/help/contact). GitHub issues are reserved for bug reports and feature requests, not general support questions.

## Found an Issue?

If you find a bug in the source code or a mistake in the documentation, you can help us by submitting an issue to our [GitHub Repository][github]. Even better, you can submit a Pull Request with a fix.

## Want a Feature?

You can request a new feature by submitting an issue to our [GitHub Repository][github].

If you would like to implement a new feature then consider what kind of change it is:

- **Major Changes** should be discussed first in an issue so that we can coordinate efforts, prevent duplication of work, and help you craft the change so that it is successfully accepted into the project.
- **Small Changes** can be crafted and submitted to the [GitHub Repository][github] as a Pull Request.

## Want a Doc Fix?

If you want to help improve the docs, create an issue or submit a Pull Request with your proposed changes.

## Submission Guidelines

### Submitting an Issue

Before you submit your issue, search the archive — maybe your question was already answered.

If your issue appears to be a bug, and hasn't been reported, open a new issue. Help us maximize the effort we can spend fixing issues and adding new features by not reporting duplicate issues. Providing the following information will increase the chances of your issue being dealt with quickly:

- **Overview of the Issue** - if an error is being thrown, include the stack trace
- **Motivation / Use Case** - explain why this is a bug for you
- **SDK Version** - which version of the SDK are you using?
- **Python Version** - which version of Python are you running? (must be 3.11+)
- **Operating System** - if relevant
- **Reproduce the Error** - provide steps or an isolated code snippet that reproduces the issue
- **Related Issues** - has a similar issue been reported before?
- **Suggest a Fix** - if you can't fix the bug yourself, perhaps you can point to what might be causing the problem

### Submitting a Pull Request

Before you submit your Pull Request (PR) consider the following:

1. Search [GitHub](https://github.com/twilio/twilio-agent-connect-microsoft/pulls) for an open or closed PR that relates to your submission. You don't want to duplicate effort.

2. Fork the repo and create a new branch from `main`:

   ```shell
   git checkout -b my-fix-branch main
   ```

3. Set up your development environment:

   ```shell
   make dev-setup
   ```

4. Make your changes, **including appropriate test cases**.

5. Follow our [Coding Rules](#coding-rules).

6. Run the full validation suite and ensure all checks pass:

   ```shell
   make check
   ```

7. Commit your changes with a descriptive commit message.

8. Push your branch to GitHub:

   ```shell
   git push origin my-fix-branch
   ```

9. Open a Pull Request against `main`.

After your pull request is merged, you can safely delete your branch and pull the changes from the main (upstream) repository.

## Coding Rules

To ensure consistency throughout the source code, keep these rules in mind as you are working:

- **Tests** - All features or bug fixes must be tested. Write tests using [pytest](https://docs.pytest.org/).
- **Type Safety** - Code must pass `make type-check` (mypy with the project's configured type-checking rules).
- **Linting** - Code must pass `make lint` (ruff).
- **Formatting** - Code must pass `make format` (ruff format — line length 100). Run `make format` to auto-fix.
- **Python Version** - Target Python 3.11+. Use modern syntax (type unions with `|`, etc.).

## SDK Compatibility Checks

`make check` runs against the `twilio-agent-connect` version in `uv.lock`. CI runs the same `make lint`, `make type-check` and `make test` targets against that version, and again, as the `TAC Compat - <version>` jobs, against the latest patch of every SDK minor allowed by the `twilio-agent-connect` range in `pyproject.toml`.

If one of those jobs fails, its job summary shows the commands to reproduce it locally. Then either:

1. Keep supporting that version: avoid or guard the SDK API that is missing or different there.
2. Drop it on purpose: raise the lower bound of every `twilio-agent-connect` requirement in `pyproject.toml` and run `uv lock`. The matrix follows the new range automatically.

## Security

### Secure Coding Practice

Contributions follow the [OWASP Secure Coding Practices Quick Reference Guide](https://owasp.org/www-project-secure-coding-practices-quick-reference-guide/), plus these project rules:

- **Validate inbound Twilio requests** - `AgentFrameworkConnector` and `VoiceLiveConnector` add no routes of their own: their channels are served by the core SDK's `TACFastAPIServer`, which checks the `X-Twilio-Signature` of its webhook routes and of the voice WebSocket handshake against the configured Auth Token. `TACHostedAgentsApp` (`src/tac_microsoft/hosted_agents_server.py`) does not check signatures itself, so its `/invocations` and `/invocations_ws` routes must only be reachable through a gateway that does. The Hosted Agents deploy sample does this in Azure API Management (`deploy/agent_framework_hosted_agents/infra/policies/`): a missing or invalid signature gets a 401, the Auth Token is read from Key Vault, and requests reach Foundry with APIM's managed-identity token. Keep that validation in front of any deployment of `TACHostedAgentsApp`, and protect any new inbound route the same way, or with `build_http_signature_dependency` or `build_websocket_signature_dependency` from `tac.server`.
- **Keep content and credentials out of logs** - Never log message bodies, transcripts, memory context, tool arguments or results, credentials, API keys or `Authorization` headers, or unmasked phone numbers and emails. Log metadata instead, such as IDs and the `message_length` and `response_length` the connectors log. When the agent, Voice Live or a tool raises, log `error_type=type(e).__name__` without `exc_info`, since the exception text can echo the request; the connectors pass the exception to the `on_error` hook. Log through the core SDK's `get_logger()` (`tac.core.logging`, also exported as `tac.get_logger`), whose formatters scrub phone and email patterns as a safety net, and mask any address you do need with `mask_phone`, `mask_email` or `mask_address` (`tac.utils.redaction`).
- **Credentials come from configuration** - Twilio credentials come only through `TACConfig` or `TACConfig.from_env()`. Azure services take either an API key from configuration or an `azure-identity` credential such as `DefaultAzureCredential`: `VoiceLiveConfig(api_key=...)` or `VoiceLiveConfig(credential=...)`, `CosmosDBAgentSessionStore(credential=...)`, and the chat client an app builds for Agent Framework. The examples and deploy samples read these from environment variables. Never put real credentials in code, examples, tests or fixtures: use obvious placeholders such as `"SK" + "0" * 32` or `test-key`, and keep `.env` files out of commits (only `.env.example` and `.env.template` files are committed). Secret scanning with push protection is enabled on this repository.
- **Call configured hosts only** - The package connects only to hosts set in configuration: Voice Live at `wss://<endpoint>/voice-live/realtime` from `VoiceLiveConfig.endpoint`, Cosmos DB through the `azure-cosmos` client at the configured account endpoint, and Twilio through the core SDK's clients. Agent Framework agents call whatever chat client the app's `create_agent` builds, and `TACHostedAgentsApp` builds its ConversationRelay URLs from `TACConfig.voice_public_domain`. `VoiceLiveConfig` rejects an endpoint that isn't a bare hostname. Never build a host from webhook, message or tool input.
- **Validate input at the boundary** - `TACHostedAgentsApp` accepts only a JSON object that is a Conversation Orchestrator event with a known `eventType` and a `data` object, or a voice webhook with a `CallSid`, and answers anything else with a 400. It also rejects a request whose `agent_session_id` doesn't match the conversation ID in the body, drops retries with a seen `i-twilio-idempotency-token` (in a bounded cache), and URL-encodes the `CallSid` before putting it in the WebSocket URL. Webhook bodies are then parsed by the core SDK channels with its Pydantic models. `FileAgentSessionStore` accepts only session IDs of letters, digits, `_` and `-`, and Voice Live runs a tool only with a JSON object that matches the tool's declared parameters. In new code, URL-encode (`urllib.parse.quote(value, safe="")`) or validate an ID before putting it in a URL or a file path.
- **Locked and pinned dependencies** - Dependencies are locked in `uv.lock`, and CI installs with `uv sync --frozen`, so commit the lock file with any dependency change. CI's `Lockfile Hygiene` job also scans `uv.lock`. Dependabot opens weekly update PRs for uv, GitHub Actions and each deploy sample's pip requirements, and Dependabot security updates are enabled. GitHub Actions are pinned to full commit SHAs with the version in a comment; pin new ones the same way.
- **Reviewed changes only** - `main` takes changes only through pull requests, with a code owner's approval (new pushes dismiss earlier approvals) and the required `All Checks Passed` status check. Force pushes to and deletion of `main` are blocked.

### Security Tests

These tests run in CI with the rest of `make test`:

- **Inbound payload validation** - `tests/test_hosted_agents_server.py`:
  - `TestCoWebhookDispatch::test_rejects_non_co_payload`, `test_invalid_json_returns_400` and `test_rejects_session_id_conversation_id_mismatch` (each gets a 400 and reaches no channel).
  - `TestCoWebhookDispatch::test_dedups_by_idempotency_token` and `TestIdempotencyCache::test_evicts_oldest_at_capacity` (a retry is processed once, and the cache stays bounded).
  - `TestVoiceTwimlDispatch::test_voice_twiml_url_encodes_call_sid`.
  - `TestInboundNumberCheck` (a call to a number outside `TACConfig.phone_numbers` gets `<Reject/>`, before any customizer runs or conversation is created).
- **Session store paths** - `tests/test_stores.py::TestFileAgentSessionStorePathTraversal` (`FileAgentSessionStore` rejects a session ID with `..`, a path separator or an absolute path, and never reads, writes or deletes a file outside `storage_dir`).
- **Voice Live connection** - `tests/test_voice_live_session.py`:
  - `TestAuthHeaders` (the API key or bearer token goes only in the headers of the connection to the configured endpoint, and is never logged).
  - `TestEndpointValidation` (`VoiceLiveConfig.endpoint` must be a bare hostname, so the URL is always `wss://` to that host).
  - `TestToolArguments` (a tool runs only if it was declared to the session and its arguments are a JSON object that matches its declared parameters).
- **Log hygiene** - `tests/test_log_hygiene.py` (tool calls, voice turns, and errors from the agent, Voice Live and tools log IDs, lengths, tool names and exception types, never message text, memory, responses, tool arguments or results, or exception messages).

New security-relevant behaviour comes with a test listed here.

[github]: https://github.com/twilio/twilio-agent-connect-microsoft
