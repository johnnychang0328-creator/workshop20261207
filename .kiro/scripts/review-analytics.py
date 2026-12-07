#!/usr/bin/env python3
"""
Review Analytics Script

Analyzes review.md files across all specs to identify patterns, high-risk areas,
and suggest preventive measures through steering doc and skill updates.

Usage:
    python3 .kiro/scripts/review-analytics.py
    python3 .kiro/scripts/review-analytics.py --output docs/review-patterns.md
    python3 .kiro/scripts/review-analytics.py --update
    python3 .kiro/scripts/review-analytics.py --since 2026-07-01 --until 2026-08-01
"""

import re
import sys
import json
import argparse
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional
from datetime import datetime


# ============================================================================
# Data Classes
# ============================================================================

@dataclass
class ReviewIssue:
    """Represents a single issue from a review cycle"""
    severity: str  # Critical, Warning, Suggestion
    title: str
    location: str
    description: str
    cycle_number: int


@dataclass
class ReviewCycle:
    """Represents a single review cycle"""
    spec_slug: str
    cycle_number: int
    date: str
    critical_count: int
    warning_count: int
    suggestion_count: int
    verdict: str  # PASS or FAIL
    issues: List[ReviewIssue]


@dataclass
class WarningPattern:
    """Aggregated pattern for a specific warning type"""
    pattern: str
    occurrences: int
    specs_affected: List[str]
    avg_cycles_to_fix: float
    affected_files: List[str]


@dataclass
class AnalysisReport:
    """Complete analysis report"""
    scan_date: str
    specs_analyzed: int
    total_cycles: int
    avg_cycles_per_spec: float
    top_warnings: List[WarningPattern]
    high_risk_categories: Dict[str, Dict]
    false_positives: List[Dict]
    cycle_distribution: Dict[str, int]
    predictive_indicators: List[Dict]


# ============================================================================
# Argument Parsing
# ============================================================================

def parse_arguments():
    """Parse command-line arguments"""
    parser = argparse.ArgumentParser(
        description='Analyze review.md files to identify patterns and suggest improvements'
    )
    
    parser.add_argument(
        '--output',
        type=str,
        help='Write report to file instead of stdout'
    )
    
    parser.add_argument(
        '--update',
        action='store_true',
        help='Shorthand for --output docs/review-patterns.md'
    )
    
    parser.add_argument(
        '--since',
        type=str,
        help='Only analyze specs after this date (YYYY-MM-DD)'
    )
    
    parser.add_argument(
        '--until',
        type=str,
        help='Only analyze specs before this date (YYYY-MM-DD)'
    )
    
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Include full issue descriptions in examples'
    )
    
    parser.add_argument(
        '--format',
        type=str,
        choices=['json', 'md'],
        default='md',
        help='Output format (default: md)'
    )
    
    parser.add_argument(
        '--min-specs',
        type=int,
        default=3,
        help='Override minimum spec requirement (default: 3)'
    )
    
    args = parser.parse_args()
    
    # Handle --update flag
    if args.update:
        args.output = 'docs/review-patterns.md'
    
    return args


# ============================================================================
# File Discovery
# ============================================================================

def find_review_files(since_date: Optional[str] = None, 
                      until_date: Optional[str] = None) -> List[Path]:
    """
    Find all review.md files in .kiro/specs/
    
    Args:
        since_date: Only include specs after this date (YYYY-MM-DD)
        until_date: Only include specs before this date (YYYY-MM-DD)
    
    Returns:
        List of Path objects to review.md files
    """
    specs_dir = Path('.kiro/specs')
    
    if not specs_dir.exists():
        return []
    
    review_files = []
    
    for spec_dir in specs_dir.iterdir():
        if not spec_dir.is_dir():
            continue
        
        # Extract date from spec slug (YYYY-MM-DD-*)
        match = re.match(r'^(\d{4}-\d{2}-\d{2})-', spec_dir.name)
        if not match:
            continue
        
        spec_date = match.group(1)
        
        # Filter by date range
        if since_date and spec_date < since_date:
            continue
        if until_date and spec_date > until_date:
            continue
        
        # Check if review.md exists
        review_file = spec_dir / 'review.md'
        if review_file.exists():
            review_files.append(review_file)
    
    return sorted(review_files)




