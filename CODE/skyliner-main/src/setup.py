import os
import logging
import yaml
from pathlib import Path
from google.cloud import bigquery

from atproto import Client

class RateLimitedClient(Client):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)

        self._limit = self._remaining = self._reset = None

    def get_rate_limit(self):
        return self._limit, self._remaining, self._reset

    def _invoke(self, *args, **kwargs):
        response = super()._invoke(*args, **kwargs)

        self._limit = int(response.headers.get('ratelimit-limit'))
        self._remaining = int(response.headers.get('ratelimit-remaining'))
        self._reset = response.headers.get('ratelimit-reset')

        return response

config_path = Path(__file__).resolve().parent / "config.yml"

with open(config_path, "r") as config_file:
    config = yaml.safe_load(config_file)

os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = config["gcp"]["google_application_credentials"]

# hide every request by default from HTTPX
if os.getenv("DEBUG_MODE", "False") == "True":
    httpx_logger = logging.getLogger("httpx")
    httpx_logger.setLevel(logging.DEBUG)
else:
    httpx_logger = logging.getLogger("httpx")
    httpx_logger.setLevel(logging.WARNING)

# GCP Config
PROJECT_ID = config["gcp"]["gcp_project_id"]
DATASET_ID = config["gcp"]["gcp_dataset_id"]
bigquery_client = bigquery.Client(project=PROJECT_ID)

# configure Bsky connection
BSKY_USERNAME = config["bsky"]["bsky_username"]
BSKY_PASSWORD = config["bsky"]["bsky_password"]
atproto = RateLimitedClient()
user_profile = atproto.login(BSKY_USERNAME, BSKY_PASSWORD)

# load scraping settings
FEED_BATCH_SIZE = config["scraping"]["feed_batch_size"]
DEFAULT_RETRIES = config["scraping"]["default_retries"]
MAX_POSTS_PER_FEED = config["scraping"]["max_posts_per_feed"]
THREADS = config["scraping"]["max_posts_per_feed"]
