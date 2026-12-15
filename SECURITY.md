# Security policy

DataLens v0.3 is a local, single-user application. It binds to loopback by
default and is not designed to be exposed as a shared or public service. Do
not place real research data, credentials, or personal information in an issue
or pull request.

## Reporting a vulnerability

Use **Security → Report a vulnerability** on GitHub when available. If the
option is missing, ask the maintainer for a private contact channel before
sharing details. Keep vulnerability details out of public issues.

Please include the affected version or commit, a minimal synthetic
reproduction, impact, and a suggested mitigation when available.

## Scope and limitations

- Use `127.0.0.1` on a trusted machine. The application has no login.
- Uploaded files and SQLite metadata are local files protected by the host OS;
  back up the complete data directory and restrict its permissions.
- Keep the Compose port bound to `127.0.0.1`. Only attach trusted containers
  to the project network. Stop services before copying the database and CSVs.
- Treat exported CSV as untrusted text. Import it as text in spreadsheet
  software to prevent formula evaluation. Downloaded scripts may contain
  private field names, categories and parameters. Review them before sharing.