# ============================================================================
# Review.md Parsing
# ============================================================================

def parse_review_cycles(content: str, spec_slug: str) -> List[ReviewCycle]:
    """
    Parse review.md content into ReviewCycle objects
    
    Args:
        content: Full review.md file content
        spec_slug: Spec directory name (e.g., '2026-08-12-auth-api')
    
    Returns:
        List of ReviewCycle objects
    """
    cycles = []
    
    # Split into cycle blocks
    cycle_pattern = r'^##\s+Cycle\s+(\d+)\s+—\s+(.+)$'
    current_cycle = None
    current_lines = []
    
    for line in content.split('\n'):
        match = re.match(cycle_pattern, line)
        if match:
            # Save previous cycle
            if current_cycle:
                cycle_content = '\n'.join(current_lines)
                cycle_data = parse_cycle_content(cycle_content, current_cycle['number'])
                cycles.append(ReviewCycle(
                    spec_slug=spec_slug,
                    cycle_number=current_cycle['number'],
                    date=current_cycle['date'],
                    **cycle_data
                ))
            
            # Start new cycle
            current_cycle = {
                'number': int(match.group(1)),
                'date': match.group(2).strip()
            }
            current_lines = []
        elif current_cycle:
            current_lines.append(line)
    
    # Save last cycle
    if current_cycle:
        cycle_content = '\n'.join(current_lines)
        cycle_data = parse_cycle_content(cycle_content, current_cycle['number'])
        cycles.append(ReviewCycle(
            spec_slug=spec_slug,
            cycle_number=current_cycle['number'],
            date=current_cycle['date'],
            **cycle_data
        ))
    
    return cycles


def parse_cycle_content(content: str, cycle_number: int) -> Dict:
    """
    Parse a single cycle's content
    
    Returns:
        Dict with critical_count, warning_count, suggestion_count, verdict, issues
    """
    sections = extract_severity_sections(content, cycle_number)
    verdict = extract_verdict(content)
    
    return {
        'critical_count': len(sections['Critical']),
        'warning_count': len(sections['Warning']),
        'suggestion_count': len(sections['Suggestion']),
        'verdict': verdict,
        'issues': sections['Critical'] + sections['Warning'] + sections['Suggestion']
    }


def extract_severity_sections(content: str, cycle_number: int) -> Dict[str, List[ReviewIssue]]:
    """Extract Critical/Warning/Suggestion items from cycle content"""
    sections = {'Critical': [], 'Warning': [], 'Suggestion': []}
    
    section_pattern = r'^##\s+(Critical|Warning|Suggestion)\s*$'
    item_pattern = r'^###\s+\d+\.\s+(.+)$'
    field_pattern = r'^\*\*(.+?)\*\*:\s+(.+)$'
    
    current_section = None
    current_item = None
    
    for line in content.split('\n'):
        # Check section header
        section_match = re.match(section_pattern, line)
        if section_match:
            current_section = section_match.group(1)
            current_item = None
            continue
        
        # Skip "None." markers
        if current_section and line.strip() == 'None.':
            continue
        
        # Check item header
        item_match = re.match(item_pattern, line)
        if item_match and current_section:
            # Save previous item
            if current_item:
                sections[current_section].append(ReviewIssue(
                    severity=current_section,
                    title=current_item['title'],
                    location=current_item.get('location', ''),
                    description=current_item.get('description', ''),
                    cycle_number=cycle_number
                ))
            
            # Start new item
            current_item = {
                'title': item_match.group(1).strip(),
                'location': '',
                'description': ''
            }
            continue
        
        # Extract fields
        field_match = re.match(field_pattern, line)
        if field_match and current_item:
            field_name = field_match.group(1).strip()
            field_value = field_match.group(2).strip()
            
            if field_name == 'Location':
                current_item['location'] = field_value
            elif field_name in ('Issue', 'Observation'):
                current_item['description'] = field_value
            continue
        
        # Accumulate description text
        if current_item and line.strip() and not line.startswith('#') and not line.startswith('---'):
            if current_item['description']:
                current_item['description'] += ' ' + line.strip()
            else:
                current_item['description'] = line.strip()
    
    # Save last item
    if current_item and current_section:
        sections[current_section].append(ReviewIssue(
            severity=current_section,
            title=current_item['title'],
            location=current_item.get('location', ''),
            description=current_item.get('description', ''),
            cycle_number=cycle_number
        ))
    
    return sections


