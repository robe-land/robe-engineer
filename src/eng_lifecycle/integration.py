from __future__ import annotations

import argparse
import json
import re
import subprocess
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, sleep
from typing import Iterator
from urllib.parse import quote, urlsplit

from .approval import read_json
from .cli import (
    branch_name,
    json_text,
    read_criteria,
    readiness_reuse_context,
    storage,
    validate_approval_record,
    validate_architecture_review,
    validate_evidence,
)
from .config import LifecycleConfig, LifecycleError, load_config
from .evidence import feature_storage_dir, run_command, sha256_bytes, write_json
from .gitops import (
    current_branch,
    ensure_clean,
    ensure_no_git_operation,
    head_commit,
    repository_root,
    run_git as shared_run_git,
)

PR_FIELDS = (
    "number,state,baseRefName,baseRefOid,headRefName,headRefOid,"
    "isCrossRepository,isDraft,mergeable,mergeStateStatus,mergeCommit,"
    "reviewDecision,statusCheckRollup,url,author"
)


def run_git(
    root: Path, args: list[str], *, check: bool = True, capture_output: bool = True
) -> subprocess.CompletedProcess[str]:
    return shared_run_git(
        root, args, check=check, capture_output=capture_output, non_interactive=True
    )


def gh(root: Path, args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["gh", *args], cwd=root, capture_output=True, text=True, check=False,
            stdin=subprocess.DEVNULL, timeout=60,
        )
    except subprocess.TimeoutExpired as error:
        raise LifecycleError(f"GitHub command timed out: {' '.join(args[:2])}") from error
    if result.returncode:
        raise LifecycleError(
            f"GitHub command failed: {(result.stderr or result.stdout).strip()}"
        )
    return result.stdout


def gh_json(root: Path, args: list[str]) -> object:
    try:
        result = json.loads(gh(root, args))
    except json.JSONDecodeError as error:
        raise LifecycleError("GitHub returned invalid JSON") from error
    if isinstance(result, dict) and "errors" in result:
        errors = result["errors"]
        if not isinstance(errors, list) or errors:
            raise LifecycleError("GitHub returned errors; state cannot be verified")
    return result


PROJECT_RECONCILIATION_QUERY = """
query($owner: String!, $number: Int!, $cursor: String) {
  organization(login: $owner) {
    projectV2(number: $number) {
      id
      title
      url
      updatedAt
      items(first: 100, after: $cursor) {
        nodes {
          id
          isArchived
          fieldValues(first: 100) {
            nodes {
              __typename
              ... on ProjectV2ItemFieldSingleSelectValue {
                name
                field {
                  ... on ProjectV2SingleSelectField {
                    name
                  }
                }
              }
            }
            pageInfo {
              hasNextPage
              endCursor
            }
          }
          content {
            __typename
            ... on Issue {
              id
              number
              title
              state
              updatedAt
              url
              repository {
                nameWithOwner
              }
            }
            ... on PullRequest {
              id
              number
              title
              state
              updatedAt
              url
              repository {
                nameWithOwner
              }
            }
          }
        }
        pageInfo {
          hasNextPage
          endCursor
        }
      }
    }
  }
}
"""


