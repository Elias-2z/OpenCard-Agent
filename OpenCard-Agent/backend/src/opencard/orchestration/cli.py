"""Local task CLI. No web server and no implicit model calls on submit/get."""

import argparse
import asyncio
import json
from pathlib import Path

from opencard.agents import DeepSeekClient
from opencard.contracts.display import DisplayTargets
from opencard.contracts.feedback import FeedbackDraft
from opencard.contracts.internal import PortError, ToolchainConfig
from opencard.contracts.io import parse_json
from opencard.contracts.preview_link import PreviewSelection
from opencard.contracts.tasks import ModifyCommand, SubmitCommand
from opencard.external_data import MAX_BYTES

from .bundle import export_bundle
from .service import LocalTaskService


def main() -> int:
    parser = argparse.ArgumentParser(description="OpenCard single-worker task lifecycle")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--template-manifest", type=Path, required=True)
    parser.add_argument("--deveco-contents", type=Path)
    parser.add_argument("--sdk-root", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    submit = commands.add_parser("submit")
    source = submit.add_mutually_exclusive_group(required=True)
    source.add_argument("--description")
    source.add_argument("--data-file", type=Path, help="External snapshot JSON file")
    submit.add_argument("--display-targets", type=Path, help="Internal display-target JSON file")
    submit.add_argument("--idempotency-key", required=True)
    submit.add_argument("--sizes", nargs="+", choices=("2x2", "2x4", "4x4"))
    submit.add_argument("--max-calls", type=int, default=2)
    submit.add_argument("--max-active-seconds", type=int, default=360)
    retry = commands.add_parser(
        "retry-capacity",
        help="Create a separate task from revised wording; does not call the model",
    )
    retry.add_argument("request_id")
    retry.add_argument("--description", required=True)
    retry.add_argument("--idempotency-key", required=True)
    modify = commands.add_parser(
        "modify",
        help="Create the next version of an editable work; does not call the model",
    )
    modify.add_argument("request_id")
    modify.add_argument("--description", required=True)
    modify.add_argument("--idempotency-key", required=True)
    modify.add_argument("--max-calls", type=int, default=2)
    modify.add_argument("--max-active-seconds", type=int, default=360)
    lineage = commands.add_parser(
        "lineage", help="List versions from the root work to the given request"
    )
    lineage.add_argument("request_id")
    compare = commands.add_parser(
        "compare", help="Compare accepted artifacts of two versions without re-running work"
    )
    compare.add_argument("left_request_id")
    compare.add_argument("right_request_id")
    feedback_add = commands.add_parser(
        "feedback-add", help="Attach feedback to an existing work; never changes its verdict"
    )
    feedback_add.add_argument("request_id")
    feedback_add.add_argument("--file", type=Path, required=True)
    feedback_list = commands.add_parser("feedback-list", help="List feedback attached to a work")
    feedback_list.add_argument("request_id")
    for name in (
        "get",
        "advance",
        "history",
        "recover",
        "cancel",
        "events",
        "export",
        "export-bundle",
        "attach-preview",
        "preview-reports",
    ):
        command = commands.add_parser(name)
        command.add_argument("request_id")
        if name == "attach-preview":
            command.add_argument("--evidence-root", type=Path, required=True)
            command.add_argument("--selection", type=Path, required=True)
        if name == "export-bundle":
            command.add_argument("--output", type=Path, required=True)
        if name == "cancel":
            command.add_argument("--reason", required=True)
        if name == "events":
            command.add_argument("--after", type=int, default=0)
            command.add_argument("--limit", type=int, default=100)
        if name == "export":
            command.add_argument("artifact_id")
            command.add_argument("--revision", type=int, default=1)
            command.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (args.deveco_contents is None) != (args.sdk_root is None):
        parser.error("--deveco-contents and --sdk-root must be provided together")
    try:
        config = (
            ToolchainConfig(args.deveco_contents, args.sdk_root)
            if args.deveco_contents is not None
            else None
        )
        service = LocalTaskService(
            args.root,
            profile=args.profile,
            template=args.template,
            template_manifest=args.template_manifest,
            client_factory=DeepSeekClient.from_env,
            config=config,
        )
        if args.command == "submit":
            display_targets = None
            if args.display_targets is not None:
                with args.display_targets.open("rb") as stream:
                    raw = stream.read(2 * 1024 * 1024 + 1)
                parse_json(raw)  # Reject duplicate keys and oversized/deep input.
                display_targets = DisplayTargets.model_validate_json(raw)
            if args.data_file is not None:
                if args.sizes is not None:
                    parser.error("Declare sizes inside --data-file")
                with args.data_file.open("rb") as stream:
                    raw = stream.read(MAX_BYTES + 1)
                view = service.submit_external(
                    raw,
                    display_targets=display_targets,
                    idempotency_key=args.idempotency_key,
                    max_model_calls=args.max_calls,
                    max_active_seconds=args.max_active_seconds,
                )
            else:
                view = service.submit(
                    SubmitCommand(
                        description=args.description,
                        display_targets=display_targets,
                        sizes=args.sizes or ["2x2"],
                        idempotency_key=args.idempotency_key,
                        max_model_calls=args.max_calls,
                        max_active_seconds=args.max_active_seconds,
                    )
                )
        elif args.command == "retry-capacity":
            view = service.retry_capacity(
                args.request_id,
                description=args.description,
                idempotency_key=args.idempotency_key,
            )
        elif args.command == "modify":
            view = service.modify(
                args.request_id,
                ModifyCommand(
                    description=args.description,
                    idempotency_key=args.idempotency_key,
                    max_model_calls=args.max_calls,
                    max_active_seconds=args.max_active_seconds,
                ),
            )
        elif args.command == "lineage":
            print(
                json.dumps(service.lineage(args.request_id).model_dump(mode="json", by_alias=True))
            )
            return 0
        elif args.command == "compare":
            print(
                json.dumps(
                    service.compare_versions(
                        args.left_request_id, args.right_request_id
                    ).model_dump(mode="json", by_alias=True)
                )
            )
            return 0
        elif args.command == "feedback-add":
            with args.file.open("rb") as stream:
                raw = stream.read(2 * 1024 * 1024 + 1)
            parse_json(raw)  # Reject duplicate keys and oversized/deep input.
            ref = service.add_feedback(args.request_id, FeedbackDraft.model_validate_json(raw))
            print(ref.model_dump_json(by_alias=True))
            return 0
        elif args.command == "feedback-list":
            print(
                json.dumps(
                    [
                        item.model_dump(mode="json", by_alias=True)
                        for item in service.feedback(args.request_id)
                    ]
                )
            )
            return 0
        elif args.command == "attach-preview":
            with args.selection.open("rb") as stream:
                raw = stream.read(2 * 1024 * 1024 + 1)
            parse_json(raw)
            selection = PreviewSelection.model_validate_json(raw)
            ref = service.attach_preview(args.request_id, args.evidence_root, selection)
            print(ref.model_dump_json(by_alias=True))
            return 0
        elif args.command == "preview-reports":
            print(
                json.dumps(
                    [
                        r.model_dump(mode="json", by_alias=True)
                        for r in service.preview_reports(args.request_id)
                    ]
                )
            )
            return 0
        elif args.command == "history":
            print(
                json.dumps([v.model_dump(by_alias=True) for v in service.history(args.request_id)])
            )
            return 0
        elif args.command == "advance":
            view = asyncio.run(service.advance(args.request_id))
        elif args.command == "events":
            print(
                service.events(args.request_id, args.after, args.limit).model_dump_json(
                    by_alias=True
                )
            )
            return 0
        elif args.command == "export-bundle":
            bundle = export_bundle(service, args.request_id, args.output)
            print(
                json.dumps(
                    {
                        "exported": str(args.output),
                        "artifacts": len(bundle.artifacts),
                        "previewSummaries": [
                            r.summary.model_dump(by_alias=True) for r in bundle.preview_reports
                        ],
                        "verificationScope": bundle.verification_scope,
                    }
                )
            )
            return 0
        elif args.command == "export":
            content = service.read_artifact(args.request_id, args.artifact_id, args.revision)
            # Never overwrite an existing user file, including a symlink.
            with args.output.open("xb") as stream:
                stream.write(content)
            print(json.dumps({"exported": str(args.output), "bytes": len(content)}))
            return 0
        elif args.command == "cancel":
            view = service.cancel(args.request_id, args.reason)
        elif args.command == "recover":
            view = service.recover_interrupted(args.request_id)
        else:
            view = service.get(args.request_id)
        print(view.model_dump_json(by_alias=True, indent=2))
        return {"FAILED": 1, "BLOCKED_ENVIRONMENT": 2, "WAITING_INPUT": 3}.get(view.state, 0)
    except (PortError, ValueError, OSError) as exc:
        # Do not print adapter exception text, local credentials or stack traces.
        error: dict[str, object] = {"code": getattr(exc, "code", "TASK_SETUP_ERROR")}
        if isinstance(exc, PortError) and exc.code == "INVALID_EXTERNAL_DATA":
            error.update(message=str(exc), diagnostics=[item.as_dict() for item in exc.diagnostics])
        print(json.dumps({"error": error}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