def extract_verdict(content: str) -> str:
    """Extract verdict from cycle content"""
    verdict_pattern = r'^##\s+Verdict:\s+(PASS|FAIL)\s*$'
    
    for line in content.split('\n'):
        match = re.match(verdict_pattern, line)
        if match:
            return match.group(1)
    
    return 'UNKNOWN'




# ============================================================================
# Pattern Analysis
# ============================================================================

def analyze_warning_patterns(all_cycles: List[ReviewCycle]) -> List[WarningPattern]:
    """
    Identify most common warning patterns across all cycles
    
    Returns:
        List of WarningPattern objects, sorted by occurrence count
    """
    from collections import defaultdict
    
    # Group warnings by simplified pattern
    pattern_data = defaultdict(lambda: {
        'occurrences': 0,
        'specs': set(),
        'files': [],
        'cycles_to_fix': []
    })
    
    for cycle in all_cycles:
        for issue in cycle.issues:
            if issue.severity != 'Warning':
                continue
            
            # Simplify title (remove specific file names)
            pattern = simplify_warning_title(issue.title)
            
            pattern_data[pattern]['occurrences'] += 1
            pattern_data[pattern]['specs'].add(cycle.spec_slug)
            
            if issue.location:
                # Extract file path from location (file:line format)
                file_path = issue.location.split(':')[0]
                pattern_data[pattern]['files'].append(file_path)
    
    # Convert to WarningPattern objects
    patterns = []
    for pattern, data in pattern_data.items():
        patterns.append(WarningPattern(
            pattern=pattern,
            occurrences=data['occurrences'],
            specs_affected=sorted(data['specs']),
            avg_cycles_to_fix=1.0,  # Simplified - would need fix tracking
            affected_files=list(set(data['files']))
        ))
    
    # Sort by occurrence count
    patterns.sort(key=lambda p: p.occurrences, reverse=True)
    
    return patterns[:5]  # Top 5


def simplify_warning_title(title: str) -> str:
    """
    Simplify warning title by removing specific file names
    
    Examples:
        'Missing jq fallback in scan-dependencies.sh hook' -> 'Missing jq fallback'
        'Incomplete script in deploy.sh' -> 'Incomplete script'
    """
    # Remove "in <file>" patterns
    title = re.sub(r'\s+in\s+[\w\-./]+\.(sh|ps1|py|md|ts|js)', '', title)
    
    # Remove file path references
    title = re.sub(r'\s+\([\w\-./]+\)', '', title)
    
    return title.strip()


def calculate_cycle_distribution(all_cycles: List[ReviewCycle]) -> Dict[str, int]:
    """
    Calculate distribution of review cycles per spec
    
    Returns:
        Dict like {'single_cycle': 3, 'two_cycle': 7, 'three_plus': 2}
    """
    from collections import defaultdict
    
    # Group cycles by spec
    spec_cycles = defaultdict(list)
    for cycle in all_cycles:
        spec_cycles[cycle.spec_slug].append(cycle)
    
    # Count specs by cycle count
    distribution = {
        'single_cycle': 0,
        'two_cycle': 0,
        'three_plus': 0
    }
    
    for spec, cycles in spec_cycles.items():
        cycle_count = len(cycles)
        
        if cycle_count == 1:
            distribution['single_cycle'] += 1
        elif cycle_count == 2:
            distribution['two_cycle'] += 1
        else:
            distribution['three_plus'] += 1
    
    return distribution