def project_reconciliation(
    root: Path, owner: str, number: int
) -> dict[str, object]:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner):
        raise LifecycleError("Project owner is malformed")
    if number < 1:
        raise LifecycleError("Project number must be positive")

    host, _, _ = origin_repository(root)
    cursor: str | None = None
    seen_cursors: set[str] = set()
    seen_item_ids: set[str] = set()
    project_record: dict[str, str] | None = None
    items: list[dict[str, object]] = []

    while True:
        args = [
            "api",
            "graphql",
            "--hostname",
            host,
            "-f",
            f"query={PROJECT_RECONCILIATION_QUERY}",
            "-f",
            f"owner={owner}",
            "-F",
            f"number={number}",
        ]
        if cursor is not None:
            args.extend(["-f", f"cursor={cursor}"])
        response = gh_json(root, args)
        if not isinstance(response, dict):
            raise LifecycleError("GitHub returned an invalid Project response")
        data = response.get("data")
        organization = data.get("organization") if isinstance(data, dict) else None
        project = (
            organization.get("projectV2")
            if isinstance(organization, dict)
            else None
        )
        if not isinstance(project, dict):
            raise LifecycleError(
                "Project is unavailable or inaccessible; state cannot be verified"
            )

        identity = {
            key: project.get(key)
            for key in ("id", "title", "url", "updatedAt")
        }
        if not all(isinstance(value, str) and value for value in identity.values()):
            raise LifecycleError("GitHub returned incomplete Project metadata")
        if project_record is None:
            project_record = {key: str(value) for key, value in identity.items()}
        elif identity["id"] != project_record["id"]:
            raise LifecycleError("Project identity changed during pagination")

        connection = project.get("items")
        if not isinstance(connection, dict):
            raise LifecycleError("GitHub returned an invalid Project item connection")
        nodes = connection.get("nodes")
        page_info = connection.get("pageInfo")
        if (
            not isinstance(nodes, list)
            or not isinstance(page_info, dict)
            or type(page_info.get("hasNextPage")) is not bool
        ):
            raise LifecycleError("GitHub returned incomplete Project pagination data")

        for node in nodes:
            if not isinstance(node, dict):
                raise LifecycleError("GitHub returned an invalid Project item")
            item_id = node.get("id")
            archived = node.get("isArchived")
            if (
                not isinstance(item_id, str)
                or not item_id
                or item_id in seen_item_ids
                or type(archived) is not bool
            ):
                raise LifecycleError("GitHub returned ambiguous Project item data")
            seen_item_ids.add(item_id)

            field_values = node.get("fieldValues")
            if not isinstance(field_values, dict):
                raise LifecycleError("GitHub returned invalid Project field values")
            field_nodes = field_values.get("nodes")
            field_page = field_values.get("pageInfo")
            if (
                not isinstance(field_nodes, list)
                or not isinstance(field_page, dict)
                or type(field_page.get("hasNextPage")) is not bool
            ):
                raise LifecycleError("GitHub returned incomplete Project field values")
            if field_page["hasNextPage"]:
                raise LifecycleError(
                    "Project item has more than 100 field values; "
                    "complete reconciliation is unavailable"
                )

            fields: dict[str, str] = {}
            for field_value in field_nodes:
                if not isinstance(field_value, dict):
                    raise LifecycleError("GitHub returned an invalid Project field")
                if field_value.get("__typename") != "ProjectV2ItemFieldSingleSelectValue":
                    continue
                field = field_value.get("field")
                field_name = field.get("name") if isinstance(field, dict) else None
                value = field_value.get("name")
                if (
                    not isinstance(field_name, str)
                    or not field_name
                    or not isinstance(value, str)
                    or not value
                    or field_name in fields
                ):
                    raise LifecycleError("GitHub returned ambiguous Project field data")
                fields[field_name] = value

            content = node.get("content")
            content_record: dict[str, object] | None = None
            if content is not None:
                if not isinstance(content, dict):
                    raise LifecycleError("GitHub returned invalid Project item content")
                content_type = content.get("__typename")
                if not isinstance(content_type, str):
                    raise LifecycleError("GitHub omitted Project item content type")
                content_record = {"type": content_type}
                if content_type in ("Issue", "PullRequest"):
                    repository = content.get("repository")
                    content_fields = {
                        "id": content.get("id"),
                        "number": content.get("number"),
                        "title": content.get("title"),
                        "state": content.get("state"),
                        "updated_at": content.get("updatedAt"),
                        "url": content.get("url"),
                        "repository": (
                            repository.get("nameWithOwner")
                            if isinstance(repository, dict)
                            else None
                        ),
                    }
                    if (
                        type(content_fields["number"]) is not int
                        or content_fields["number"] < 1
                        or not all(
                            isinstance(value, str) and value
                            for key, value in content_fields.items()
                            if key != "number"
                        )
                    ):
                        raise LifecycleError(
                            "GitHub returned incomplete linked issue or pull request data"
                        )
                    content_record.update(content_fields)

            items.append(
                {
                    "id": item_id,
                    "archived": archived,
                    "fields": fields,
                    "content": content_record,
                }
            )

        if not page_info["hasNextPage"]:
            break
        next_cursor = page_info.get("endCursor")
        if (
            not isinstance(next_cursor, str)
            or not next_cursor
            or next_cursor in seen_cursors
        ):
            raise LifecycleError("GitHub returned invalid Project pagination cursor")
        seen_cursors.add(next_cursor)
        cursor = next_cursor

    if project_record is None:
        raise LifecycleError("GitHub returned no Project metadata")

    items.sort(
        key=lambda item: (
            str(item["content"].get("repository", ""))
            if isinstance(item["content"], dict)
            else "",
            int(item["content"].get("number", 0))
            if isinstance(item["content"], dict)
            and type(item["content"].get("number")) is int
            else 0,
            str(item["id"]),
        )
    )
    issue_items: dict[str, list[dict[str, object]]] = {}
    discrepancies: list[dict[str, object]] = []
    for item in items:
        if item["archived"]:
            continue
        content = item["content"]
        if content is None:
            discrepancies.append(
                {"code": "unlinked_item_review", "item_id": item["id"]}
            )
            continue
        if content.get("type") != "Issue":
            continue
        issue_key = f"{content['repository']}#{content['number']}"
        issue_items.setdefault(issue_key, []).append(item)
        status = item["fields"].get("Status")
        if status is None:
            discrepancies.append(
                {
                    "code": "issue_missing_status_review",
                    "issue": issue_key,
                    "item_id": item["id"],
                }
            )
        elif content["state"] == "CLOSED" and status != "Done":
            discrepancies.append(
                {
                    "code": "closed_issue_status_review",
                    "issue": issue_key,
                    "item_id": item["id"],
                    "status": status,
                }
            )
        elif content["state"] == "OPEN" and status == "Done":
            discrepancies.append(
                {
                    "code": "open_issue_marked_done_review",
                    "issue": issue_key,
                    "item_id": item["id"],
                }
            )
    for issue_key, matching_items in issue_items.items():
        if len(matching_items) > 1:
            discrepancies.append(
                {
                    "code": "duplicate_issue_card_review",
                    "issue": issue_key,
                    "item_ids": sorted(str(item["id"]) for item in matching_items),
                }
            )
    discrepancies.sort(
        key=lambda finding: (
            str(finding["code"]),
            str(finding.get("issue", "")),
            str(finding.get("item_id", "")),
        )
    )

    return {
        "schema": 1,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "complete": True,
        "project": {
            "owner": owner,
            "number": number,
            **project_record,
        },
        "coverage": {
            "project_items": "complete",
            "linked_issue_metadata": "complete",
            "missing_issue_cards": "not_assessed_without_issue_eligibility_scope",
            "issue_history_and_dependencies": "not_collected",
        },
        "summary": {
            "items": len(items),
            "active_items": sum(not bool(item["archived"]) for item in items),
            "linked_issues": sum(
                isinstance(item["content"], dict)
                and item["content"].get("type") == "Issue"
                for item in items
            ),
            "discrepancy_candidates": len(discrepancies),
        },
        "items": items,
        "discrepancies": discrepancies,
    }


def origin_repository(root: Path) -> tuple[str, str, str]:
    url = run_git(root, ["remote", "get-url", "origin"]).stdout.strip()
    if url.startswith("git@"):
        match = re.fullmatch(r"git@([^:]+):([^/]+)/([^/]+?)(?:\.git)?", url)
        if not match:
            raise LifecycleError("Unsupported origin URL")
        host, owner, name = match.groups()
    else:
        try:
            parsed = urlsplit(url)
        except ValueError as error:
            raise LifecycleError("Invalid origin URL") from error
        if parsed.scheme not in ("https", "ssh") or not parsed.hostname:
            raise LifecycleError("Origin must be a GitHub HTTPS or SSH URL")
        host = parsed.hostname
        parts = parsed.path.strip("/").removesuffix(".git").split("/")
        if len(parts) != 2:
            raise LifecycleError("Origin must identify one GitHub repository")
        owner, name = parts
    if not all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) for part in (host, owner, name)):
        raise LifecycleError("Invalid origin repository identity")
    return host, owner, name


def policy(config: LifecycleConfig) -> tuple[list[str], bool]:
    required = config.raw.get("required_ci")
    review = config.raw.get("required_review")
    if (
        not isinstance(required, list)
        or not required
        or not all(isinstance(item, str) and item.strip() == item and item for item in required)
        or len(set(required)) != len(required)
    ):
        raise LifecycleError("Integration requires nonempty, unique required_ci names")
    if type(review) is not bool:
        raise LifecycleError("Integration requires an explicit boolean required_review policy")
    if config.merge_strategy != "merge":
        raise LifecycleError("Automatic integration currently supports merge commits only")
    return required, review


def _confirm_private_repository(
    root: Path,
    host: str,
    owner: str,
    name: str,
) -> None:
    metadata = gh_json(
        root, ["api", "--hostname", host, f"repos/{owner}/{name}"]
    )
    if not isinstance(metadata, dict) or metadata.get("private") is not True:
        raise LifecycleError(
            "The GitHub Free protection exception requires a confirmed private repository"
        )


