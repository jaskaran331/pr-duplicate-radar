# Security

PR Duplicate Radar only reads pull request metadata from the GitHub API. It
never writes to a repository, and a token is used solely as an
`Authorization` header to `api.github.com`. A read-only token with
pull-request read access is sufficient; never give it more.

If you find a security issue, please open a private security advisory on
this repository rather than a public issue.