def calculate_predictive_indicators(all_cycles: List[ReviewCycle]) -> List[Dict]:
    """
    Calculate predictive indicators for multi-cycle specs
    
    This is a simplified implementation - would need task metadata for full accuracy
    """
    from collections import defaultdict
    
    # Group cycles by spec
    spec_cycles = defaultdict(list)
    for cycle in all_cycles:
        spec_cycles[cycle.spec_slug].append(cycle)
    
    # Calculate overall multi-cycle rate
    total_specs = len(spec_cycles)
    multi_cycle_specs = sum(1 for cycles in spec_cycles.values() if len(cycles) > 1)
    
    return [
        {
            'indicator': 'All specs',
            'sample_size': total_specs,
            'multi_cycle_rate': f"{(multi_cycle_specs / total_specs * 100):.0f}%" if total_specs > 0 else "0%",
            'avg_cycles': sum(len(c) for c in spec_cycles.values()) / total_specs if total_specs > 0 else 0
        }
    ]




# ============================================================================
# Report Generation
# ============================================================================

def generate_markdown_report(report: AnalysisReport, verbose: bool = False) -> str:
    """Generate Markdown report from analysis data"""
    
    md = f"# Review Patterns Analysis\n\n"
    md += f"**Last Updated**: {report.scan_date}\n"
    md += f"**Specs Analyzed**: {report.specs_analyzed}\n"
    md += f"**Total Review Cycles**: {report.total_cycles}\n"
    md += f"**Average Cycles per Spec**: {report.avg_cycles_per_spec:.1f}\n\n"
    md += "---\n\n"
    
    # Section 1: Top Warnings
    md += "## Top 5 Most Common Warnings\n\n"
    if report.top_warnings:
        for i, pattern in enumerate(report.top_warnings, 1):
            md += f"{i}. **{pattern.pattern}** ({pattern.occurrences} occurrences across {len(pattern.specs_affected)} specs)\n"
            if pattern.affected_files:
                file_summary = ', '.join(pattern.affected_files[:3])
                if len(pattern.affected_files) > 3:
                    file_summary += f", ... ({len(pattern.affected_files)} total)"
                md += f"   - Affected files: {file_summary}\n"
            md += f"   - Avg cycles to fix: {pattern.avg_cycles_to_fix:.1f}\n"
            md += f"   - Recommendation: Review and update relevant steering docs\n\n"
    else:
        md += "No warning patterns found.\n\n"
    
    md += "---\n\n"
    
    # Section 2: Cycle Distribution
    md += "## Review Cycle Efficiency\n\n"
    md += "### Cycle Distribution\n"
    
    total = sum(report.cycle_distribution.values())
    if total > 0:
        single = report.cycle_distribution.get('single_cycle', 0)
        two = report.cycle_distribution.get('two_cycle', 0)
        three_plus = report.cycle_distribution.get('three_plus', 0)
        
        md += f"- **Single-cycle specs** (PASS on Cycle 1): {single/total*100:.0f}% ({single}/{total})\n"
        md += f"- **Two-cycle specs** (FAIL → fix → PASS): {two/total*100:.0f}% ({two}/{total})\n"
        md += f"- **Three+ cycle specs**: {three_plus/total*100:.0f}% ({three_plus}/{total})\n\n"
    else:
        md += "No cycle distribution data available.\n\n"
    
    # Section 3: Predictive Indicators
    md += "### Predictive Indicators\n\n"
    if report.predictive_indicators:
        md += "| Indicator | Sample Size | Multi-Cycle Rate | Avg Cycles |\n"
        md += "|-----------|-------------|------------------|------------|\n"
        for indicator in report.predictive_indicators:
            md += f"| {indicator['indicator']} | {indicator['sample_size']} | {indicator['multi_cycle_rate']} | {indicator['avg_cycles']:.1f} |\n"
        md += "\n"
    
    md += "---\n\n"
    
    # Section 4: Suggestions
    md += "## Steering Doc Suggestions\n\n"
    md += "Based on review patterns, consider updating:\n\n"
    
    if report.top_warnings:
        for i, pattern in enumerate(report.top_warnings[:3], 1):  # Top 3 for suggestions
            md += f"### {i}. Review pattern: \"{pattern.pattern}\"\n"
            md += f"**Frequency**: {pattern.occurrences} occurrences across {len(pattern.specs_affected)} specs\n\n"
            md += f"**Suggested Action**: Update relevant steering docs to prevent this pattern\n\n"
            md += "---\n\n"
    else:
        md += "No actionable suggestions at this time.\n\n"
    
    # Section 5: Skill Creation Suggestions
    md += "## Skill Creation Suggestions\n\n"
    md += "Based on review patterns, consider creating or updating skills:\n\n"
    
    if report.top_warnings:
        suggested_count = 0
        for pattern in report.top_warnings:
            if pattern.occurrences >= 3:  # Threshold for skill creation
                suggested_count += 1
                md += f"### Skill for: \"{pattern.pattern}\"\n"
                md += f"**Justification**: {pattern.occurrences} occurrences indicate a preventable pattern\n"
                md += f"**Priority**: {'HIGH' if pattern.occurrences >= 5 else 'MEDIUM'}\n\n"
        
        if suggested_count == 0:
            md += "No skill creation suggestions meet the threshold (≥3 occurrences).\n\n"
    else:
        md += "No skill creation suggestions at this time.\n\n"
    
    md += "---\n\n"
    md += f"*Analysis generated: {report.scan_date}*\n"
    
    return md


