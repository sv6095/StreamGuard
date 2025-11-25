# StreamGuard: Real-Time Fraud Analytics

## Overview

StreamGuard delivers continuous surveillance of Unified Payment Credential (UPC) activity by blending historical insight with live transaction feeds. The platform leans on AWS-native services and open-source tooling to ingest, enrich, evaluate, and visualize events the moment they occur.

## Description

Historical transaction snapshots live in Amazon S3, while Apache Spark consumes a real-time stream from Confluent Kafka. Spark compares new activity against curated rules and historical patterns keyed off the Unified Payment Credential (UPC), labels each event, and persists enriched results back to S3 for downstream consumption.

### Continuous Surveillance of UPC

The UPC serves as a universal alias that lets StreamGuard monitor every funding source through the same lens. Instead of juggling card PANs, UPI IDs, bank accounts, buy-now-pay-later handles, digital wallets, prepaid instruments, or virtual cards individually, each channel is mapped to a single UPC token. Spark jobs, Glue crawlers, Athena queries, and dashboards all interact with this token, while a secure lookup service resolves it back to the correct underlying account when settlement or chargeback workflows require it. This keeps detection logic consistent and dramatically lowers the risk of leaking sensitive payment primitives.

### How UPC Works (Conceptually)

1. **Enrollment** – At onboarding, each payment instrument (card PAN, bank account, wallet handle, etc.) is vaulted and linked to a freshly minted UPC.  
2. **Routing** – When a transaction arrives, upstream services attach the UPC instead of the raw identifier. Internal services use the UPC to fetch metadata, history, and risk posture without touching the original value.  
3. **Funding Source Mapping** – The UPC directory maintains pointers to all supported rails: bank accounts, credit/debit cards, UPI IDs, digital wallets, BNPL accounts, virtual cards, and prepaid instruments.  
4. **Analytics** – StreamGuard ingests and analyzes UPC events uniformly, so cross-channel anomalies (e.g., wallet fraud spilling into card rails) surface immediately.  
5. **Decoupled Settlement** – Downstream processors that must charge or refund an instrument unwrap the UPC within a controlled environment, minimizing the blast radius of any breach.  

Query-first analytics are powered by Amazon Athena, which reads the curated data directly from S3 through the Glue Data Catalog. Tableau dashboards connect through the Athena ODBC interface, translating raw results into interactive operational views for fraud analysts.

Automation is handled through a CI/CD pipeline that provisions infrastructure with AWS CloudFormation templates. This keeps every stage—from data ingestion to visualization—reproducible and easy to evolve as fraud patterns change.

## Key Components

### Data Sources
- **Historical Data**: A curated S3 dataset containing more than eight million past transactions.
- **Streaming Data**: Live card activity delivered through Confluent Kafka topics.

### Technologies Used
- **AWS RDS**: Protects customer master data required during enrichment.
- **Apache Spark**: Runs both streaming analytics and historical batch comparisons.
- **AWS EMR**: Supplies an elastic Spark runtime for large-scale processing.
- **AWS S3**: Acts as the definitive store for curated outputs and Glue inputs.
- **AWS Glue Crawler**: Builds and updates schemas so downstream services stay in sync.
- **Amazon Athena**: Provides SQL accessibility to curated data through Glue metadata.
- **Tableau**: Presents insights with interactive exploration and alerting visuals.
- **AWS CloudFormation**: Describes and deploys every infrastructure component.
- **CI/CD Pipelines**: Coordinate automated testing, packaging, and releases.

## Workflow

1. **Data Ingestion** – Pull historic data from S3 and subscribe to Kafka streams for live events (each entry includes the UPC, formerly the card number).
2. **Processing** – Use Spark to enrich transactions and classify fraudulent behavior in near real time.
3. **Storage** – Write enriched results, labels, and audit fields back into structured S3 locations.
4. **Cataloging** – Run Glue crawlers to refresh table definitions in the Glue Data Catalog.
5. **Querying** – Expose datasets through Athena so analysts can run on-demand SQL queries.
6. **Visualization** – Feed Athena data into Tableau via the ODBC connector for dashboards and alerts.
7. **Automation** – Manage infrastructure and deployments with CloudFormation stacks triggered by CI/CD workflows.

# Deployment Steps

Create IAM roles with the appropriate access to S3, Kafka connectors, Glue, Athena, and CloudFormation before beginning.

## Step 1: Prepare Data Sources

- Stage historical transactions inside S3 with proper partitioning.
- Ensure Kafka topics stream current card activity with secure connectivity.
- Optionally mirror historical data inside a MySQL RDBMS for auditing or replay.

## Step 2: Configure AWS Services

- Provision the target S3 buckets for bronze, silver, and gold datasets.
- Configure Confluent Kafka networking, authentication, and topic retention.
- Author Glue crawlers and databases to keep schemas synchronized.
- Tune Athena workgroups and output locations for SQL-driven analysis.

## Step 3: Develop and Test Apache Spark Application

- Build Spark jobs that merge historical context with streaming feeds.
- Validate locally or in a dev EMR cluster to confirm detection accuracy and latency.

## Step 4: Set Up Tableau for Visualization

- Install Tableau Server or Tableau Cloud according to organizational policy.
- Connect Tableau to Athena using the ODBC driver and publish curated dashboards.

## Step 5: Automate Deployment with AWS CloudFormation and CI/CD

- Capture networking, EMR, Glue, and supporting resources inside CloudFormation templates.
- Configure your CI/CD platform to lint templates, package Spark code, and push artifacts.
- Define promotion workflows so template updates and application packages deploy consistently.

## Step 6: Deploy and Monitor Pipeline

- Launch StreamGuard stacks through CloudFormation in each environment.
- Monitor throughput, latency, and fraud detection precision with CloudWatch and Spark metrics.
- Add centralized logging and alerting to surface anomalies quickly.

## Conclusion

StreamGuard unifies data ingestion, streaming analytics, governance, and visualization into a single, repeatable workflow. With AWS services handling scale and availability, fraud teams receive timely signal, reliable historical context, and a straightforward path to iterate on new detection strategies.

## Visualization

Tableau workbooks highlight KPIs such as transaction volume, fraud-hit ratio, geo hot spots, and rule confidence. A combined command-center dashboard surfaces inbound alerts next to historical drilldowns so investigators can move from detection to action within one screen. All frontline views present the Unified Payment Credential instead of raw card numbers for safer collaboration.

### Local Streamlit Dashboard

For lightweight monitoring without Tableau, launch the bundled Streamlit app:

1. Export `STREAMGUARD_DATA_PATH` to the parquet dataset (local folder or `s3://` prefix).  
2. Install the dashboard dependencies: `pip install -r dashboard/requirements.txt`.  
3. Run `streamlit run dashboard/streamlit_app.py`.  

Use the sidebar to point to a different dataset, enter AWS credentials for temporary S3 access, or narrow the view by time range, geography, and fraud status. The detail grids label the primary identifier as the Unified Payment Credential (UPC) to keep sensitive card numbers abstracted.

#### AI-Assisted Insights (Gemini)

- Obtain a Gemini API key from [ai.google.dev](https://ai.google.dev/).  
- Set `GEMINI_API_KEY` in your environment (or paste it into the dashboard input).  
- Optional: override the default model with `STREAMGUARD_GEMINI_MODEL`.  

Once configured, the dashboard's *Gemini Insights* panel will summarize the currently filtered transactions, highlighting suspicious trends and recommended follow-ups.

