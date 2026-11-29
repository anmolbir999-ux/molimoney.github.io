"""Run ONCE on your own computer to get the YouTube refresh token for GitHub secrets.

  pip install google-auth-oauthlib
  python get_refresh_token.py path/to/client_secret.json

A browser opens; sign in with the Google account that owns your YouTube channel.
"""

import sys

from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_secrets_file(
    sys.argv[1] if len(sys.argv) > 1 else "client_secret.json",
    scopes=["https://www.googleapis.com/auth/youtube.upload"],
)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("\nAdd these as GitHub repository secrets:\n")
print(f"YT_CLIENT_ID      = {creds.client_id}")
print(f"YT_CLIENT_SECRET  = {creds.client_secret}")
print(f"YT_REFRESH_TOKEN  = {creds.refresh_token}")
