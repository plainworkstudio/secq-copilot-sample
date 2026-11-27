# Data Protection

## Encryption at Rest

Customer data is encrypted at rest with AES-256 using managed key management services.
Encryption keys are rotated annually and access to keys is restricted to the security team.

## Encryption in Transit

All external traffic is protected with TLS 1.2 or later.
Internal service-to-service traffic is authenticated with short-lived certificates.
