# Security

0.2.0 is pre-release integration work; no stable support window is declared.

Do not report credentials, private browsing data, session tokens or unrestricted
logs in a public issue. Use a private security-reporting channel only when the
repository host has explicitly configured one. No private contact address or
response-time commitment is currently published; do not assume an ordinary issue
is confidential. A public issue may describe a redacted impact and affected version
without exploit details or private artifacts.

Useful reports identify the affected component, source revision, prerequisites,
impact and a minimal synthetic reproduction. The project uses per-user state,
scoped ownership checks and explicit native-plugin compatibility gates. These do
not make arbitrary plugins or downloaded source trustworthy.

Do not disable browser sandboxes, authentication, session isolation or plugin ABI
checks as a workaround. Native KWin plugins run inside the compositor and need
particular care. Core install does not require sudo; privileged optional components
must follow their separate documented installation scope.
