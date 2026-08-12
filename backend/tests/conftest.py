import os

# API integration tests intentionally exercise multi-user isolation. Public
# registration remains disabled in every real deployment unless an operator
# explicitly opts in.
os.environ.setdefault("APP_ALLOW_PUBLIC_REGISTRATION", "true")
os.environ.setdefault("APP_EXPOSE_VERIFICATION_TOKEN", "true")
