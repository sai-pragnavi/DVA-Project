import numpy as np
import pandas as pd
import pandas_gbq
from google.cloud import bigquery

from setup import bigquery_client, atproto, PROJECT_ID, DATASET_ID

tables = {
    "profiles": [
        bigquery.SchemaField("did", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("handle", "STRING"),
        bigquery.SchemaField("display_name", "STRING"),
        bigquery.SchemaField("description", "STRING"),
        bigquery.SchemaField("feedgens", "INTEGER"),
        bigquery.SchemaField("followers_count", "INTEGER"),
        bigquery.SchemaField("follows_count", "INTEGER"),
        bigquery.SchemaField("indexed", "BOOLEAN"),
        bigquery.SchemaField("indexed_at", "TIMESTAMP"),
    ],
    "feeds": [
        bigquery.SchemaField("uri", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("cid", "STRING"),
        bigquery.SchemaField("creator_did", "STRING"),
        bigquery.SchemaField("creator_handle", "STRING"),
        bigquery.SchemaField("display_name", "STRING"),
        bigquery.SchemaField("description", "STRING"),
        bigquery.SchemaField("indexed", "BOOLEAN"),
        bigquery.SchemaField("indexed_at", "TIMESTAMP"),
    ],
    "posts": [
        bigquery.SchemaField("uri", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("cid", "STRING"),
        bigquery.SchemaField("author_did", "STRING"),
        bigquery.SchemaField("author_handle", "STRING"),
        bigquery.SchemaField("text", "STRING"),
        bigquery.SchemaField("like_count", "INTEGER"),
        bigquery.SchemaField("quote_count", "INTEGER"),
        bigquery.SchemaField("reply_count", "INTEGER"),
        bigquery.SchemaField("repost_count", "INTEGER"),
        bigquery.SchemaField("created_at", "TIMESTAMP"),
        bigquery.SchemaField("indexed_at", "TIMESTAMP"),
    ],
    "feed_posts": [
        bigquery.SchemaField("feed_uri", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("post_uri", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("indexed_at", "TIMESTAMP"),
    ],
}

if __name__ == "__main__":

    # Delete tables if they already exist
    for table_name in tables:
        table_id = f"{PROJECT_ID}.{DATASET_ID}.{table_name}"
        try:
            bigquery_client.delete_table(table_id, not_found_ok=True)
            print(f"Deleted table {table_name} (if it existed).")
        except Exception as e:
            print(f"Error deleting table {table_name}: {e}")

    # push tables to BigQuery
    for table_name, schema in tables.items():
        table_id = f"{PROJECT_ID}.{DATASET_ID}.{table_name}"
        table = bigquery.Table(table_id, schema=schema)

        try:
            bigquery_client.create_table(table, exists_ok=True)
            print(f"Table {table_name} created or already exists.")
        except Exception as e:
            print(f"Error creating table {table_name}: {e}")

    # populate authors table with seed data
    profiles_df = pd.read_csv("../sample_data/sample_feeds.csv")

    # reformat data to IDs for API
    profiles_df.loc[:, "DID"] = "did:plc:" + profiles_df["DID"]
    profiles = profiles_df['DID'].unique().tolist()

    # split into sublists of 25 for API
    profile_sublists = [profiles[i:i+25] for i in range(0, len(profiles), 25)]

    # fetch initial profiles to begin indexing process
    profiles = []
    for sublist in profile_sublists:
        res = atproto.app.bsky.actor.get_profiles({
            'actors': sublist
        })

        if res:
            for profile in res.profiles:
                # drop any that may have removed feeds since initial fetching
                if (getattr(profile.associated, "feedgens", None) or 0) > 0:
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

    profiles_df = pd.DataFrame(profiles)

    # write to big query
    pandas_gbq.to_gbq(
        profiles_df,
        project_id=PROJECT_ID,
        destination_table=f"{DATASET_ID}.profiles",
        table_schema=[{'name': field.name, 'type': field.field_type} for field in tables["profiles"]],
        if_exists='replace'
    )
