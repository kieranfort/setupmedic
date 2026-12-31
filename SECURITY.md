# Security

## Report a vulnerability

Please don't open a public issue. Use the private vulnerability reporting form in the repository's Security tab. Include the version, your operating system, and the steps to reproduce it.

Only the latest release gets fixes.

## What it protects against

DevSetup Doctor reads folders that may contain hostile files, and runs a local web server. These are the main defences.

**Malicious projects**

- Nothing in the project is run. Virtual environments and `node_modules` are read as files.
- Tools are started from a neutral folder, so a project can't supply its own `python` or configuration. Python runs in isolated mode. Git runs with hooks and file monitors disabled.
- Commands are lists of arguments, never shell text. Each has a time limit and an output limit.
- Configuration files have a size limit. A malformed file becomes a finding.
- Links that lead outside the project aren't followed.

**Other websites and people on your network**

- The server listens only on 127.0.0.1.
- Each launch creates a random secret, passed in the launch link and then kept in an HttpOnly, SameSite=Strict cookie.
- Requests must also carry a custom header, a loopback Host and a matching Origin. This stops other sites from using the API, including through DNS rebinding.
- A content security policy blocks outside scripts and connections.
- Only folders you've chosen can be scanned. There's no way to browse files through the API.

**Unwanted changes**

- A repair needs your explicit approval, plus a fingerprint of the preview you saw. If the project has changed since, it's refused.
- Existing files are backed up, and the project is scanned again afterwards.
- Repairs are refused when running as root or as an administrator.
- Every attempt is recorded in History.

## What it doesn't protect against

- Other programs running as your user. They can already read your files, and could read the launch link from your terminal.
- Tools that are already compromised. Checking a version means running the tool that's on your PATH.
- Every possible secret in a report. Redaction recognises common formats, so read a report before you share it.
