# 🌈 RGBSKY

RGBSKY is a data-driven application that leverages BlueSky post and network data to quantify and visualize differences between custom feed generators. It uses datasets scraped via the Activity Protocol API, then processes and visualizes the data through a multi-stage pipeline.

---

## 📁 Folder Structure

	 	├── CODE
			 ── data-science/ # Modeling and metric computation 
			 ── dva-main/ # Visualization (Flask + React) 
			 ── skyliner-main/ # Data scraping pipeline  
			 ── experiments/ # Experimental evaluation code
---

## 🔹 skyliner-main

- Contains the pipeline code for data ingestion.
- Written in Python.
- Scrapes data using the Activity Protocol API.
- Stores the scraped data in Google Cloud BigQuery for downstream use.

---

## 📊 data-science

- Handles the modeling and metric computation.
- Reads data from BigQuery, processes it, and calculates various metrics.
- Processed metrics are then stored back in GCP.

---

## 🌐 dva-main

- Manages the visualization aspect of the application.
- Backend built with Flask, serving data in JSON format.
- Frontend uses React to dynamically fetch and display metrics.

---

## 🧪 experiments

- Contains code used for experiments and evaluations.
- Useful for validating models, testing hypotheses, and analyzing results.

---

## 🛠️ Tech Stack

- Python for data scraping and modeling
- Flask for backend APIs
- React for frontend UI
- Google Cloud BigQuery for data storage
- Activity Protocol API for data sourcing

---



