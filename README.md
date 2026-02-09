# Unified Pipeline Suite

A unified data pipeline system that combines all GoodGenetus data pipelines into one shared system.

## Overview

This unified pipeline suite combines:

1. **Executive Pipeline** - Executive/employee data with person-to-company mapping
2. **Company PAC Pipeline** - Company PAC donation data from IndexAlign
3. **Company Issues Pipeline** - Company-level issue positions from IndexAlign
4. **Politician Issues Pipeline** - Politician issue ratings from Snowflake

## Features

- **Shared Infrastructure**: Common Firebase, IndexAlign, and Snowflake connections
- **Entity Matching**: Unified fuzzy matching and normalization utilities
- **Edge Case Flagging**: Automatic detection of records requiring manual review
- **Firebase Storage**: All data stored in Firebase for GoodGenetus backend
- **Unified CLI**: Single command-line interface to run all pipelines

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Setup Environment Variables

```bash
cp .env.example .env
# Edit .env with your credentials
```

Required environment variables:
- **Firebase**: Project ID, Private Key, Client Email, etc.
- **Index Align**: SSH host, database credentials, etc.
- **Snowflake**: Account, user, password, warehouse, database, schema

### 3. Run Pipelines

```bash
# Run all pipelines
python unified_cli.py --all

# Run specific pipeline
python unified_cli.py --executive
python unified_cli.py --company-pac
python unified_cli.py --company-issues
python unified_cli.py --politician-issues

# Run with review mode (flags edge cases)
python unified_cli.py --all --review
```

## Pipeline Details

### Executive Pipeline

- Ingests executive/employee data from IndexAlign
- Groups records by person (across all companies)
- Uses fuzzy matching to identify same person at different companies
- Flags uncertain matches for manual review
- Stores in Firebase: `/executives/[person_name]` and `/person_companies/[company]/[person_name]`

### Company PAC Pipeline

- Ingests PAC donation data from IndexAlign
- Normalizes company names and matches to Firebase companies
- Flags unmatched companies for review
- Stores in Firebase: `/company_pac/[company_id]`

### Company Issues Pipeline

- Ingests company-level issue positions from IndexAlign
- Normalizes issues and maps tickers to company IDs
- Validates 8 issues per company
- Flags companies with wrong issue counts
- Stores in Firebase: `/issues/[company_id]/[issue_name]`

### Politician Issues Pipeline

- Ingests politician issue ratings from Snowflake
- Maps candidate names to politician IDs using fuzzy matching
- Transforms issue values to standardized format (1, 0, -1)
- Stores in Firebase: `/politician_issues/[politician_id]/[issue_name]`

## Data Structure in Firebase

```
/executives/
  [person_name]/
    name: string
    address: string
    companies: array
    titles: array
    grouped_from: int

/person_companies/
  [company_name]/
    [person_name]/
      person_name: string
      linked_at: timestamp

/company_pac/
  [company_id]/
    donations: array
    total_amount: float
    last_updated: timestamp

/issues/
  [company_id]/
    [Issue Name]/
      Against: float
      Neutral: float
      Pro: float

/politician_issues/
  [politician_id]/
    [Issue Name]: int (1, 0, or -1)
```

## Edge Case Flagging

The system automatically flags edge cases for manual review:

- **Executive Pipeline**: Groups with similarity scores between 75-85%
- **Company PAC Pipeline**: Companies that couldn't be matched to Firebase
- **Company Issues Pipeline**: Companies without exactly 8 issues
- **Politician Issues Pipeline**: Politicians that couldn't be matched to existing IDs

Flagged cases are exported to JSON files for review before upload.

## Configuration

See `.env.example` for all configuration options.

## Architecture

```
unified_pipeline/
├── shared/
│   ├── firebase_connector.py      # Firebase connection utilities
│   ├── index_align_connector.py   # IndexAlign connection utilities
│   ├── snowflake_connector.py     # Snowflake connection utilities
│   ├── entity_matcher.py          # Fuzzy matching utilities
│   └── edge_case_flagger.py      # Edge case detection
├── pipelines/
│   ├── executive_pipeline.py      # Executive pipeline
│   ├── company_pac_pipeline.py   # Company PAC pipeline
│   ├── company_issues_pipeline.py # Company issues pipeline
│   └── politician_issues_pipeline.py # Politician issues pipeline
├── unified_cli.py                 # Unified CLI interface
├── requirements.txt
└── README.md
```

## Support

For detailed setup instructions, see the individual pipeline documentation or check the code comments.
