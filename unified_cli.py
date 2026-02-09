#!/usr/bin/env python3
"""
Unified CLI for running all GoodGenetus data pipelines.
"""

import argparse
import sys
import os
from typing import List

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pipelines.executive_pipeline import ExecutivePipeline
from pipelines.company_pac_pipeline import CompanyPACPipeline
from pipelines.company_issues_pipeline import CompanyIssuesPipeline
from pipelines.politician_issues_pipeline import PoliticianIssuesPipeline
from shared.edge_case_flagger import EdgeCaseFlagger


def run_executive_pipeline(flagger: EdgeCaseFlagger, args) -> bool:
    """Run the executive pipeline."""
    pipeline = ExecutivePipeline(flagger)
    return pipeline.run(
        table_name=getattr(args, 'table_name', 'executives'),
        similarity_threshold=getattr(args, 'similarity_threshold', 75.0),
        uncertainty_threshold=getattr(args, 'uncertainty_threshold', 85.0),
        auto_approve_high_confidence=not getattr(args, 'review', False)
    )


def run_company_pac_pipeline(flagger: EdgeCaseFlagger, args) -> bool:
    """Run the company PAC pipeline."""
    pipeline = CompanyPACPipeline(flagger)
    return pipeline.run(
        table_name=getattr(args, 'table_name', 'pac_donations')
    )


def run_company_issues_pipeline(flagger: EdgeCaseFlagger, args) -> bool:
    """Run the company issues pipeline."""
    pipeline = CompanyIssuesPipeline(flagger)
    return pipeline.run(
        table_name=getattr(args, 'table_name', 'issues'),
        expected_issues_per_company=getattr(args, 'expected_issues', 8)
    )


def run_politician_issues_pipeline(flagger: EdgeCaseFlagger, args) -> bool:
    """Run the politician issues pipeline."""
    pipeline = PoliticianIssuesPipeline(flagger)
    return pipeline.run(
        view_name=getattr(args, 'view_name', None)
    )


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Unified Pipeline Suite for GoodGenetus Data Processing',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run all pipelines
  python unified_cli.py --all

  # Run specific pipelines
  python unified_cli.py --executive --company-issues

  # Run with review mode (flags edge cases)
  python unified_cli.py --all --review

  # Run executive pipeline with custom thresholds
  python unified_cli.py --executive --similarity-threshold 80 --uncertainty-threshold 90
        """
    )
    
    # Pipeline selection
    parser.add_argument('--all', action='store_true',
                       help='Run all pipelines')
    parser.add_argument('--executive', action='store_true',
                       help='Run executive pipeline')
    parser.add_argument('--company-pac', action='store_true',
                       help='Run company PAC pipeline')
    parser.add_argument('--company-issues', action='store_true',
                       help='Run company issues pipeline')
    parser.add_argument('--politician-issues', action='store_true',
                       help='Run politician issues pipeline')
    
    # Review mode
    parser.add_argument('--review', action='store_true',
                       help='Enable review mode (flags edge cases for manual review)')
    
    # Executive pipeline options
    parser.add_argument('--similarity-threshold', type=float, default=75.0,
                       help='Similarity threshold for executive grouping (default: 75.0)')
    parser.add_argument('--uncertainty-threshold', type=float, default=85.0,
                       help='Uncertainty threshold for executive review (default: 85.0)')
    
    # Table/view names
    parser.add_argument('--executive-table', type=str, default='executives',
                       help='Executive table name in IndexAlign (default: executives)')
    parser.add_argument('--pac-table', type=str, default='pac_donations',
                       help='PAC donations table name in IndexAlign (default: pac_donations)')
    parser.add_argument('--issues-table', type=str, default='issues',
                       help='Issues table name in IndexAlign (default: issues)')
    parser.add_argument('--snowflake-view', type=str, default=None,
                       help='Snowflake view name (default: from env var)')
    
    # Company issues options
    parser.add_argument('--expected-issues', type=int, default=8,
                       help='Expected number of issues per company (default: 8)')
    
    args = parser.parse_args()
    
    # Determine which pipelines to run
    pipelines_to_run = []
    
    if args.all:
        pipelines_to_run = ['executive', 'company_pac', 'company_issues', 'politician_issues']
    else:
        if args.executive:
            pipelines_to_run.append('executive')
        if args.company_pac:
            pipelines_to_run.append('company_pac')
        if args.company_issues:
            pipelines_to_run.append('company_issues')
        if args.politician_issues:
            pipelines_to_run.append('politician_issues')
    
    if not pipelines_to_run:
        parser.print_help()
        print("\nERROR: No pipelines selected. Use --all or select specific pipelines.")
        sys.exit(1)
    
    # Set table names in args
    args.table_name = args.executive_table  # Will be overridden per pipeline
    
    # Initialize edge case flagger
    flagger = EdgeCaseFlagger()
    
    # Run selected pipelines
    print("=" * 80)
    print("UNIFIED PIPELINE SUITE")
    print("=" * 80)
    print(f"\nRunning {len(pipelines_to_run)} pipeline(s): {', '.join(pipelines_to_run)}")
    if args.review:
        print("Review mode: ENABLED (edge cases will be flagged)")
    print()
    
    results = {}
    
    for pipeline_name in pipelines_to_run:
        print("\n" + "=" * 80)
        print(f"Starting {pipeline_name.replace('_', ' ').title()} Pipeline")
        print("=" * 80)
        
        # Set appropriate table name
        if pipeline_name == 'executive':
            args.table_name = args.executive_table
        elif pipeline_name == 'company_pac':
            args.table_name = args.pac_table
        elif pipeline_name == 'company_issues':
            args.table_name = args.issues_table
        elif pipeline_name == 'politician_issues':
            args.view_name = args.snowflake_view
        
        try:
            if pipeline_name == 'executive':
                success = run_executive_pipeline(flagger, args)
            elif pipeline_name == 'company_pac':
                success = run_company_pac_pipeline(flagger, args)
            elif pipeline_name == 'company_issues':
                success = run_company_issues_pipeline(flagger, args)
            elif pipeline_name == 'politician_issues':
                success = run_politician_issues_pipeline(flagger, args)
            else:
                print(f"ERROR: Unknown pipeline: {pipeline_name}")
                success = False
            
            results[pipeline_name] = success
            
        except KeyboardInterrupt:
            print("\n\n[CANCELLED] Pipeline interrupted by user")
            results[pipeline_name] = False
            break
        except Exception as e:
            print(f"\nERROR: Pipeline {pipeline_name} failed with exception: {str(e)}")
            import traceback
            traceback.print_exc()
            results[pipeline_name] = False
    
    # Summary
    print("\n" + "=" * 80)
    print("PIPELINE SUMMARY")
    print("=" * 80)
    
    for pipeline_name, success in results.items():
        status = "SUCCESS" if success else "FAILED"
        print(f"  {pipeline_name.replace('_', ' ').title()}: {status}")
    
    # Edge case summary
    summary = flagger.get_summary()
    if summary:
        print("\nEdge Cases Flagged:")
        for case_type, count in summary.items():
            print(f"  {case_type}: {count}")
    
    # Export all flagged cases
    flagged_file = flagger.export_flagged_cases("unified_flagged_cases")
    if flagged_file:
        print(f"\nAll flagged cases exported to: {flagged_file}")
    
    # Exit code
    all_success = all(results.values())
    sys.exit(0 if all_success else 1)


if __name__ == "__main__":
    main()
