# Security policy

Use [a private GitHub vulnerability report](https://github.com/Echo-Scorpion/regression-evidence/security/advisories/new) for suspected security problems. Keep the details out of issues, pull requests and public logs. If the form is unavailable, open a [contact request](https://github.com/Echo-Scorpion/regression-evidence/issues/new) asking only for a private reporting channel. Withhold the report until a private channel is available.

Include the affected commit, Python version, operating system, impact and a minimal reproduction with invented data. Do not attach original reports, executable artifacts, credentials, or sealed bundles containing someone else’s information.

Security review focuses on the current `main` branch. There are no maintained release branches.

## Handling reports

- Use a stable local directory. Keep the reviewed plan digest and bundle digest independently of the files they describe.
- Treat the producer, host and any Python adapters you install as trusted code. The reader does not authenticate a collector or evaluate the truth of domain assertions.
- A sealed bundle includes every referenced input byte. HTML and text can expose test names and identifiers. Review the contents before sharing any output.
- The optional producers in `tools/` execute this project’s examples. Keep them separate from handling incoming reports.
