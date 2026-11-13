import os
import logging
import pandas as pd
import numpy as np
import pandas_gbq as pgbq
import uuid
import time

from google.cloud import bigquery
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional

from setup import (
    atproto,
    bigquery_client,
    PROJECT_ID,
    DATASET_ID,
    FEED_BATCH_SIZE,
    DEFAULT_RETRIES,
    MAX_POSTS_PER_FEED
)
from utils import parse_iso

# Set up log to file and stream output
log_dir = "logs"
os.makedirs(log_dir, exist_ok=True)

timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
log_file = os.path.join(log_dir, f"scrape_{timestamp}.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)
logger.info(f"Writing logs to file: scrape_{timestamp}.log")


def fetch_non_indexed_profiles(limit: int = 50) -> pd.DataFrame:
    """
    Fetch non-indexed profiles from BigQuery. By default, this is limited
    to batches of 50 profiles at a time to ensure the posts don't grow
    exponentially. We also sort by follower count to ensure that we're more likely
    to fetch profiles of maintainers of prominent feeds.

    :param limit: The maximum number of non-indexed profiles to return, default 50.
    :type limit: int
    :return: a list of non-indexed profiles
    """

    query = f"""
        select 
            did
        from {PROJECT_ID}.{DATASET_ID}.profiles f
        where indexed = false
        qualify rank() over (
            order by feedgens desc
        ) between 3 and 50
    """
    df = bigquery_client.query(query).to_dataframe()
    return df["did"].tolist()


def request_with_retries(method, request_body: Dict[str, Any], retries: int = DEFAULT_RETRIES):
    """
    Execute API request with retry logic.
    """
    retry_count = DEFAULT_RETRIES
    while retry_count > 0 and atproto._remaining > 0:
        if atproto._remaining > 0:
            try:
                return method(request_body)
            except Exception as e:
                retry_count -= 1
                logging.warning(f"Request failed. Retries left: {retry_count}. Error: {e}")
                if retry_count == 0:
                    logging.error("Max retries reached.")
                    return None
        else:
            ## rate limit hit, wait until cooldown
            sleep_time = int(atproto._reset) - int(time.time())
            logging.warning(f"Rate limit hit, waiting {sleep_time} seconds for reset...")
            if sleep_time > 0:
                time.sleep(sleep_time)


def fetch_all_responses(method, request_body: dict, limit=None):
    """
    Fetch all paginated responses from the API.

    :param method: the function defining the atproto endpoint to call
    :type method: callable
    :param request_body: the actual contents of the request to make
    :type request_body: dict
    :param limit: by default none, a maximum number of respones to return.
    :type limit: int, optional
    :return: A list containing all repsonses
    :rtype: list
    """
    resps = []
    resp = request_with_retries(method, request_body)
    if not resp:
        return resps

    resps.append(resp)
    cursor = getattr(resp, 'cursor', None)
    while cursor and (limit is None or len(resps) < limit):
        request_body['cursor'] = cursor
        resp = request_with_retries(method, request_body)
        if not resp:
            break
        resps.append(resp)
        cursor = getattr(resp, 'cursor', None)
    return resps


def save_to_bigquery(table_name: str, df: pd.DataFrame, merge_on: Optional[List[str]] = None) -> None:
    """
    Insert data into BigQuery table.

    :param table_name: The table defining the GCP table to store your data to.
    :type table_name: str
    :param df: The DataFrame containing records you would like to append to GCP table.
    :type df: pd.DataFrame
    :return: None
    :rtype: None
    """
    table_id = f"{PROJECT_ID}.{DATASET_ID}.{table_name}"
    logger.info(f"Preparing to write {df.shape[0]} records to table: {table_id}")

    if df.empty:
        logger.warning("No records found in DataFrame. Skipping write.")
        return

    if not merge_on:
        try:
            job_config = bigquery.LoadJobConfig(
                write_disposition="WRITE_APPEND"
            )
            load_job = bigquery_client.load_table_from_dataframe(df, table_id, job_config=job_config)
            load_job.result()
            logger.info(f"Inserted {df.shape[0]} records into {table_name}")
        except Exception as e:
            logger.error(f"Failed to insert into {table_name}: {e}")
        return

    # create a temp table to call merge on
    temp_table_id = f"{PROJECT_ID}.{DATASET_ID}._temp_{table_name}_{uuid.uuid4().hex[:8]}"
    logger.info(f"Creating temporary table: {temp_table_id} for MERGE")

    try:
        # add data to temp table
        job_config = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE")
        load_job = bigquery_client.load_table_from_dataframe(df, temp_table_id, job_config=job_config)
        load_job.result()
        

        logger.info("Temporary table upload complete. Executing MERGE...")

        merge_condition = " AND ".join([f"T.{col} = S.{col}" for col in merge_on])
        # update_clause = ", ".join([f"{col}=S.{col}" for col in df.columns if col not in merge_on])

        query = f"""
        MERGE `{table_id}` T
        USING `{temp_table_id}` S
        ON {merge_condition}
        WHEN NOT MATCHED THEN
        INSERT ROW
        """

        query_job = bigquery_client.query(query)
        query_job.result()
    finally:
        logger.info(f"Merge into {table_id} complete. Cleaning up temp table.")
        bigquery_client.delete_table(temp_table_id, not_found_ok=True)
        logger.info(f"Temporary table {temp_table_id} deleted")


def mark_indexed(id: str, id_field, table: str) -> None:
    """
    Update an id of a profile or feed in BigQuery to set indexed to true and the time to now
    """
    query = f"""
    UPDATE `{PROJECT_ID}.{DATASET_ID}.{table}`
    SET indexed = TRUE,
        indexed_at = CURRENT_TIMESTAMP()
    WHERE {id_field} = @id
    """

    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("id", "STRING", id)
        ]
    )

    query_job = bigquery_client.query(query, job_config=job_config)
    query_job.result()
    logger.info(f"ID {id} marked as indexed.")