def generate_json_report(report: AnalysisReport) -> str:
    """Generate JSON report from analysis data"""
    report_dict = asdict(report)
    return json.dumps(report_dict, indent=2, ensure_ascii=False)




# ============================================================================
# Main Execution
# ============================================================================

def main():
    """Main entry point"""
    args = parse_arguments()
    
    # Find review files
    review_files = find_review_files(args.since, args.until)
    
    if not review_files:
        print("[ERROR] No review.md files found in .kiro/specs/", file=sys.stderr)
        sys.exit(1)
    
    # Parse all review cycles
    all_cycles = []
    
    for review_file in review_files:
        try:
            with open(review_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            spec_slug = review_file.parent.name
            cycles = parse_review_cycles(content, spec_slug)
            all_cycles.extend(cycles)
            
        except Exception as e:
            print(f"[WARNING] Error parsing {review_file}: {e}", file=sys.stderr)
            continue
    
    # Check minimum data requirement
    specs_with_reviews = len(set(cycle.spec_slug for cycle in all_cycles))
    
    if specs_with_reviews < args.min_specs:
        print(f"[ERROR] Insufficient data for pattern analysis", file=sys.stderr)
        print(f"   Specs with reviews: {specs_with_reviews}", file=sys.stderr)
        print(f"   Minimum required: {args.min_specs}", file=sys.stderr)
        print(f"\n   Run analysis again after completing more specs.", file=sys.stderr)
        sys.exit(1)
    
    # Analyze patterns
    top_warnings = analyze_warning_patterns(all_cycles)
    cycle_distribution = calculate_cycle_distribution(all_cycles)
    predictive_indicators = calculate_predictive_indicators(all_cycles)
    
    # Calculate statistics
    total_cycles = len(all_cycles)
    avg_cycles_per_spec = total_cycles / specs_with_reviews if specs_with_reviews > 0 else 0
    
    # Build report
    report = AnalysisReport(
        scan_date=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        specs_analyzed=specs_with_reviews,
        total_cycles=total_cycles,
        avg_cycles_per_spec=avg_cycles_per_spec,
        top_warnings=top_warnings,
        high_risk_categories={},  # Placeholder - would need task metadata
        false_positives=[],  # Placeholder - would need false positive tracking
        cycle_distribution=cycle_distribution,
        predictive_indicators=predictive_indicators
    )
    
    # Generate output
    if args.format == 'json':
        output_content = generate_json_report(report)
    else:
        output_content = generate_markdown_report(report, args.verbose)
    
    # Write to file or stdout
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(output_content)
        
        print(f"[OK] Report written to {output_path}")
    else:
        # Use UTF-8 encoding for stdout to avoid Windows cp950 issues
        sys.stdout.reconfigure(encoding='utf-8')
        print(output_content)
    
    sys.exit(0)


if __name__ == '__main__':
    main()
