from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from eng_lifecycle.cli import main
from eng_lifecycle.config import LifecycleError
from eng_lifecycle.integration import project_reconciliation


def issue_item(
    item_id: str,
    number: int,
    state: str,
    status: str | None,
    *,
    archived: bool = False,
) -> dict[str, object]:
    fields = []
    if status is not None:
        fields.append(
            {
                "__typename": "ProjectV2ItemFieldSingleSelectValue",
                "name": status,
                "field": {"name": "Status"},
            }
        )
    return {
        "id": item_id,
        "isArchived": archived,
        "fieldValues": {
            "nodes": fields,
            "pageInfo": {"hasNextPage": False, "endCursor": None},
        },
        "content": {
            "__typename": "Issue",
            "id": f"issue-node-{number}",
            "number": number,
            "title": f"Issue {number}",
            "state": state,
            "updatedAt": "2026-12-01T00:00:00Z",
            "url": f"https://github.com/robe-land/robe-engineer/issues/{number}",
            "repository": {"nameWithOwner": "robe-land/robe-engineer"},
        },
    }


def project_page(
    nodes: list[dict[str, object]],
    *,
    has_next: bool = False,
    cursor: str | None = None,
) -> dict[str, object]:
    return {
        "data": {
            "organization": {
                "projectV2": {
                    "id": "project-node-1",
                    "title": "Implementation Board",
                    "url": "https://github.com/orgs/robe-land/projects/1",
                    "updatedAt": "2026-12-01T00:00:00Z",
                    "items": {
                        "nodes": nodes,
                        "pageInfo": {
                            "hasNextPage": has_next,
                            "endCursor": cursor,
                        },
                    },
                }
            }
        }
    }


class ProjectReconciliationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(".")

    @patch("eng_lifecycle.integration.origin_repository", return_value=("github.com", "robe-land", "robe-engineer"))
    @patch("eng_lifecycle.integration.gh_json")
    def test_paginates_and_reports_candidates_without_mutating(
        self, gh_json: object, _origin_repository: object
    ) -> None:
        orphan = {
            "id": "item-unlinked",
            "isArchived": False,
            "fieldValues": {
                "nodes": [],
                "pageInfo": {"hasNextPage": False, "endCursor": None},
            },
            "content": None,
        }
        gh_json.side_effect = [
            project_page(
                [
                    issue_item("item-1", 10, "CLOSED", "Backlog"),
                    issue_item("item-2", 10, "CLOSED", "Done"),
                ],
                has_next=True,
                cursor="page-two",
            ),
            project_page(
                [
                    issue_item("item-3", 11, "OPEN", "Done"),
                    orphan,
                ]
            ),
        ]

        result = project_reconciliation(self.root, "robe-land", 1)

        self.assertTrue(result["complete"])
        self.assertEqual(result["summary"]["items"], 4)
        self.assertEqual(result["summary"]["linked_issues"], 3)
        self.assertEqual(
            {finding["code"] for finding in result["discrepancies"]},
            {
                "closed_issue_status_review",
                "duplicate_issue_card_review",
                "open_issue_marked_done_review",
                "unlinked_item_review",
            },
        )
        self.assertEqual(
            result["coverage"]["missing_issue_cards"],
            "not_assessed_without_issue_eligibility_scope",
        )
        self.assertEqual(gh_json.call_count, 2)
        for call in gh_json.call_args_list:
            args = call.args[1]
            self.assertEqual(args[:4], ["api", "graphql", "--hostname", "github.com"])
            self.assertNotIn("mutation", " ".join(args))
        self.assertIn("cursor=page-two", gh_json.call_args_list[1].args[1])

    @patch("eng_lifecycle.integration.origin_repository", return_value=("github.com", "robe-land", "robe-engineer"))
    @patch("eng_lifecycle.integration.gh_json")
    def test_rejects_repeated_or_missing_page_cursor(
        self, gh_json: object, _origin_repository: object
    ) -> None:
        gh_json.return_value = project_page(
            [], has_next=True, cursor=None
        )

        with self.assertRaisesRegex(LifecycleError, "pagination cursor"):
            project_reconciliation(self.root, "robe-land", 1)

    @patch("eng_lifecycle.integration.origin_repository", return_value=("github.com", "robe-land", "robe-engineer"))
    @patch("eng_lifecycle.integration.gh_json")
    def test_fails_closed_when_field_values_are_truncated(
        self, gh_json: object, _origin_repository: object
    ) -> None:
        item = issue_item("item-1", 10, "OPEN", "Backlog")
        item["fieldValues"]["pageInfo"]["hasNextPage"] = True
        gh_json.return_value = project_page([item])

        with self.assertRaisesRegex(LifecycleError, "more than 100 field values"):
            project_reconciliation(self.root, "robe-land", 1)

    @patch("eng_lifecycle.integration.origin_repository", return_value=("github.com", "robe-land", "robe-engineer"))
    @patch("eng_lifecycle.integration.gh_json", side_effect=LifecycleError("GitHub returned errors; state cannot be verified"))
    def test_propagates_github_partial_errors(
        self, _gh_json: object, _origin_repository: object
    ) -> None:
        with self.assertRaisesRegex(LifecycleError, "state cannot be verified"):
            project_reconciliation(self.root, "robe-land", 1)

    @patch("eng_lifecycle.integration.project_reconciliation")
    def test_cli_emits_json_snapshot(
        self, reconcile: object
    ) -> None:
        reconcile.return_value = {
            "schema": 1,
            "complete": True,
            "items": [],
            "discrepancies": [],
        }
        output = io.StringIO()

        with redirect_stdout(output):
            exit_code = main(
                [
                    "project-reconcile",
                    "--owner",
                    "robe-land",
                    "--number",
                    "1",
                ]
            )

        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(output.getvalue())["complete"], True)
        reconcile.assert_called_once()


if __name__ == "__main__":
    unittest.main()
