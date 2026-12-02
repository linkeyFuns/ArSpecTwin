"""One command to check/start a read-only saved-analysis viewer, no fitting."""

import argparse
import json
import webbrowser
from typing import Any

from arspectwin.datasets.m1_analysis_launcher import (
    inspect_analysis_launcher,
    serve_analysis_launcher,
    start_analysis_launcher,
)


def _summary(report: dict[str, Any], language: str) -> str:
    chinese = language == "zh"
    lines = [
        ("只读分析入口：" if chinese else "Read-only analysis: ") + report["status"],
        "CPU 正演 / 优化 / 新噪声：0 / 0 / 0"
        if chinese
        else "CPU propagation / optimization / new noise: 0 / 0 / 0",
    ]
    if report.get("source_binding_count") is not None:
        lines.append(
            ("已核验来源绑定：" if chinese else "Verified source bindings: ")
            + str(report["source_binding_count"])
        )
    if report["status"] in {"ready_running", "ready_to_start", "started", "reused"}:
        lines.append(report["selected_url"])
    if report.get("session_directory"):
        lines.append(("启动日志：" if chinese else "Startup logs: ") + report["session_directory"])
    error = (
        report.get("error") or report.get("receipt_error") or report.get("service", {}).get("error")
    )
    if error:
        lines.append(("原因：" if chinese else "Reason: ") + error["message"])
    if report.get("browser_open_requested"):
        lines.append(
            (
                "浏览器打开请求已发送；不代表页面已加载。"
                if chinese
                else "Browser dispatch requested; page load is not confirmed."
            )
            if report.get("browser_dispatch_accepted")
            else (
                "浏览器未接受打开请求，请使用上方地址。"
                if chinese
                else "Browser dispatch not accepted; use the URL above."
            )
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "start", "serve"))
    parser.add_argument("config")
    parser.add_argument("--port", type=int)
    parser.add_argument("--language", choices=("zh", "en"), default="zh")
    parser.add_argument("--session-directory")
    parser.add_argument("--open-browser", action="store_true")
    parser.add_argument(
        "--json", action="store_true", help="print full machine-readable inspection"
    )
    parser.add_argument("--expected-launcher-identity")
    parser.add_argument("--expected-browser-identity")
    args = parser.parse_args()
    if args.command == "serve":
        if args.open_browser or args.session_directory or args.json:
            parser.error("serve does not dispatch a browser or write launcher sessions")
        serve_analysis_launcher(
            args.config,
            port=args.port,
            expected_launcher_identity=args.expected_launcher_identity,
            expected_browser_identity=args.expected_browser_identity,
        )
        return
    if args.expected_launcher_identity or args.expected_browser_identity:
        parser.error("expected identities are serve-only startup guards")
    if args.command == "check":
        if args.open_browser or args.session_directory:
            parser.error("check does not dispatch a browser or write launcher sessions")
        report = inspect_analysis_launcher(args.config, port=args.port, language=args.language)
    else:
        report = start_analysis_launcher(
            args.config,
            port=args.port,
            language=args.language,
            session_directory=args.session_directory,
        )
    if args.open_browser and report["status"] in {"started", "reused"}:
        report["browser_open_requested"] = True
        try:
            report["browser_dispatch_accepted"] = bool(
                webbrowser.open(report["selected_url"], new=2)
            )
        except (OSError, webbrowser.Error) as error:
            report["browser_dispatch_accepted"] = False
            report["browser_dispatch_error"] = str(error)
    print(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
        if args.json
        else _summary(report, args.language)
    )
    if report["status"] not in {"ready_running", "ready_to_start", "started", "reused"}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