def scrape_all_feed_generators(profile_did: str) -> List[Dict[str, Any]]:
    """
    Return a list of all the feed generators associated with a given profile did

    :param profile_did: The provided profile DID
    :type profile_did: str
    :return: List of feeds
    """

    logger.info(f"Scraping all Feed Generators from profile_did: {profile_did}")

    responses = fetch_all_responses(
        atproto.app.bsky.feed.get_actor_feeds,
        {"actor": profile_did}
    )

    feed_list = []

    for response in responses:
        for feed in response.feeds:
            feed_list.append({
                "uri": feed.uri,
                "cid": feed.cid,
                "creator_did": feed.creator.did,
                "creator_handle": feed.creator.handle,
                "display_name": feed.display_name,
                "description": feed.description,
                "indexed": False,
                "indexed_at": pd.NaT,
            })

    logger.info(f"Found {len(feed_list)} Feed Generators")
    
    return feed_list


def scrape_feed_posts(feeds: List[Dict[str, Any]]) -> None:
    """
    Return the associated post records and records linking the feed to the post at the time
    that the post was scraped.

    :param feeds: A list of feed records
    :type feeds: List[Dict[str, Any]]
    :return: DataFrames containing the records to post to GCP
    """

    for feed in feeds:

        posts = []
        feed_posts = []

        logger.info(f"Scraping {MAX_POSTS_PER_FEED} responses from Feed Generator URI: {feed['uri']}...")

        post_responses = fetch_all_responses(
            atproto.app.bsky.feed.get_feed,
            {"feed": feed["uri"], "limit": 100}, # required by rate limits
            (MAX_POSTS_PER_FEED / 100)
        )

        logger.info(f"Returned {len(post_responses)} responses from Feed Generator URI: {feed['uri']}")

        indexed_time = datetime.now(timezone.utc)

        for response in post_responses:
            for feed_view in response.feed:
                post_data = {
                    "uri": feed_view.post.uri,
                    "cid": feed_view.post.cid,
                    "author_did": feed_view.post.author.did,
                    "author_handle": feed_view.post.author.handle,
                    "text": feed_view.post.record.text,
                    "like_count": feed_view.post.like_count,
                    "quote_count": feed_view.post.quote_count,
                    "reply_count": feed_view.post.reply_count,
                    "repost_count": feed_view.post.repost_count,
                    "created_at": parse_iso(feed_view.post.record.created_at),
                    "indexed_at": indexed_time,
                }
                posts.append(post_data)

                feed_posts.append({
                    "feed_uri": feed["uri"],
                    "post_uri": post_data["uri"],
                    "indexed_at": indexed_time,
                })

        logger.info(f"Saving {len(posts)} posts to BigQuery...")
        
        save_to_bigquery("posts", pd.DataFrame(posts), merge_on=["uri"])
        save_to_bigquery("feed_posts", pd.DataFrame(feed_posts))

        mark_indexed(feed["uri"], "uri", "feeds")
    

