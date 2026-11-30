# Security

## Reporting a problem

Email [contact@mru.space](mailto:contact@mru.space) with "security" in the
subject. Please do not open a public issue for a security problem. We reply by
email.

## Scope

Mru Flight has run four times in orbit (the demo twice, the F´ deployment
twice) on ESA's OPS-SAT PRETTY, from October 18 to November 20, 2026. A
mission qualifies it with its own hardware and operator before it controls
anything that can cause harm.

In scope:

- The decision core (`quorum`) and its C interface (`quorum-ffi`): a wrong verdict
  for some set of replies, or a crash.
- The demo (`quorum`) and the bench: a way to make the voter deliver a value that
  no replica agreed on.
- The F´ components in `fprime/Mru`.

## Supported versions

Only the latest release gets fixes.
