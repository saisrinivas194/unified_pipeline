# Setup Guide

## Prerequisites

- Python 3.8 or newer
- Firebase Realtime Database enabled
- SSH access to Index Align server
- Snowflake account credentials

## Installation

1. **Install dependencies:**

```bash
cd unified_pipeline
pip install -r requirements.txt
```

2. **Setup environment variables:**

Create a `.env` file in the `unified_pipeline` directory:

```bash
cp .env.example .env
# Edit .env with your credentials
```

Required environment variables:

### Firebase Configuration
- `FIREBASE_PROJECT_ID` - Your Firebase project ID
- `FIREBASE_PRIVATE_KEY_ID` - Private key ID from service account
- `FIREBASE_PRIVATE_KEY` - Private key (with escaped newlines)
- `FIREBASE_CLIENT_EMAIL` - Service account email
- `FIREBASE_CLIENT_ID` - Client ID
- `FIREBASE_DATABASE_URL` - Realtime Database URL

### Index Align Configuration
- `INDEX_ALIGN_SSH_HOST` - SSH hostname
- `INDEX_ALIGN_SSH_USER` - SSH username
- `INDEX_ALIGN_SSH_PORT` - SSH port (default: 22)
- `INDEX_ALIGN_SSH_KEY_PATH` - Path to SSH private key
- `INDEX_ALIGN_DB_HOST` - Database host (usually 127.0.0.1)
- `INDEX_ALIGN_DB_PORT` - Database port (default: 3306)
- `INDEX_ALIGN_DB_NAME` - Database name
- `INDEX_ALIGN_DB_USER` - Database username
- `INDEX_ALIGN_DB_PASSWORD` - Database password

### Snowflake Configuration
- `SNOWFLAKE_ACCOUNT` - Account identifier
- `SNOWFLAKE_USER` - Username
- `SNOWFLAKE_PASSWORD` - Password
- `SNOWFLAKE_WAREHOUSE` - Warehouse name
- `SNOWFLAKE_DATABASE` - Database name
- `SNOWFLAKE_SCHEMA` - Schema name
- `SNOWFLAKE_ROLE` - Role name (optional)
- `SNOWFLAKE_VIEW` - View name for politician issues

## Usage

### Run All Pipelines

```bash
python unified_cli.py --all
```

### Run Specific Pipelines

```bash
# Executive pipeline only
python unified_cli.py --executive

# Company PAC pipeline only
python unified_cli.py --company-pac

# Company issues pipeline only
python unified_cli.py --company-issues

# Politician issues pipeline only
python unified_cli.py --politician-issues

# Multiple pipelines
python unified_cli.py --executive --company-issues
```

### Review Mode

Enable review mode to flag edge cases for manual review:

```bash
python unified_cli.py --all --review
```

### Custom Options

```bash
# Executive pipeline with custom thresholds
python unified_cli.py --executive \
  --similarity-threshold 80 \
  --uncertainty-threshold 90

# Custom table names
python unified_cli.py --executive \
  --executive-table my_executives_table

# Custom Snowflake view
python unified_cli.py --politician-issues \
  --snowflake-view ANALYTICS.MRT_ADMIN.CANDIDATE_ISSUE_RATINGS__NEEDED
```

## Pipeline Details

### Executive Pipeline

- **Input**: `executives` table from IndexAlign
- **Process**: Groups executive records by person (across companies), uses fuzzy matching
- **Output**: 
  - `/executives/[person_name]` - Person records with all companies
  - `/person_companies/[company]/[person_name]` - Company-person links
- **Edge Cases**: Groups with similarity scores between 75-85%

### Company PAC Pipeline

- **Input**: `pac_donations` table from IndexAlign
- **Process**: Matches companies to Firebase company IDs, aggregates donations
- **Output**: `/company_pac/[company_id]` - PAC donation data
- **Edge Cases**: Companies that couldn't be matched

### Company Issues Pipeline

- **Input**: `issues` table from IndexAlign
- **Process**: Maps tickers to company IDs, validates issue counts
- **Output**: `/issues/[company_id]/[issue_name]` - Issue positions
- **Edge Cases**: Companies without exactly 8 issues

### Politician Issues Pipeline

- **Input**: Snowflake view (default: `CANDIDATE_ISSUE_RATINGS__CURRENT`)
- **Process**: Maps candidate names to politician IDs, transforms issue values
- **Output**: `/politician_issues/[politician_id]/[issue_name]` - Issue ratings (1, 0, -1)
- **Edge Cases**: Politicians that couldn't be matched to existing IDs

## Edge Case Review

Edge cases are automatically flagged and exported to JSON files:

- `executive_flagged_YYYYMMDD_HHMMSS.json` - Uncertain executive matches
- `company_pac_flagged_YYYYMMDD_HHMMSS.json` - Unmatched companies
- `company_issues_flagged_YYYYMMDD_HHMMSS.json` - Companies with wrong issue counts
- `politician_issues_flagged_YYYYMMDD_HHMMSS.json` - Unmatched politicians
- `unified_flagged_cases_YYYYMMDD_HHMMSS.json` - All flagged cases combined

Review these files before approving uploads.

## Troubleshooting

### Firebase Connection Issues

- Verify service account credentials in `.env`
- Check that Realtime Database is enabled
- Verify `FIREBASE_DATABASE_URL` is correct

### Index Align Connection Issues

- Test SSH connection: `ssh ubuntu@indexalign`
- Check SSH key permissions: `chmod 600 ~/.ssh/id_rsa`
- Verify database credentials in `.env`

### Snowflake Connection Issues

- Verify account identifier format (e.g., `xy12345.us-east-1`)
- Check warehouse, database, and schema names
- Ensure user has proper permissions

### Import Errors

If you get import errors, make sure you're running from the `unified_pipeline` directory:

```bash
cd unified_pipeline
python unified_cli.py --all
```

Or install the package in development mode:

```bash
pip install -e .
```

## Support

For detailed information about each pipeline, see the individual pipeline documentation or check the code comments.
