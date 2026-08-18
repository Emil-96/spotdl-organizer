import logging

import spotipy

from .config import load_settings
from .spotify_client import build_oauth


def main() -> None:
    logging.basicConfig(level="INFO", format="%(message)s")
    settings = load_settings()
    if not settings.client_id or not settings.client_secret:
        raise SystemExit("SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET must be set")

    auth = build_oauth(settings, open_browser=False)
    token = auth.cache_handler.get_cached_token()
    if not token or auth.is_token_expired(token):
        url = auth.get_authorize_url()
        print("\n1. Open this URL in a browser and authorize the app:\n")
        print(f"   {url}\n")
        print("2. You will be redirected to your redirect URI (it may show an error page).")
        print("   Copy the FULL redirect URL from the address bar and paste it below.\n")
        response = input("Redirect URL: ").strip()
        code = auth.parse_response_code(response)
        auth.get_access_token(code, as_dict=False, check_cache=False)

    user = spotipy.Spotify(auth_manager=auth).current_user()
    print(f"\nAuthorized as {user.get('display_name') or user.get('id')}.")
    print(f"Token cached at {settings.spotipy_cache}")


if __name__ == "__main__":
    main()