def _branch_protection_exception(
    root: Path,
    host: str,
    owner: str,
    name: str,
    config: LifecycleConfig,
    branch: str,
    error: LifecycleError,
) -> dict[str, object] | None:
    if (
        config.branch_protection_exception != "github-free-private"
        or "Upgrade to GitHub Pro or make this repository public" not in str(error)
    ):
        return None
    _confirm_private_repository(root, host, owner, name)
    return {
        "branch": branch,
        "status": "exception",
        "reason": "GitHub Free does not support branch protection for private repositories",
    }


def _check_names(value: object, field: str) -> set[str]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item for item in value
    ):
        raise LifecycleError(f"Invalid branch protection {field}")
    return set(value)


def _ruleset_ids(
    rules: list[object], root: Path, host: str, owner: str, name: str
) -> list[int]:
    identifiers: set[int] = set()
    for rule in rules:
        if not isinstance(rule, dict):
            raise LifecycleError("Invalid active branch rule")
        identifier = rule.get("ruleset_id")
        if type(identifier) is not int or identifier < 1:
            raise LifecycleError("Invalid branch ruleset identifier")
        if rule.get("ruleset_source_type") != "Repository":
            raise LifecycleError(
                "Branch policy must be enforced by repository-level rulesets"
            )
        identifiers.add(identifier)
    for identifier in sorted(identifiers):
        ruleset = gh_json(
            root,
            [
                "api", "--hostname", host,
                f"repos/{owner}/{name}/rulesets/{identifier}",
            ],
        )
        if not isinstance(ruleset, dict) or ruleset.get("enforcement") != "active":
            raise LifecycleError("An applicable repository ruleset is not active")
        bypass_actors = ruleset.get("bypass_actors")
        if not isinstance(bypass_actors, list):
            raise LifecycleError("Applicable ruleset bypass actors cannot be verified")
        if bypass_actors:
            raise LifecycleError("Applicable ruleset has bypass actors")
    return sorted(identifiers)


def _existing_integration_branches(
    root: Path, host: str, owner: str, name: str
) -> set[str]:
    pages = gh_json(
        root,
        [
            "api", "--hostname", host, "--paginate", "--slurp",
            f"repos/{owner}/{name}/branches?per_page=100",
        ],
    )
    if not isinstance(pages, list) or any(not isinstance(page, list) for page in pages):
        raise LifecycleError("Invalid repository branches response")
    names: set[str] = set()
    for page in pages:
        for branch in page:
            if not isinstance(branch, dict) or not isinstance(branch.get("name"), str):
                raise LifecycleError("Invalid repository branch entry")
            if branch["name"] in ("main", "master", "develop"):
                names.add(branch["name"])
    return names


def verify_branch_protection(
    root: Path,
    identity: tuple[str, str, str],
    config: LifecycleConfig,
) -> dict[str, object]:
    host, owner, name = identity
    section = config.raw.get("branch_protection")
    if not isinstance(section, dict) or (
        "branches" not in section
        and config.branch_protection_exception != "github-free-private"
    ):
        raise LifecycleError(
            "branch_protection.branches must explicitly list all existing "
            "main, master, and develop branches"
        )
    existing_branches = _existing_integration_branches(root, host, owner, name)
    exception_only = not isinstance(section.get("branches"), dict)
    if not existing_branches:
        if not exception_only:
            raise LifecycleError("Repository has no main, master, or develop branch")
        _confirm_private_repository(root, host, owner, name)
        return {
            "repository": f"{owner}/{name}",
            "status": "exception",
            "compliant": False,
            "branches": [],
            "reason": (
                "No existing main, master, or develop branches are present; "
                "GitHub Free does not permit branch protection for private repositories"
            ),
        }
    configured_branches = set(config.protected_branches)
    if exception_only:
        branches_to_check = {branch: [] for branch in existing_branches}
    elif configured_branches != existing_branches:
        missing = sorted(existing_branches - configured_branches)
        stale = sorted(configured_branches - existing_branches)
        details = []
        if missing:
            details.append("missing: " + ", ".join(missing))
        if stale:
            details.append("not present in repository: " + ", ".join(stale))
        raise LifecycleError(
            "branch_protection.branches must exactly cover existing integration "
            "branches (" + "; ".join(details) + ")"
        )
    else:
        branches_to_check = config.protected_branches
    branch_reports: list[dict[str, object]] = []
    for branch, expected_checks in sorted(branches_to_check.items()):
        encoded_branch = quote(branch, safe="")
        try:
            try:
                protection = gh_json(
                    root,
                    [
                        "api", "--hostname", host,
                        f"repos/{owner}/{name}/branches/{encoded_branch}/protection",
                    ],
                )
            except LifecycleError as error:
                if "HTTP 404" in str(error):
                    protection = None
                else:
                    exception = _branch_protection_exception(
                        root, host, owner, name, config, branch, error
                    )
                    if exception is not None:
                        branch_reports.append(exception)
                        continue
                    raise
            active_rules = gh_json(
                root,
                [
                    "api", "--hostname", host,
                    f"repos/{owner}/{name}/rules/branches/{encoded_branch}",
                ],
            )
        except LifecycleError as error:
            exception = _branch_protection_exception(
                root, host, owner, name, config, branch, error
            )
            if exception is not None:
                branch_reports.append(exception)
                continue
            raise

        if not isinstance(active_rules, list):
            raise LifecycleError("Invalid active branch rules response")
        ruleset_ids = _ruleset_ids(active_rules, root, host, owner, name)
        required_checks: set[str] = set()
        pull_request_required = False
        conversation_resolution = False
        force_pushes_blocked = False
        deletion_blocked = False
        approvals_required: list[int] = []
        failures: list[str] = []

        for rule in active_rules:
            assert isinstance(rule, dict)
            rule_type = rule.get("type")
            parameters = rule.get("parameters", {})
            if not isinstance(parameters, dict):
                raise LifecycleError("Invalid active branch rule parameters")
            if rule_type == "pull_request":
                pull_request_required = True
                approvals = parameters.get("required_approving_review_count")
                if type(approvals) is not int or approvals < 0:
                    raise LifecycleError("Invalid required review count in branch ruleset")
                approvals_required.append(approvals)
                if (
                    parameters.get("require_code_owner_review") is True
                    or parameters.get("require_last_push_approval") is True
                    or parameters.get("require_extra_approval_for_unattributed_changes") is True
                ):
                    failures.append("independent approval requirement")
                reviewers = parameters.get("required_reviewers", [])
                if not isinstance(reviewers, list):
                    raise LifecycleError("Invalid required reviewers in branch ruleset")
                for item in reviewers:
                    if not isinstance(item, dict) or type(
                        item.get("minimum_approvals")
                    ) is not int:
                        raise LifecycleError("Invalid required reviewer in branch ruleset")
                    if item["minimum_approvals"] > 0:
                        failures.append("independent approval requirement")
                conversation_resolution |= (
                    parameters.get("required_review_thread_resolution") is True
                )
            elif rule_type == "required_status_checks":
                checks = parameters.get("required_status_checks")
                if not isinstance(checks, list):
                    raise LifecycleError("Invalid required status checks in branch ruleset")
                for check in checks:
                    if not isinstance(check, dict) or not isinstance(
                        check.get("context"), str
                    ):
                        raise LifecycleError("Invalid required status check in branch ruleset")
                    required_checks.add(check["context"])
            elif rule_type == "non_fast_forward":
                force_pushes_blocked = True
            elif rule_type == "deletion":
                deletion_blocked = True

        if protection is not None:
            if not isinstance(protection, dict):
                raise LifecycleError("Invalid branch protection response")
            pull_reviews = protection.get("required_pull_request_reviews")
            if pull_reviews is not None:
                if not isinstance(pull_reviews, dict):
                    raise LifecycleError("Invalid required pull request reviews")
                pull_request_required = True
                approvals = pull_reviews.get("required_approving_review_count")
                if type(approvals) is not int or approvals < 0:
                    raise LifecycleError("Invalid required review count in branch protection")
                approvals_required.append(approvals)
                if (
                    pull_reviews.get("require_code_owner_reviews") is True
                    or pull_reviews.get("require_last_push_approval") is True
                ):
                    failures.append("independent approval requirement")
                allowances = pull_reviews.get("bypass_pull_request_allowances", {})
                if not isinstance(allowances, dict):
                    raise LifecycleError("Invalid branch protection bypass allowances")
                if any(
                    allowances.get(actor_type, [])
                    for actor_type in ("users", "teams", "apps")
                ):
                    failures.append("bypass actors")

            checks = protection.get("required_status_checks")
            if checks is not None:
                if not isinstance(checks, dict):
                    raise LifecycleError("Invalid required status checks in branch protection")
                required_checks |= _check_names(checks.get("contexts"), "contexts")
                configured_checks = checks.get("checks", [])
                if not isinstance(configured_checks, list):
                    raise LifecycleError("Invalid required status checks in branch protection")
                for check in configured_checks:
                    if not isinstance(check, dict) or not isinstance(
                        check.get("context"), str
                    ):
                        raise LifecycleError("Invalid required status check in branch protection")
                    required_checks.add(check["context"])

            conversation = protection.get("required_conversation_resolution")
            conversation_resolution |= (
                isinstance(conversation, dict) and conversation.get("enabled") is True
            )
            force = protection.get("allow_force_pushes")
            force_pushes_blocked |= (
                isinstance(force, dict) and force.get("enabled") is False
            )
            deletion = protection.get("allow_deletions")
            deletion_blocked |= (
                isinstance(deletion, dict) and deletion.get("enabled") is False
            )
            administrators = protection.get("enforce_admins")
            if not isinstance(administrators, dict) or administrators.get("enabled") is not True:
                failures.append("administrator bypass")

        if not pull_request_required:
            failures.append("pull requests are not required")
        if any(approvals > 0 for approvals in approvals_required):
            failures.append("independent reviewer approvals are required")
        if not conversation_resolution:
            failures.append("conversation resolution is not required")
        if not set(expected_checks).issubset(required_checks):
            missing = sorted(set(expected_checks) - required_checks)
            failures.append("missing required CI checks: " + ", ".join(missing))
        if not force_pushes_blocked:
            failures.append("force pushes are not blocked")
        if not deletion_blocked:
            failures.append("branch deletion is not blocked")
        if failures:
            raise LifecycleError(
                f"Branch protection is noncompliant for {branch}: "
                + "; ".join(dict.fromkeys(failures))
            )
        branch_reports.append(
            {
                "branch": branch,
                "status": "compliant",
                "required_ci": sorted(expected_checks),
                "ruleset_ids": ruleset_ids,
            }
        )

    has_exception = any(report["status"] == "exception" for report in branch_reports)
    if exception_only and (
        not has_exception
        or any(report["status"] != "exception" for report in branch_reports)
    ):
        raise LifecycleError(
            "The GitHub Free/private exception requires a confirmed private "
            "repository with the plan-specific protection restriction"
        )
    return {
        "repository": f"{owner}/{name}",
        "status": "exception" if has_exception else "compliant",
        "compliant": not has_exception,
        "branches": branch_reports,
    }


