## RGBSKy Data Scraper

This is the main module controlling the Data Scraping for RGB Sky. It is written in Python, and manages dependencies with `uv`. In order to scrape data, you must configure both your local Python development environment, as well as your GCP and BlueSky accounts.

Once configured, there are additional setup steps to create the proper schema, and then begin scraping new data.

### Setup: Python

This is a [uv](https://docs.astral.sh/uv/) project, which is like pip, but rust-based and has python environment management tools built in.

you can install uv on macos and linux with:

> `curl -LsSf https://astral.sh/uv/install.sh | sh`

or on windows with:

> `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

or if you have python already, 

> `pip install uv`

then, just `cd` into this directory, and run 

> `uv venv`
> `uv sync`

and then you can check you have all the dependencies with

> `uv pip list`

### Setup: GCP and BlueSky

Once you have the main python dependencies installed there are still a few things left to configure, namely, your GCP configuration, and access to a set of BlueSky application credentials.

#### GCP and CLI

The first is to ensure you have access to a Google Cloud Platform account with the [BigQuery service enabled](https://cloud.google.com/bigquery/docs/sandbox). Once you have BigQuery access, [create a dataset](https://cloud.google.com/bigquery/docs/datasets#console). It is easiest to do from the BigQuery UI, but you can do this once authenticated from the CLI if you prefer. Take note of both your GCP Project ID as well as your Dataset ID, as you'll need to put both in your environment variables file later.

Next, as mentioned, ensure the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) is installed on your machine. To confirm it's installed properly you can run `gcloud --version` from your command line. 

Once installed, you must [authenticate](https://cloud.google.com/docs/authentication/set-up-adc-local-dev-environment) with your GCP account. To confirm you've done this correctly, check your home directory for the file `~/.config/gcloud/application_default_credentials.json`.

#### BlueSky Access

In order to use the ActivityProtocol API, create a [BlueSky](https://bsky.app/) account. We recommend creating an "App Password" as found in your account settings. Navigate to "Privacy and Security" then "App Passwords" in order to create a new one.

### Enviroment Variables file

We've provided a sample file in .env that you'll need to modify with the credentials specified above, for both BlueSky, the ID of your GCP Project and Dataset, as well as the *absolute* path to your application default credentials specified above (i.e. `/home/yourusername/.config/gcloud/application_default_credentials.json`).

### Schema Setup

In order to set up the schema and provide an entry into the BlueSky network, we have provided a list manually scraped from the BlueSky app using the ["Discover New Feeds"](https://bsky.app/feeds) feature. In order to populate your GCP BigQuery instance with the sample data and set up to scrape individual posts, navigate to the root directory of the project and run:

> `uv run src/scrape.py`

### Scraping Data

Congratulations, you're ready to scrape! To navgiate into the root directory of the project and execute the script run:

> `uv run src/scrape.py`