def scrape_all_profiles(profile_dids: List[str]) -> Dict[str, Any]:

    did_lists = [profile_dids[i:i + 25] for i in range(0, len(profile_dids), 25)]

    profiles = []

    for batch in did_lists:
        response = request_with_retries(
            atproto.app.bsky.actor.get_profiles, 
            {"actors": batch}
        )
        if not response:
            logger.error(f"Failed to fetch profiles for list: {batch}")
            return

        for profile in response.profiles:
            profiles.append({
                'did': profile.did,
                'handle': profile.handle,
                'display_name': getattr(profile, 'displayName', None),
                'description': getattr(profile, 'description', None),
                'feedgens': getattr(profile.associated, 'feedgens', None),
                'followers_count': getattr(profile, 'followers_count', None),
                'follows_count': getattr(profile, 'follows_count', None),
                'indexed': False,
                'indexed_at': pd.NaT
            })

    return profiles


def index_profile(profile_did: str) -> None:

    logger.info(f"Indexing profile {profile_did}...")

    found_feeds = scrape_all_feed_generators(profile_did)

    logger.info(f"Writing profile feed generators to BigQuery")
    found_feeds_df = pd.DataFrame(found_feeds)
    found_feeds_df['indexed_at'] = pd.to_datetime(found_feeds_df['indexed_at'], utc=True)
    save_to_bigquery("feeds", found_feeds_df)

    while (len(found_feeds) > 0):
        scrape_feed_posts(found_feeds[:FEED_BATCH_SIZE])
        found_feeds = found_feeds[FEED_BATCH_SIZE:]

    logger.info(f"Finding potential profiles to scrape for profile {profile_did}")

    profiles_to_add = []

    logger.info(f"Scraping follows for profile {profile_did}...")
    follow_responses = fetch_all_responses(
        atproto.app.bsky.graph.get_follows,
        {"actor": profile_did, "limit": 100}
    )
    follow_dids = [
        follower["did"]
        for response in follow_responses
        for follower in response.model_dump()["follows"]
    ]
    follows = scrape_all_profiles(follow_dids)
    for follow in follows:
        if follow['feedgens'] > 0:
            profiles_to_add.append(follow)

    logger.info(f"Found {len(profiles_to_add)} from follows.")

    # hiding filter from follower search, as we can find sufficient 
    # profiles from follows currently
    #
    # logger.info(f"Scraping followers from profile {profile_did}...")
    # follower_responses = fetch_all_responses(
    #     atproto.app.bsky.graph.get_followers,
    #     {"actor": profile_did, "limit": 100}
    # )
    # follower_dids = [
    #     follower["did"]
    #     for response in follower_responses
    #     for follower in response.model_dump()["followers"]
    # ]
    # followers = scrape_all_profiles(follower_dids)
    # for follower in followers:
    #     if follower['feedgens'] > 0:
    #         profiles_to_add.append(follower)

    profiles_to_add = pd.DataFrame(profiles_to_add).drop_duplicates()

    logger.info(f"Found {profiles_to_add.shape[0]} from follows and followers.")

    if not profiles_to_add.empty:
        # fixed datetime column for gbq
        profiles_to_add['indexed_at'] = pd.to_datetime(profiles_to_add['indexed_at'], utc=True)

        # merge the new profiles to gbq
        save_to_bigquery("profiles", profiles_to_add, merge_on=["did"])

    logger.info(f"Marking record as indexed for profile {profile_did}...")
    mark_indexed(profile_did, "did", "profiles")

    logger.info(f"Finished indexing profile: {profile_did}")


def process_profiles():
    """
    Fetch non-indexed profiles and process them.
    """
    logger.info("Fetching non-indexed profiles from BigQuery...")
    profile_dids = fetch_non_indexed_profiles()

    if not profile_dids:
        logger.info("No profiles to index. Exiting.")
        return

    logger.info(f"Processing {len(profile_dids)} profiles...")

    for profile in profile_dids:
        index_profile(profile)

    logger.info("All profiles processed.")


if __name__ == "__main__":
    # Log in to Bluesky
    logger.info("Beginning Scraping Process")

    process_profiles()
