"""
Argon2id password hasher tuned for single- and multi-core deployments.

Follows OWASP Password Storage Cheat Sheet interactive Argon2id guidelines:
- Production / Dev: memory_cost=19456 KiB (19 MiB), time_cost=2, parallelism=1
- Automated test runs: lightweight parameters so suites execute quickly while
  still using real Argon2id hashing and verification.
"""
from django.contrib.auth.hashers import Argon2PasswordHasher


class JobPilotArgon2PasswordHasher(Argon2PasswordHasher):
    time_cost = 2
    memory_cost = 19456
    parallelism = 1


class FastTestArgon2PasswordHasher(Argon2PasswordHasher):
    time_cost = 1
    memory_cost = 1024
    parallelism = 1
