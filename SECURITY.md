# Security policy

## Reporting a vulnerability

Please do not publish exploits, production credentials, private server addresses, room tickets, personal data or unredacted diagnostic logs in a public issue. If private vulnerability reporting is enabled, use the repository's **Security ? Report a vulnerability** option. Otherwise open a minimal issue asking the maintainer to establish a private reporting channel, without including vulnerability details.

Include the affected client/version, a minimal reproduction using synthetic data, expected and actual behavior, impact and any suggested mitigation. Do not test against systems or accounts without authorization.

## Deployment and updates

Use a trusted TLS endpoint for remote connections, keep signing material and service credentials outside source control, and review the deployment scripts before running privileged commands. Use the latest published release where practical; older releases may not receive fixes. The project is provided without a security certification or guarantee.
