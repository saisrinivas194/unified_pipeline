# Architecture Overview

## System Design

The unified pipeline suite combines four separate pipelines into one shared system with common infrastructure and utilities.

## Directory Structure

```
unified_pipeline/
├── shared/                          # Shared utilities
│   ├── __init__.py
│   ├── firebase_connector.py        # Firebase connection management
│   ├── index_align_connector.py    # IndexAlign DB connection via SSH
│   ├── snowflake_connector.py      # Snowflake connection management
│   ├── entity_matcher.py           # Fuzzy matching utilities
│   └── edge_case_flagger.py        # Edge case detection and flagging
│
├── pipelines/                       # Individual pipeline modules
│   ├── __init__.py
│   ├── executive_pipeline.py       # Executive/employee data pipeline
│   ├── company_pac_pipeline.py     # Company PAC donation pipeline
│   ├── company_issues_pipeline.py  # Company issue positions pipeline
│   └── politician_issues_pipeline.py # Politician issue ratings pipeline
│
├── unified_cli.py                  # Unified command-line interface
├── requirements.txt                # Python dependencies
├── README.md                       # Main documentation
├── SETUP.md                        # Setup instructions
└── ARCHITECTURE.md                 # This file
```

## Component Overview

### Shared Utilities

#### FirebaseConnector
- Manages Firebase Admin SDK initialization
- Provides database reference access
- Handles ticker-to-company-ID mapping

#### IndexAlignConnector
- Establishes SSH tunnel to IndexAlign server
- Manages MySQL database connection
- Handles connection cleanup

#### SnowflakeConnector
- Manages Snowflake database connection
- Executes SQL queries
- Returns results as dictionaries

#### EntityMatcher
- Normalizes strings for comparison
- Calculates similarity scores (name, company, executive)
- Provides fuzzy matching utilities

#### EdgeCaseFlagger
- Detects edge cases requiring manual review
- Exports flagged cases to JSON files
- Provides summary statistics

### Pipeline Modules

#### ExecutivePipeline
- Groups executive records by person (across companies)
- Uses weighted similarity scoring
- Flags uncertain matches for review
- Stores person records and company links in Firebase

#### CompanyPACPipeline
- Ingests PAC donation data from IndexAlign
- Matches companies to Firebase company IDs
- Aggregates donations by company
- Flags unmatched companies

#### CompanyIssuesPipeline
- Ingests company issue positions from IndexAlign
- Maps tickers to company IDs
- Validates issue counts (expects 8 per company)
- Stores issue positions in Firebase

#### PoliticianIssuesPipeline
- Ingests politician issue ratings from Snowflake
- Maps candidate names to politician IDs
- Transforms issue values to standardized format (1, 0, -1)
- Stores issue ratings in Firebase

## Data Flow

### Executive Pipeline
```
IndexAlign DB (executives table)
  → Group by person (fuzzy matching)
  → Flag uncertain matches
  → Manual review
  → Firebase (/executives, /person_companies)
```

### Company PAC Pipeline
```
IndexAlign DB (pac_donations table)
  → Match companies to Firebase IDs
  → Aggregate donations
  → Flag unmatched companies
  → Firebase (/company_pac)
```

### Company Issues Pipeline
```
IndexAlign DB (issues table)
  → Map tickers to company IDs
  → Validate issue counts
  → Flag companies with wrong counts
  → Firebase (/issues)
```

### Politician Issues Pipeline
```
Snowflake (CANDIDATE_ISSUE_RATINGS view)
  → Map names to politician IDs
  → Transform issue values
  → Flag unmatched politicians
  → Firebase (/politician_issues)
```

## Firebase Data Structure

```
/executives/
  [person_name]/
    name: string
    address: string
    companies: array
    titles: array
    grouped_from: int
    all_variations: array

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

## Edge Case Detection

The system automatically flags edge cases for manual review:

1. **Executive Pipeline**
   - Groups with similarity scores between 75-85%
   - High confidence (>85%) groups are auto-approved
   - Low confidence (<75%) groups are not grouped

2. **Company PAC Pipeline**
   - Companies that couldn't be matched to Firebase
   - Includes attempted matches with scores

3. **Company Issues Pipeline**
   - Companies without exactly 8 issues
   - Tickers without company ID mappings

4. **Politician Issues Pipeline**
   - Politicians that couldn't be matched to existing IDs
   - Includes attempted matches with scores

## Configuration

All configuration is done via environment variables in `.env`:

- **Firebase**: Project ID, credentials, database URL
- **IndexAlign**: SSH host, database credentials
- **Snowflake**: Account, credentials, warehouse, database, schema
- **Pipeline Settings**: Thresholds, paths, table names

## Error Handling

- All connections are wrapped in try/except blocks
- Errors are logged with detailed messages
- Failed pipelines don't stop other pipelines
- Edge cases are flagged rather than failing

## Extensibility

The system is designed to be easily extensible:

1. **Add new pipelines**: Create a new module in `pipelines/`
2. **Add new utilities**: Add to `shared/` directory
3. **Modify matching**: Update `EntityMatcher` class
4. **Add edge cases**: Extend `EdgeCaseFlagger` class

## Testing

To test individual components:

```python
from shared.firebase_connector import FirebaseConnector
ref = FirebaseConnector.initialize()

from pipelines.executive_pipeline import ExecutivePipeline
pipeline = ExecutivePipeline()
pipeline.run()
```

## Performance Considerations

- Connections are reused where possible
- Batch operations are used for Firebase writes
- Fuzzy matching is optimized with thresholds
- Edge cases are collected and exported at the end

## Security

- Credentials stored in `.env` file (not committed)
- SSH keys used for IndexAlign access
- Firebase service account with minimal required permissions
- Read-only database users recommended