def approved_candidate(
    root: Path, config: LifecycleConfig, branch: str, args: argparse.Namespace
) -> tuple[str, str, list[str]]:
    directory = storage(root, branch)
    record = read_json(directory / "approval.json")
    validate_approval_record(record)
    candidate = record["candidate_commit"]
    tree = record["candidate_tree"]
    if not isinstance(candidate, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", candidate):
        raise LifecycleError("Invalid approved candidate commit")
    if not isinstance(tree, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", tree):
        raise LifecycleError("Invalid approved candidate tree")
    criteria, criteria_hash = read_criteria(args)
    expected: dict[str, object] = {
        "repository": str(root),
        "branch": branch,
        "base": config.base,
        "candidate_commit": candidate,
        "candidate_tree": tree,
        "acceptance_criteria_sha256": criteria_hash,
        "acceptance_criteria": criteria,
        "quality_policy_sha256": sha256_bytes(config.policy_bytes()),
    }
    for key, value in expected.items():
        if record.get(key) != value:
            raise LifecycleError(f"Approval does not match current {key}")
    validate_evidence(config, directory, expected)
    validate_architecture_review(directory, expected)
    evidence_path = directory / "evidence.json"
    evidence = read_json(evidence_path)
    visual = evidence.get("visual_verification")
    expected_baseline_update = None
    if isinstance(visual, dict) and visual.get("status") == "baseline_update":
        baseline = visual.get("baseline")
        if not isinstance(baseline, dict):
            raise LifecycleError("Baseline update evidence is malformed")
        expected_baseline_update = {
            "candidate_commit": candidate,
            "version": baseline.get("version"),
            "manifest_sha256": baseline.get("manifest_sha256"),
            "evidence_sha256": sha256_bytes(evidence_path.read_bytes()),
        }
    if record.get("visual_baseline_update") != expected_baseline_update:
        raise LifecycleError(
            "Approval does not bind the visual baseline update evidence"
        )
    architecture_review_hash = sha256_bytes(
        (directory / "architecture-review.json").read_bytes()
    )
    if record.get("architectural_review_sha256") != architecture_review_hash:
        raise LifecycleError("Approval does not match current architectural review")
    actual_tree = run_git(root, ["rev-parse", "--verify", f"{candidate}^{{tree}}"]).stdout.strip()
    if actual_tree != tree:
        raise LifecycleError("Approved commit does not match approved tree")
    ref = run_git(root, ["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], check=False)
    if ref.returncode == 0:
        tip = run_git(root, ["rev-parse", f"refs/heads/{branch}"]).stdout.strip()
        if tip != candidate:
            raise LifecycleError("Local feature branch differs from approved candidate")
    elif ref.returncode != 1:
        raise LifecycleError("Unable to inspect local feature branch")
    ensure_no_git_operation(root)
    ensure_clean(root)
    return candidate, tree, criteria


def find_pr(root: Path, repository: str, branch: str) -> dict[str, object] | None:
    result = gh_json(root, [
        "pr", "list", "--repo", repository, "--state", "all", "--head", branch,
        "--limit", "100", "--json", PR_FIELDS,
    ])
    if not isinstance(result, list) or len(result) >= 100:
        raise LifecycleError("Ambiguous pull request listing")
    if not all(isinstance(item, dict) for item in result):
        raise LifecycleError("Invalid pull request listing")
    if len(result) > 1:
        raise LifecycleError("Multiple pull requests match the feature branch")
    return result[0] if result else None


def pull_request(root: Path, repository: str, number: int) -> dict[str, object]:
    result = gh_json(root, [
        "pr", "view", str(number), "--repo", repository, "--json", PR_FIELDS,
    ])
    if not isinstance(result, dict):
        raise LifecycleError("Invalid pull request response")
    return result


def pr_author(pr: dict[str, object]) -> str:
    author = pr.get("author")
    if not isinstance(author, dict):
        raise LifecycleError("Pull request author cannot be verified")
    login = author.get("login")
    if not isinstance(login, str) or not login.strip():
        raise LifecycleError("Pull request author cannot be verified")
    return login


def validate_pr(
    pr: dict[str, object], branch: str, base: str, candidate: str | None
) -> int:
    number = pr.get("number")
    if type(number) is not int or number < 1:
        raise LifecycleError("Invalid pull request number")
    pr_author(pr)
    for field in ("baseRefOid", "headRefOid"):
        oid = pr.get(field)
        if not isinstance(oid, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", oid):
            raise LifecycleError(f"Pull request is missing a valid {field}")
    if (
        pr.get("headRefName") != branch
        or pr.get("baseRefName") != base
        or (candidate is not None and pr.get("headRefOid") != candidate)
        or pr.get("isCrossRepository") is not False
    ):
        raise LifecycleError("Pull request does not match the approved branch, base, and commit")
    return number


def validate_review_policy(pr: dict[str, object], required: bool) -> None:
    if pr.get("state") != "OPEN" or pr.get("isDraft") is not False:
        raise LifecycleError("Pull request is not open and ready for review")
    if "reviewDecision" not in pr:
        raise LifecycleError("Pull request review decision cannot be verified")
    decision = pr["reviewDecision"]
    if decision not in (None, "", "APPROVED", "REVIEW_REQUIRED", "CHANGES_REQUESTED"):
        raise LifecycleError("Unknown pull request review decision")
    if decision in ("CHANGES_REQUESTED", "REVIEW_REQUIRED") or (required and decision != "APPROVED"):
        raise LifecycleError("Pull request does not meet the review policy")


def unresolved_threads(root: Path, host: str, owner: str, name: str, number: int) -> bool:
    query = (
        "query($owner:String!,$name:String!,$number:Int!,$cursor:String) {"
        " repository(owner:$owner,name:$name) { pullRequest(number:$number) {"
        " reviewThreads(first:100,after:$cursor) {"
        " nodes { isResolved } pageInfo { hasNextPage endCursor } } } } }"
    )
    cursor: str | None = None
    seen: set[str] = set()
    while True:
        args = [
            "api", "graphql", "--hostname", host, "-f", f"query={query}",
            "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}",
        ]
        if cursor is not None:
            args.extend(["-f", f"cursor={cursor}"])
        response = gh_json(root, args)
        try:
            if not isinstance(response, dict):
                raise TypeError("response is not an object")
            threads = response["data"]["repository"]["pullRequest"]["reviewThreads"]
            nodes = threads["nodes"]
            page = threads["pageInfo"]
            has_next = page["hasNextPage"]
            end_cursor = page["endCursor"]
        except (KeyError, TypeError) as error:
            raise LifecycleError("Unable to determine review thread state") from error
        if not isinstance(nodes, list) or type(has_next) is not bool:
            raise LifecycleError("Invalid review thread state")
        for node in nodes:
            if not isinstance(node, dict) or type(node.get("isResolved")) is not bool:
                raise LifecycleError("Invalid review thread state")
            if not node["isResolved"]:
                return True
        if not has_next:
            return False
        if not isinstance(end_cursor, str) or not end_cursor or end_cursor in seen:
            raise LifecycleError("Invalid review thread pagination")
        seen.add(end_cursor)
        cursor = end_cursor


def validate_review_opinions(
    root: Path, host: str, owner: str, name: str, number: int,
    candidate: str, required: bool, pr_author: str,
) -> None:
    query = (
        "query($owner:String!,$name:String!,$number:Int!,$cursor:String) {"
        " repository(owner:$owner,name:$name) { pullRequest(number:$number) {"
        " latestOpinionatedReviews(first:100,after:$cursor) {"
        " nodes { state commit { oid } author { login } }"
        " pageInfo { hasNextPage endCursor } } } } }"
    )
    cursor: str | None = None
    seen: set[str] = set()
    approved = False
    while True:
        args = [
            "api", "graphql", "--hostname", host, "-f", f"query={query}",
            "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}",
        ]
        if cursor is not None:
            args.extend(["-f", f"cursor={cursor}"])
        response = gh_json(root, args)
        try:
            if not isinstance(response, dict):
                raise TypeError("response is not an object")
            reviews = response["data"]["repository"]["pullRequest"]["latestOpinionatedReviews"]
            nodes = reviews["nodes"]
            page = reviews["pageInfo"]
            has_next, end_cursor = page["hasNextPage"], page["endCursor"]
        except (KeyError, TypeError) as error:
            raise LifecycleError("Unable to determine pull request reviews") from error
        if not isinstance(nodes, list) or type(has_next) is not bool:
            raise LifecycleError("Invalid pull request review state")
        for node in nodes:
            if not isinstance(node, dict):
                raise LifecycleError("Invalid pull request review")
            state = node.get("state")
            if state == "CHANGES_REQUESTED":
                raise LifecycleError("Pull request has changes requested")
            if state == "APPROVED":
                commit = node.get("commit")
                author = node.get("author")
                if not isinstance(commit, dict) or not isinstance(author, dict):
                    raise LifecycleError("Approval review has no commit or author")
                oid, login = commit.get("oid"), author.get("login")
                if (
                    not isinstance(oid, str)
                    or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", oid)
                    or not isinstance(login, str)
                    or not login.strip()
                ):
                    raise LifecycleError("Approval review has no commit or author")
                if oid == candidate and login.casefold() != pr_author.casefold():
                    approved = True
            elif state != "DISMISSED":
                raise LifecycleError("Unknown pull request review state")
        if not has_next:
            break
        if not isinstance(end_cursor, str) or not end_cursor or end_cursor in seen:
            raise LifecycleError("Invalid pull request review pagination")
        seen.add(end_cursor)
        cursor = end_cursor
    if required and not approved:
        raise LifecycleError("No independent approving GitHub review is bound to the approved candidate")


def required_checks(pr: dict[str, object], names: list[str]) -> str:
    checks = pr.get("statusCheckRollup")
    if checks is None:
        return "pending"
    if not isinstance(checks, list):
        raise LifecycleError("Invalid CI check response")
    found: dict[str, list[str]] = {name: [] for name in names}
    for check in checks:
        if not isinstance(check, dict):
            raise LifecycleError("Invalid CI check")
        name = check.get("name", check.get("context"))
        if not isinstance(name, str):
            raise LifecycleError("CI check is missing its name")
        if name not in found:
            continue
        if "name" in check:
            status, conclusion = check.get("status"), check.get("conclusion")
            if status != "COMPLETED":
                found[name].append("pending" if status in ("QUEUED", "IN_PROGRESS", "PENDING", "WAITING", "REQUESTED") else "failed")
            else:
                found[name].append("passed" if conclusion == "SUCCESS" else "failed")
        else:
            state = check.get("state")
            found[name].append("passed" if state == "SUCCESS" else "pending" if state in ("PENDING", "EXPECTED") else "failed")
    if any("failed" in states for states in found.values()):
        raise LifecycleError("A required CI check failed or was skipped")
    if any(len(states) > 1 for states in found.values()):
        raise LifecycleError("Ambiguous duplicate required CI check")
    if any(not states or "pending" in states for states in found.values()):
        return "pending"
    return "passed"


def final_checks(
    root: Path, config: LifecycleConfig, branch: str,
    binding: tuple[str, str, list[str], str], args: argparse.Namespace,
) -> None:
    candidate, _, _, _ = binding
    readiness_checks = config.gate_commands("readiness_gate")
    integration_checks = config.gate_commands("integration_gate")
    checks = readiness_checks + integration_checks
    for check in checks:
        if check.authorization and check.authorization not in args.authorize:
            raise LifecycleError(f"Integration check requires authorization: {check.authorization}")
    directory = storage(root, branch)
    readiness_evidence = read_json(directory / "evidence.json")
    context_before = readiness_reuse_context(root, config)
    recorded_context = readiness_evidence.get("readiness_reuse_context")
    if any(check.authorization for check in readiness_checks):
        reuse_reason = "special-authorization"
    elif context_before.get("reusable") is not True:
        reuse_reason = str(context_before.get("reason", "context-probe-failed"))
    elif not isinstance(recorded_context, dict) or recorded_context.get("reusable") is not True:
        reuse_reason = "readiness-context-unavailable"
    elif recorded_context != context_before:
        reuse_reason = "context-changed"
    else:
        reuse_reason = "exact-context-match"
    reused = reuse_reason == "exact-context-match"
    run_checks = integration_checks if reused else checks
    integration_evidence = {
        "schema": 1,
        "candidate_commit": candidate,
        "passed": False,
        "commands": [],
        "readiness_reuse": {"reused": reused, "reason": reuse_reason},
    }
    write_json(directory / "integration-evidence.json", integration_evidence)
    results = []
    for check in run_checks:
        result = run_command(root, check.argv, non_interactive=True)
        result["authorization"] = check.authorization
        result["authorized"] = True
        results.append(result)
        if result["exit_code"] != 0:
            integration_evidence["commands"] = results
            write_json(directory / "integration-evidence.json", integration_evidence)
            raise LifecycleError(f"Integration check failed: {' '.join(check.argv)}")
        ensure_binding(root, branch, args, binding)
        if current_branch(root) != branch or head_commit(root) != candidate:
            raise LifecycleError("Feature branch changed during integration verification")
    if reused and readiness_reuse_context(root, config) != context_before:
        integration_evidence["readiness_reuse"] = {
            "reused": False,
            "reason": "context-changed-during-integration",
        }
        integration_evidence["commands"] = results
        write_json(directory / "integration-evidence.json", integration_evidence)
        raise LifecycleError(
            "Readiness reuse context changed during integration checks; retry "
            "integration so readiness runs in the current context"
        )
    integration_evidence["commands"] = results
    integration_evidence["passed"] = True
    write_json(directory / "integration-evidence.json", integration_evidence)


def ensure_binding(
    root: Path, branch: str, args: argparse.Namespace,
    binding: tuple[str, str, list[str], str],
) -> None:
    current_config = load_config(root)
    candidate, tree, criteria = approved_candidate(root, current_config, branch, args)
    current = (candidate, tree, criteria, sha256_bytes(current_config.policy_bytes()))
    if current != binding:
        raise LifecycleError("Approval binding changed during integration")


def ensure_ready(
    root: Path, repository: str, identity: tuple[str, str, str], number: int,
    branch: str, base: str, candidate: str, required: list[str], review_required: bool,
) -> dict[str, object]:
    deadline = monotonic() + 600
    while True:
        pr = pull_request(root, repository, number)
        if validate_pr(pr, branch, base, candidate) != number:
            raise LifecycleError("Pull request identity changed during integration")
        validate_review_policy(pr, review_required)
        state = required_checks(pr, required)
        if state == "passed":
            mergeable = pr.get("mergeable")
            merge_state = pr.get("mergeStateStatus")
            if mergeable not in ("UNKNOWN", "MERGEABLE"):
                raise LifecycleError("Pull request mergeability is not clean")
            if merge_state not in ("UNKNOWN", "CLEAN"):
                raise LifecycleError("Pull request mergeability is not clean")
            if mergeable == "MERGEABLE" and merge_state == "CLEAN":
                host, owner, name = identity
                if unresolved_threads(root, host, owner, name, number):
                    raise LifecycleError("Pull request has unresolved review threads")
                validate_review_opinions(
                    root, host, owner, name, number, candidate, review_required, pr_author(pr)
                )
                return pr
        if monotonic() >= deadline:
            raise LifecycleError("Timed out waiting for all required CI checks")
        sleep(10)


def remote_feature_tip(root: Path, branch: str) -> str | None:
    result = run_git(root, ["ls-remote", "--heads", "origin", f"refs/heads/{branch}"])
    lines = result.stdout.splitlines()
    if not lines:
        return None
    if len(lines) != 1:
        raise LifecycleError("Ambiguous remote feature branch")
    fields = lines[0].split()
    if len(fields) != 2 or fields[1] != f"refs/heads/{branch}":
        raise LifecycleError("Invalid remote feature branch response")
    return fields[0]


def post_integration_record(
    root: Path,
    config: LifecycleConfig,
    source_branch: str,
    candidate: str,
    merge_oid: str,
) -> tuple[str, str] | None:
    path = storage(root, source_branch) / "post-integration.json"
    if not path.is_file():
        return None
    record = read_json(path)
    if (
        type(record.get("schema")) is not int
        or record.get("schema") != 1
        or record.get("source_branch") != source_branch
        or record.get("candidate_commit") != candidate
        or record.get("merge_commit") != merge_oid
        or record.get("base") != config.base
    ):
        raise LifecycleError("Post-integration recovery state does not match the merge")
    base_commit = record.get("base_commit")
    working_branch = record.get("working_branch")
    if not isinstance(base_commit, str) or not re.fullmatch(
        r"[0-9a-f]{40}|[0-9a-f]{64}", base_commit
    ):
        raise LifecycleError("Invalid post-integration base commit")
    if not isinstance(working_branch, str) or not re.fullmatch(
        re.escape(config.feature_prefix) + r"next-[0-9a-f]{32}", working_branch
    ):
        raise LifecycleError("Invalid post-integration working branch")
    run_git(root, ["check-ref-format", "--branch", working_branch])
    return working_branch, base_commit


def recover_post_integration_branch(
    root: Path,
    config: LifecycleConfig,
    source_branch: str,
    working_branch: str,
    base_commit: str,
) -> str:
    ensure_no_git_operation(root)
    ensure_clean(root)
    source_ref = run_git(
        root,
        ["show-ref", "--verify", "--quiet", f"refs/heads/{source_branch}"],
        check=False,
    )
    if source_ref.returncode == 0:
        raise LifecycleError("Integrated feature branch unexpectedly exists locally")
    if source_ref.returncode != 1:
        raise LifecycleError("Unable to inspect integrated feature branch")
    if remote_feature_tip(root, source_branch) is not None:
        raise LifecycleError("Integrated feature branch unexpectedly exists on origin")
    current = current_branch(root)
    if current not in (config.base, working_branch):
        raise LifecycleError(
            "Post-integration recovery will not switch away from the current branch"
        )
    local_ref = run_git(
        root,
        ["show-ref", "--verify", "--quiet", f"refs/heads/{working_branch}"],
        check=False,
    )
    if local_ref.returncode == 0:
        tip = run_git(root, ["rev-parse", f"refs/heads/{working_branch}"]).stdout.strip()
        if tip != base_commit:
            raise LifecycleError(
                "Post-integration working branch changed; refusing to switch to it"
            )
        if remote_feature_tip(root, working_branch) is not None:
            raise LifecycleError(
                "Post-integration working branch unexpectedly exists on origin"
            )
        if current == config.base:
            run_git(root, ["switch", working_branch])
        return working_branch
    if local_ref.returncode != 1:
        raise LifecycleError("Unable to inspect post-integration working branch")
    if current != config.base or head_commit(root) != base_commit:
        raise LifecycleError(
            "Cannot recover post-integration branch from the recorded base commit"
        )
    if remote_feature_tip(root, working_branch) is not None:
        raise LifecycleError(
            "Post-integration working branch unexpectedly exists on origin"
        )
    run_git(root, ["switch", "-c", working_branch])
    return working_branch


def create_post_integration_branch(
    root: Path,
    config: LifecycleConfig,
    source_branch: str,
    candidate: str,
    merge_oid: str,
) -> str:
    base_commit = head_commit(root)
    for _ in range(10):
        working_branch = f"{config.feature_prefix}next-{uuid.uuid4().hex}"
        run_git(root, ["check-ref-format", "--branch", working_branch])
        local_ref = run_git(
            root,
            ["show-ref", "--verify", "--quiet", f"refs/heads/{working_branch}"],
            check=False,
        )
        if local_ref.returncode == 0:
            continue
        if local_ref.returncode != 1:
            raise LifecycleError("Unable to inspect generated working branch")
        if remote_feature_tip(root, working_branch) is not None:
            continue
        record: dict[str, object] = {
            "schema": 1,
            "source_branch": source_branch,
            "candidate_commit": candidate,
            "merge_commit": merge_oid,
            "base": config.base,
            "base_commit": base_commit,
            "working_branch": working_branch,
        }
        write_json(storage(root, source_branch) / "post-integration.json", record)
        run_git(root, ["switch", "-c", working_branch])
        return working_branch
    raise LifecycleError("Unable to allocate a unique post-integration branch")


def check_base(root: Path, config: LifecycleConfig, candidate: str) -> str:
    run_git(root, ["fetch", "origin", config.base])
    remote = run_git(root, ["rev-parse", "--verify", "FETCH_HEAD^{commit}"]).stdout.strip()
    local = f"refs/heads/{config.base}"
    for ancestor, descendant, error in (
        (local, remote, "Local base is ahead of or divergent from remote"),
        (remote, candidate, "Remote base changed since the approved candidate"),
    ):
        if run_git(root, ["merge-base", "--is-ancestor", ancestor, descendant], check=False).returncode != 0:
            raise LifecycleError(error)
    return remote


def cleanup(
    root: Path, config: LifecycleConfig, branch: str, candidate: str,
    pr: dict[str, object], identity: tuple[str, str, str], args: argparse.Namespace,
    binding: tuple[str, str, list[str], str],
) -> str:
    ensure_binding(root, branch, args, binding)
    merge = pr.get("mergeCommit")
    if pr.get("state") != "MERGED" or not isinstance(merge, dict):
        raise LifecycleError("Pull request merge has not been verified")
    merge_oid = merge.get("oid")
    if not isinstance(merge_oid, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", merge_oid):
        raise LifecycleError("Pull request has no valid merge commit")
    if origin_repository(root) != identity:
        raise LifecycleError("Origin repository changed before cleanup")
    record = post_integration_record(root, config, branch, candidate, merge_oid)
    if record is not None:
        return recover_post_integration_branch(
            root, config, branch, *record
        )
    run_git(root, ["fetch", "origin", config.base])
    remote_base = "FETCH_HEAD"
    for commit in (merge_oid, candidate):
        result = run_git(root, ["merge-base", "--is-ancestor", commit, remote_base], check=False)
        if result.returncode != 0:
            raise LifecycleError("Merged pull request is not present in the remote base")
    if run_git(root, ["merge-base", "--is-ancestor", candidate, merge_oid], check=False).returncode != 0:
        raise LifecycleError("Merge commit does not contain the approved candidate")
    local_base = f"refs/heads/{config.base}"
    if run_git(root, ["merge-base", "--is-ancestor", local_base, remote_base], check=False).returncode != 0:
        raise LifecycleError("Local base is ahead of or divergent from remote")
    worktrees = run_git(root, ["worktree", "list", "--porcelain", "-z"]).stdout
    for entry in worktrees.split("\0\0"):
        fields = entry.split("\0")
        if f"branch refs/heads/{branch}" in fields:
            paths = [field[9:] for field in fields if field.startswith("worktree ")]
            if len(paths) != 1 or Path(paths[0]).resolve() != root:
                raise LifecycleError("Feature branch is checked out in another worktree")
    if current_branch(root) == branch:
        run_git(root, ["switch", config.base])
    elif current_branch(root) != config.base:
        raise LifecycleError("Cleanup requires the feature or base branch")
    run_git(root, ["merge", "--ff-only", remote_base])
    ensure_no_git_operation(root)
    ensure_clean(root)
    ensure_binding(root, branch, args, binding)
    if current_branch(root) != config.base:
        raise LifecycleError("Current branch changed during cleanup")
    local_ref = run_git(root, ["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], check=False)
    if local_ref.returncode == 0:
        if run_git(root, ["rev-parse", f"refs/heads/{branch}"]).stdout.strip() != candidate:
            raise LifecycleError("Local feature branch changed; refusing deletion")
    elif local_ref.returncode != 1:
        raise LifecycleError("Unable to inspect local feature branch")
    if origin_repository(root) != identity:
        raise LifecycleError("Origin repository changed during cleanup")
    tip = remote_feature_tip(root, branch)
    if tip is not None:
        if tip != candidate:
            raise LifecycleError("Remote feature branch changed; refusing deletion")
        run_git(root, [
            "push", f"--force-with-lease=refs/heads/{branch}:{candidate}",
            "origin", f":refs/heads/{branch}",
        ])
        if remote_feature_tip(root, branch) is not None:
            raise LifecycleError("Remote feature branch deletion was not confirmed")
    if local_ref.returncode == 0:
        if run_git(root, ["rev-parse", f"refs/heads/{branch}"]).stdout.strip() != candidate:
            raise LifecycleError("Local feature branch changed; refusing deletion")
        run_git(root, ["branch", "-d", branch])
    elif local_ref.returncode != 1:
        raise LifecycleError("Unable to inspect local feature branch")
    return create_post_integration_branch(
        root, config, branch, candidate, merge_oid
    )


@contextmanager
def integration_lock(root: Path, branch: str) -> Iterator[None]:
    try:
        import fcntl
    except ImportError as error:
        raise LifecycleError("Integration requires POSIX file locking") from error
    common = Path(run_git(root, ["rev-parse", "--git-common-dir"]).stdout.strip())
    if not common.is_absolute():
        common = root / common
    directory = feature_storage_dir(common.resolve(), branch)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "integration.lock").open("a") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise LifecycleError("Another integration is already running for this feature") from error
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def integrate(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    branch = branch_name(args.feature, config.feature_prefix)
    approved_candidate(root, config, branch, args)
    policy(config)
    with integration_lock(root, branch):
        return integrate_locked(root, branch, args)


def integrate_locked(root: Path, branch: str, args: argparse.Namespace) -> int:
    config = load_config(root)
    candidate, tree, criteria = approved_candidate(root, config, branch, args)
    binding = (candidate, tree, criteria, sha256_bytes(config.policy_bytes()))
    required, review_required = policy(config)
    identity = origin_repository(root)
    repository = "/".join(identity)
    current = current_branch(root)
    pr = find_pr(root, repository, branch)
    if pr is not None:
        number = validate_pr(pr, branch, config.base, None)
        if pr.get("state") == "MERGED":
            validate_pr(pr, branch, config.base, candidate)
            working_branch = cleanup(
                root, config, branch, candidate, pr, identity, args, binding
            )
            print(json_text({
                "integrated": True,
                "candidate_commit": candidate,
                "pr": number,
                "working_branch": working_branch,
            }))
            return 0
        if pr.get("state") != "OPEN":
            raise LifecycleError("Existing pull request is not open")
    protection_report = verify_branch_protection(root, identity, config)
    if current not in (branch, config.base):
        raise LifecycleError("Integration requires the feature or base branch")
    if current != branch or head_commit(root) != candidate:
        raise LifecycleError("Unmerged integration requires the approved feature branch")
    base_oid = check_base(root, config, candidate)
    final_checks(root, config, branch, binding, args)
    ensure_binding(root, branch, args, binding)
    if origin_repository(root) != identity:
        raise LifecycleError("Origin repository changed during verification")
    run_git(root, ["push", "origin", f"{candidate}:refs/heads/{branch}"])
    if pr is None:
        body = "Approved candidate: " + candidate + "\n\nAcceptance criteria:\n" + "\n".join(
            f"- {item}" for item in criteria
        )
        gh(root, [
            "pr", "create", "--repo", repository, "--head", branch, "--base", config.base,
            "--title", branch.removeprefix(config.feature_prefix).replace("-", " "),
            "--body", body,
        ])
        pr = find_pr(root, repository, branch)
        if pr is None:
            raise LifecycleError("Created pull request could not be located")
        number = validate_pr(pr, branch, config.base, candidate)
    ready = ensure_ready(
        root, repository, identity, number, branch, config.base, candidate, required, review_required
    )
    if ready.get("baseRefOid") != base_oid:
        raise LifecycleError("Pull request base differs from the verified remote base")
    ensure_binding(root, branch, args, binding)
    latest = pull_request(root, repository, number)
    if validate_pr(latest, branch, config.base, candidate) != number:
        raise LifecycleError("Pull request identity changed during integration")
    validate_review_policy(latest, review_required)
    if latest.get("baseRefOid") != ready.get("baseRefOid"):
        raise LifecycleError("Pull request base changed during verification")
    if required_checks(latest, required) != "passed":
        raise LifecycleError("Required CI checks are no longer passing")
    if latest.get("mergeable") != "MERGEABLE" or latest.get("mergeStateStatus") != "CLEAN":
        raise LifecycleError("Pull request is no longer mergeable")
    if unresolved_threads(root, *identity, number):
        raise LifecycleError("Pull request has unresolved review threads")
    validate_review_opinions(
        root, *identity, number, candidate, review_required, pr_author(latest)
    )
    if origin_repository(root) != identity:
        raise LifecycleError("Origin repository changed during integration")
    if check_base(root, config, candidate) != base_oid:
        raise LifecycleError("Remote base changed during integration")
    if verify_branch_protection(root, identity, config) != protection_report:
        raise LifecycleError("Branch protection changed during integration")
    ensure_binding(root, branch, args, binding)
    gh(root, [
        "pr", "merge", str(number), "--repo", repository, "--merge",
        "--match-head-commit", candidate,
    ])
    merged = pull_request(root, repository, number)
    if validate_pr(merged, branch, config.base, candidate) != number:
        raise LifecycleError("Pull request identity changed after merge")
    working_branch = cleanup(
        root, config, branch, candidate, merged, identity, args, binding
    )
    print(json_text({
        "integrated": True,
        "candidate_commit": candidate,
        "pr": number,
        "working_branch": working_branch,
        "branch_protection": protection_report,
    }))
    return 0
